# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for the prewarmed chat worker's request loop."""

from typing import Any

from pytest import MonkeyPatch

from auto_ontology.server.chat import worker as worker_module


class _FakeQueue:
    """Queue stub: yields queued messages, then ends the loop like a closed pipe."""

    def __init__(self, items: list[Any] | None = None) -> None:
        self._items = list(items or [])
        self.puts: list[Any] = []

    def get(self) -> Any:
        if self._items:
            return self._items.pop(0)
        # The real loop returns when the pipe closes; this ends the test cleanly.
        raise EOFError

    def put(self, item: Any) -> None:
        self.puts.append(item)


def _run_loop(
    monkeypatch: MonkeyPatch,
    connector_batches: list[list[str]],
    *,
    evidence: str | None = None,
) -> dict:
    """Drive one ASK through ``_worker_loop`` and return the agent payload it built.

    ``connector_batches`` is what successive ``get_connectors()`` calls return, so a
    worker that booted before the store was reachable can be simulated with ``[[], [...]]``.
    """
    # Importing the agent module builds LLM clients at import time and lets an
    # EnvironmentError escape when no key is configured. Stub the factories before that
    # import is triggered below; the clients are never used, since stream_agent_response
    # is replaced too. (Patching the env instead is not enough — model config resolution
    # is cached, so an earlier import in the same session wins.)
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_llm_client", lambda *a, **k: None
    )
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_non_reasoning_llm_client",
        lambda *a, **k: None,
    )

    remaining = list(connector_batches)

    def fake_get_connectors() -> list[str]:
        return remaining.pop(0) if remaining else []

    captured: dict = {}

    def fake_stream(payload: dict) -> Any:
        captured.update(payload)
        return iter(())

    monkeypatch.setattr("auto_ontology.connectors.get_connectors", fake_get_connectors)
    monkeypatch.setattr(
        "auto_ontology.utils.get_data_objects_retriever", lambda: "data"
    )
    monkeypatch.setattr(
        "auto_ontology.utils.get_semantic_objects_retriever", lambda: "semantic"
    )
    monkeypatch.setattr(
        "auto_ontology.server.chat.settings_dal.fetch_acronyms", lambda: []
    )
    monkeypatch.setattr(
        "auto_ontology.server.chat.settings_dal.fetch_custom_prompts", lambda: ""
    )
    monkeypatch.setattr(
        "auto_ontology.retrieval.text_to_sql.main.stream_agent_response", fake_stream
    )

    in_q = _FakeQueue([(worker_module._MSG_ASK, ("q", None, None, None, [], evidence))])
    worker_module._worker_loop(in_q, _FakeQueue())
    return captured


def test_worker_reresolves_connectors_before_building_the_payload(
    monkeypatch: MonkeyPatch,
) -> None:
    """A worker that booted with no connections must heal on the next question.

    Regression: the payload was built from a reference captured *before* the lazy
    re-resolve, so rebinding the local did not reach it and every question kept
    failing with "missing required 'connectors'" until the pod restarted.
    """
    payload = _run_loop(monkeypatch, connector_batches=[[], ["healed-connector"]])

    assert payload["connectors"] == ["healed-connector"]


def test_worker_reuses_the_boot_connectors_when_they_are_present(
    monkeypatch: MonkeyPatch,
) -> None:
    """The healthy path must not re-resolve — that would query the store per question."""
    payload = _run_loop(monkeypatch, connector_batches=[["boot-connector"]])

    assert payload["connectors"] == ["boot-connector"]
    assert payload["question"] == "q"
    assert payload["evidence"] == ""


def test_worker_forwards_evidence_without_changing_question(
    monkeypatch: MonkeyPatch,
) -> None:
    payload = _run_loop(
        monkeypatch,
        connector_batches=[["boot-connector"]],
        evidence="status means accounts.status",
    )

    assert payload["question"] == "q"
    assert payload["processing_question"] == "q"
    assert payload["evidence"] == "status means accounts.status"


def test_failed_ollama_init_does_not_switch_follow_up_provider(
    monkeypatch: MonkeyPatch,
) -> None:
    from unittest.mock import MagicMock
    from auto_ontology.utils import llm_invoke
    import auto_ontology.retrieval.text_to_sql.main  # noqa: F401

    monkeypatch.setattr(llm_invoke, "_NON_REASONING_PROVIDER", "ollama")
    build = MagicMock()
    monkeypatch.setattr(llm_invoke, "get_llm_client", build)
    monkeypatch.setattr(
        llm_invoke,
        "get_non_reasoning_llm_client",
        MagicMock(side_effect=ValueError("missing model")),
    )
    monkeypatch.setattr("auto_ontology.connectors.get_connectors", lambda: [])
    monkeypatch.setattr(
        "auto_ontology.utils.get_data_objects_retriever", lambda: "data"
    )
    monkeypatch.setattr(
        "auto_ontology.utils.get_semantic_objects_retriever", lambda: "semantic"
    )
    output = _FakeQueue()
    worker_module._worker_loop(_FakeQueue(), output)
    build.assert_not_called()
    assert "missing model" in str(output.puts)


def test_failed_ollama_init_never_sends_chart_or_interactive_request_to_reasoning(
    monkeypatch: MonkeyPatch,
) -> None:
    from unittest.mock import MagicMock
    import pytest
    from auto_ontology.server.chat import router
    from auto_ontology.utils import llm_invoke
    from auto_ontology.retrieval.interactive import coordinator

    monkeypatch.setattr(llm_invoke, "_NON_REASONING_PROVIDER", "ollama")
    monkeypatch.setattr(router, "_non_reasoning_llm", None)
    monkeypatch.setattr(router, "_reasoning_llm", object())
    monkeypatch.setattr(router, "is_visualization_enabled", lambda: True)
    chart = MagicMock()
    monkeypatch.setattr(router, "analyze_and_visualize", chart)
    router._build_charts_event(MagicMock(), {"sql_response_from_db": [[1]]})
    chart.assert_not_called()
    monkeypatch.setattr(coordinator, "_fast_llm", None)
    monkeypatch.setattr(
        llm_invoke,
        "get_non_reasoning_llm_client",
        MagicMock(side_effect=ValueError("missing model")),
    )
    monkeypatch.setattr(coordinator, "_get_llm", MagicMock())
    with pytest.raises(ValueError, match="missing model"):
        coordinator._get_fast_llm()
    coordinator._get_llm.assert_not_called()


def test_kill_signals_owner_before_terminating_process():
    from unittest.mock import Mock
    import threading

    worker = worker_module.PrewarmedWorker.__new__(worker_module.PrewarmedWorker)
    worker._cancel = threading.Event()
    process = Mock()
    process.is_alive.side_effect = [True, False]
    process.join.side_effect = lambda **kw: (
        None
        if worker._cancel.is_set()
        else (_ for _ in ()).throw(AssertionError("no owner signal"))
    )
    worker._proc = process
    worker.kill()
    assert worker._cancel.is_set()
    process.terminate.assert_not_called()
