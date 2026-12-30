# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Bounded, JSON-only subprocess boundary for mixed-provider source calls.

The parent owns the deadline and fallback. This child can only reconstruct a
registered default factory and execute the source, and never selects a target.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import time
from typing import Any
from pydantic import BaseModel
from langchain_core.messages import BaseMessage

from auto_ontology.utils import llm_budget as budget


class SourceFailed(RuntimeError):
    pass


def schemas() -> dict[str, type[BaseModel]]:
    # A fixed registry, never an import path or executable object from a pipe.
    from unstructured_ao.extract import TermExtraction, AttributeExtractionResult
    from auto_ontology.retrieval.text_to_sql.agents.question_intent import (
        QuestionIntentModel,
    )
    from auto_ontology.retrieval.entity_coverage.models import QuestionExtractionModel
    from auto_ontology.retrieval.text_to_sql.agents.document_answer import (
        DocumentRelevanceDecision,
    )

    return {
        s.__name__: s
        for s in (
            TermExtraction,
            AttributeExtractionResult,
            QuestionIntentModel,
            QuestionExtractionModel,
            DocumentRelevanceDecision,
        )
    }


def execute(
    spec: dict[str, Any],
    mode: str,
    messages: list[BaseMessage],
    schema: type[BaseModel] | None,
    call: budget.Call,
) -> BaseModel | str:
    """Return only after this invocation's process group is confirmed reaped."""
    from auto_ontology.utils import llm_invoke as ll

    if schema is not None and schemas().get(schema.__name__) is not schema:
        raise ValueError("Unsupported mixed-provider schema")
    data = []
    for message in messages:
        if message.type not in {"system", "human", "ai"} or not isinstance(
            message.content, str
        ):
            raise ValueError("Mixed-provider source accepts text messages only")
        data.append({"type": message.type, "content": message.content})
    request = json.dumps(
        dict(
            spec=spec,
            mode=mode,
            messages=data,
            schema=None if schema is None else schema.__name__,
            deadline=call.deadline,
        )
    )
    if call.remaining() <= 1:
        raise budget.BudgetExpired("Insufficient source startup and cleanup budget")
    start = time.monotonic()
    proc = None
    # The source owns its original concurrency token until confirmed exit.
    with budget.acquire(ll._INFLIGHT, call):
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", __name__],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                start_new_session=True,
            )
            first = True
            while True:
                left = call.remaining() - 1  # reserve bounded process-group cleanup
                if left <= 0:
                    raise budget.BudgetExpired("Mixed-provider source deadline reached")
                try:
                    output, _ = proc.communicate(
                        request if first else None, timeout=min(0.05, left)
                    )
                    break
                except subprocess.TimeoutExpired:
                    first = False
            call.remaining()
            if proc.returncode != 0:
                raise SourceFailed("Default source process failed")
            try:
                response = json.loads(output)
            except ValueError:
                raise SourceFailed("Invalid default source result") from None
            if not response.get("ok"):
                raise SourceFailed(
                    "Default source failed: " + response.get("error", "UnknownError")
                )
            return (
                schema.model_validate(response["result"])
                if schema
                else str(response["result"])
            )
        finally:
            if proc is not None:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait(timeout=0.5)
                # If wait fails this exception propagates, so fallback cannot run.
                for pipe in (proc.stdin, proc.stdout, proc.stderr):
                    if pipe:
                        pipe.close()
            logging.getLogger(__name__).info(
                "model_source purpose=%s elapsed=%.3f reaped=%s",
                call.purpose,
                time.monotonic() - start,
                proc is not None and proc.poll() is not None,
            )


def main() -> None:
    # SDK/library logs must never travel back through the result pipe.
    logging.disable(logging.CRITICAL)
    result_pipe = os.fdopen(os.dup(sys.stdout.fileno()), "w")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    try:
        from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
        from auto_ontology.utils import llm_invoke as ll

        request = json.load(sys.stdin)
        if request["deadline"] <= time.monotonic():
            raise budget.BudgetExpired("Source deadline reached")
        spec = request["spec"]
        if ll._provider_for("non_reasoning") != "default":
            raise ValueError("Mixed source role changed")
        client = ll.get_non_reasoning_llm_client(**spec["factory"])
        if spec["bindings"]:
            client = client.bind(**spec["bindings"])
        types = {"human": HumanMessage, "system": SystemMessage, "ai": AIMessage}
        messages = [types[m["type"]](content=m["content"]) for m in request["messages"]]
        if request["schema"]:
            schema = schemas()[request["schema"]]
            result = ll.safe_invoke_with_structured_output(client, messages, schema)
            if result is None:
                raise SourceFailed("Empty source result")
            result = result.model_dump(mode="json")
        elif request["mode"] == "invoke_text":
            result = ll._invoke_text_once(client, messages[0].content)
        else:
            result = ll._safe_invoke_text(client, messages[0].content)
        response = {"ok": True, "result": result}
    except Exception as exc:
        # Error messages and traceback may contain remote data or credentials.
        response = {"ok": False, "error": type(exc).__name__}
    json.dump(response, result_pipe)
    result_pipe.close()


if __name__ == "__main__":
    main()
