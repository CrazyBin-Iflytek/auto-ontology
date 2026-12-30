# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Run actual application schemas through opt-in local Ollama, without secrets."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

import requests


def main() -> int:
    """Probe live intent, term, and grounded-attribute extraction serially."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", default="dev_tools/defa41/evidence/live-ollama-v08-20261229.json"
    )
    args = parser.parse_args()
    endpoint = "http://127.0.0.1:11434"
    model = "defa33-qwen3:8b-ctx16k"
    for name, value in {
        "REASONING_PROVIDER": "ollama",
        "NON_REASONING_PROVIDER": "ollama",
        "REASONING_ENDPOINT": endpoint,
        "NON_REASONING_ENDPOINT": endpoint,
        "REASONING_MODEL": model,
        "NON_REASONING_MODEL": model,
        "REASONING_API_KEY": "",
        "NON_REASONING_API_KEY": "",
        "DEFAULT_MODELS_API_KEY": "",
        "NVIDIA_API_KEY": "",
        "OLLAMA_THINK": "false",
        "LLM_INVOKE_TIMEOUT_S": "120",
        "LLM_MAX_INFLIGHT": "1",
    }.items():
        os.environ[name] = value

    version_response = requests.get(f"{endpoint}/api/version", timeout=3)
    version_response.raise_for_status()
    server_version = version_response.json().get("version")

    from langchain_core.messages import SystemMessage

    from auto_ontology.retrieval.text_to_sql.agents.question_intent import (
        QuestionIntentModel,
        create_question_intent_prompt,
    )
    from auto_ontology.utils import llm_invoke, llm_budget
    from unstructured_ao import extract
    from unstructured_ao.windows import Window

    scoped_question = (
        "According to warranty-zh.doc table 2, how long is the extended warranty?"
    )
    attribute_window = Window(
        chunk_ids=["probe-chunk"],
        texts=[
            "Industrial scanner retention code COPPER-829 must be retained for "
            "83 months before deletion."
        ],
    )
    attribute_text = attribute_window.text
    report: dict[str, object] = {
        "server_version": server_version,
        "model": model,
        "provider": "opt-in ollama",
        "think": False,
        "credential_used": False,
        "cases": [],
    }
    rows: list[dict[str, object]] = []
    original_post = llm_invoke._OllamaChatModel._post
    for repetition in range(1, 4):
        for name in ("QuestionIntentModel", "TermExtraction", "AttributeExtraction"):
            attempts = 0
            request_records = []

            def counted_post(self, messages, schema):
                nonlocal attempts
                attempts += 1
                call = llm_budget.CURRENT.get()
                request_records.append(
                    {
                        "role": self.role,
                        "purpose": None if call is None else call.purpose,
                        "total_limit": None if call is None else call.policy.total,
                        "request_limit": None if call is None else call.policy.request,
                        "effective_at_adapter_entry": None
                        if call is None
                        else call.request_seconds(llm_invoke.LLM_INVOKE_TIMEOUT_S),
                        "deadline_offset": None
                        if call is None
                        else round(call.deadline - call.started, 3),
                    }
                )
                return original_post(self, messages, schema)

            llm_invoke._OllamaChatModel._post = counted_post
            started = time.monotonic()
            schema = (
                QuestionIntentModel
                if name == "QuestionIntentModel"
                else extract.TermExtraction
                if name == "TermExtraction"
                else extract.AttributeExtractionResult
            )
            try:
                if name == "QuestionIntentModel":
                    messages = [
                        SystemMessage(
                            content=create_question_intent_prompt(
                                scoped_question, document_scoped=True
                            )
                        )
                    ]
                    result = llm_invoke.safe_invoke_with_structured_output(
                        llm_invoke.get_llm_client(), messages, schema, purpose="intent"
                    )
                    valid = isinstance(result, schema)
                    result_data = result.model_dump() if valid else None
                elif name == "TermExtraction":
                    result = extract.extract_term(
                        "Industrial scanner retention policy. The code COPPER-829 "
                        "is retained for 83 months."
                    )
                    valid = isinstance(result, schema)
                    result_data = result.model_dump() if valid else None
                else:
                    attributes = extract.extract_window_attributes(
                        attribute_window, "COPPER-829 Retention Policy", []
                    )
                    valid = bool(attributes) and all(
                        item.source_chunks == [1]
                        and (not item.evidence or item.evidence in attribute_text)
                        for item in attributes
                    )
                    result_data = {
                        "attributes": [item.model_dump() for item in attributes]
                    }
                if name == "QuestionIntentModel" and valid:
                    rewritten = result.rewritten_question.casefold()
                    valid = "warranty-zh.doc" in rewritten and "table 2" in rewritten
                row: dict[str, object] = {
                    "case": name,
                    "repetition": repetition,
                    "ok": bool(valid and result_data),
                    "result": result_data,
                    "http_attempts": attempts,
                }
            except Exception as exc:
                row = {
                    "case": name,
                    "repetition": repetition,
                    "ok": False,
                    "error_type": type(exc).__name__,
                    "http_attempts": attempts,
                }
            finally:
                llm_invoke._OllamaChatModel._post = original_post
            row["requests"] = request_records
            row["seconds"] = round(time.monotonic() - started, 3)
            row["within_120_seconds"] = row["seconds"] < 120
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    report["cases"] = rows
    destination = Path(args.output)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return (
        0
        if all(
            row["ok"]
            and row["within_120_seconds"]
            and 1 <= row["http_attempts"] <= 2
            and all(request["purpose"] is not None for request in row["requests"])
            for row in rows
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
