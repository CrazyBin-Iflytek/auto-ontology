# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Reproduce the local-only adapter probe without loading credential files."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import time


def main() -> None:
    """Probe the two schema boundaries with the saved local model settings."""
    for role in ("REASONING", "NON_REASONING", "DEFAULT_MODELS"):
        os.environ.update(
            {
                f"{role}_ENDPOINT": "http://127.0.0.1:11434/v1",
                f"{role}_MODEL": "defa33-qwen3:8b-ctx16k",
                f"{role}_API_KEY": "local-placeholder",
            }
        )
    os.environ["LLM_INVOKE_TIMEOUT_S"] = "120"
    # Resolve the application configuration after setting this process's local
    # triplets. The local endpoint needs no real credential.
    from langchain_core.messages import HumanMessage, SystemMessage

    from auto_ontology.retrieval.text_to_sql.agents.question_intent import (
        QuestionIntentModel,
        create_question_intent_prompt,
    )
    from auto_ontology.utils import llm_invoke
    from unstructured_ao.extract import TermExtraction

    llm_invoke.RETRY_MAX_ATTEMPTS = 1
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
    report = {
        "head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "model": "defa33-qwen3:8b-ctx16k",
        "timeout_seconds": 120,
        "wrapper_attempts": 1,
        "cases": [],
    }
    for name, builder, schema, messages in cases:
        start = time.monotonic()
        try:
            result = llm_invoke.safe_invoke_with_structured_output(
                builder(), messages, schema
            )
            row = {
                "case": name,
                "ok": isinstance(result, schema),
                "result": result.model_dump() if isinstance(result, schema) else None,
            }
        except Exception as exc:
            row = {
                "case": name,
                "ok": False,
                "error_type": type(exc).__name__,
                "error": str(exc)[:300],
            }
        row["seconds"] = round(time.monotonic() - start, 3)
        report["cases"].append(row)
        destination = Path(".multica/defa41-adapter-current.json")
        destination.parent.mkdir(exist_ok=True)
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(row, ensure_ascii=False), flush=True)
    raise SystemExit(0 if all(row["ok"] for row in report["cases"]) else 1)


if __name__ == "__main__":
    main()
