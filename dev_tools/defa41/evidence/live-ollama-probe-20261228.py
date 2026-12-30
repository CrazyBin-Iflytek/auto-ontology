# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Run actual application schemas through opt-in local Ollama, without secrets."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time

import requests


def main() -> int:
    """Probe QuestionIntentModel and TermExtraction using the app adapter."""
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
    }.items():
        os.environ[name] = value

    version_response = requests.get(f"{endpoint}/api/version", timeout=3)
    version_response.raise_for_status()
    server_version = version_response.json().get("version")

    from langchain_core.messages import HumanMessage, SystemMessage

    from auto_ontology.retrieval.text_to_sql.agents.question_intent import (
        QuestionIntentModel,
        create_question_intent_prompt,
    )
    from auto_ontology.utils import llm_invoke
    from unstructured_ao.extract import TermExtraction

    cases = [
        (
            "QuestionIntentModel",
            llm_invoke.get_llm_client,
            QuestionIntentModel,
            [
                SystemMessage(
                    content=create_question_intent_prompt(
                        "What retention code and period does this document specify?"
                    )
                )
            ],
        ),
        (
            "TermExtraction",
            llm_invoke.get_non_reasoning_llm_client,
            TermExtraction,
            [
                SystemMessage(
                    content="Extract the document core concept as a name and one-sentence description."
                ),
                HumanMessage(
                    content="DOCUMENT TEXT:\n\nIndustrial scanner retention policy. "
                    "The code COPPER-829 is retained for 83 months."
                ),
            ],
        ),
    ]
    report: dict[str, object] = {
        "server_version": server_version,
        "model": model,
        "provider": "opt-in ollama",
        "think": False,
        "credential_used": False,
        "cases": [],
    }
    rows: list[dict[str, object]] = []
    for name, builder, schema, messages in cases:
        started = time.monotonic()
        try:
            result = llm_invoke.safe_invoke_with_structured_output(
                builder(), messages, schema
            )
            row: dict[str, object] = {
                "case": name,
                "ok": isinstance(result, schema),
                "result": result.model_dump() if isinstance(result, schema) else None,
            }
        except Exception as exc:
            row = {
                "case": name,
                "ok": False,
                "error_type": type(exc).__name__,
            }
        row["seconds"] = round(time.monotonic() - started, 3)
        row["ok"] = bool(row["ok"] and row["result"] and row["seconds"] < 120)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    report["cases"] = rows
    destination = Path("dev_tools/defa41/evidence/live-ollama-20261228.json")
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if all(row["ok"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
