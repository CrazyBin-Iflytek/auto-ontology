# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Behavior at public model wrapper and real HTTP boundaries."""

import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel

from auto_ontology.utils import llm_invoke as ll


class Result(BaseModel):
    value: str


@contextmanager
def server(responses, delay=0):
    counts = dict(calls=0, active=0, peak=0, payloads=[], headers=[])
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with lock:
                counts["calls"] += 1
                index = counts["calls"] - 1
                counts["active"] += 1
                counts["peak"] = max(counts["peak"], counts["active"])
                counts["payloads"].append(body)
                counts["headers"].append(dict(self.headers))
            try:
                time.sleep(delay)
                content = responses[min(index, len(responses) - 1)]
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                data = json.dumps(
                    {"done": True, "message": {"content": content}}
                ).encode()
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with lock:
                    counts["active"] -= 1

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}", counts
    finally:
        http.shutdown()
        http.server_close()
        thread.join()


def local(monkeypatch, url, role="reasoning"):
    monkeypatch.setattr(
        ll,
        "_REASONING_PROVIDER" if role == "reasoning" else "_NON_REASONING_PROVIDER",
        "ollama",
    )
    monkeypatch.setattr(
        ll, "_BASE_URL" if role == "reasoning" else "_NON_REASONING_BASE_URL", url
    )
    return (
        ll.get_llm_client if role == "reasoning" else ll.get_non_reasoning_llm_client
    )(model="existing-test")


def test_tagged_call_limits_validation_retries_and_keeps_schema(monkeypatch):
    with server(["{}", "{}", '{"value":"third attempt must never occur"}']) as (
        url,
        counts,
    ):
        client = local(monkeypatch, url).bind()
        with pytest.raises(Exception):
            ll.safe_invoke_with_structured_output(
                client, [ll.HumanMessage(content="private")], Result, purpose="term"
            )
        assert counts["calls"] == 2
        assert counts["payloads"][0]["format"]["title"] == "Result"
        assert all("Authorization" not in h for h in counts["headers"])


def test_logical_deadline_returns_none_and_never_falls_back(monkeypatch):
    from auto_ontology.utils import llm_budget as b

    monkeypatch.setattr(b, "POLICIES", {b.Purpose.TERM: b.Policy(0.15, 2, 0.1)})
    with server(['{"value":"late"}'], delay=0.4) as (url, counts):
        client = local(monkeypatch, url, "non_reasoning")
        monkeypatch.setattr(
            ll, "get_llm_client", lambda: pytest.fail("must not construct fallback")
        )
        start = time.monotonic()
        assert (
            ll.invoke_with_structured_output(
                client, [ll.HumanMessage(content="x")], Result, purpose="term"
            )
            is None
        )
        assert time.monotonic() - start < 0.5
        assert counts["calls"] == 1


def test_mixed_factory_failure_uses_one_budget_and_ollama_target(monkeypatch):
    from auto_ontology.utils import llm_budget as b
    from unstructured_ao.extract import TermExtraction

    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setenv("NON_REASONING_PROVIDER", "default")
    monkeypatch.setenv("NON_REASONING_API_KEY", "")
    monkeypatch.setenv("DEFAULT_MODELS_API_KEY", "")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setattr(ll, "_REASONING_FALLBACK_CLIENT", None)
    ledger = b.SemanticBudget(12)
    with server(['{"name":"retention","description":"retention policy"}']) as (
        url,
        counts,
    ):
        local(monkeypatch, url)
        start = time.monotonic()
        result = ll.safe_invoke_structured_nr(
            [ll.HumanMessage(content="x")],
            TermExtraction,
            purpose="term",
            semantic_budget=ledger,
        )
        assert result is not None
        assert counts["calls"] == 1
        assert 0 < ledger.remaining < 12
        assert abs((12 - ledger.remaining) - (time.monotonic() - start)) < 0.1


def test_shared_slot_queue_expiry_cancel_and_reuse(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from auto_ontology.utils import llm_budget as b

    monkeypatch.setattr(
        b, "POLICIES", {**b.POLICIES, b.Purpose.INTENT: b.Policy(0.2, 2, 0.08)}
    )
    with server(['{"value":"ok"}'], delay=0.18) as (url, counts):
        first = local(monkeypatch, url)
        second = local(monkeypatch, url, "non_reasoning").bind()
        with ThreadPoolExecutor(3) as pool:
            holding = pool.submit(
                ll.safe_invoke_with_structured_output,
                first,
                [ll.HumanMessage(content="x")],
                Result,
                purpose="term",
            )
            limit = time.monotonic() + 2
            while counts["calls"] == 0 and time.monotonic() < limit:
                time.sleep(0.005)
            assert (
                ll.invoke_with_structured_output(
                    second, [ll.HumanMessage(content="x")], Result, purpose="intent"
                )
                is None
            )
            assert holding.result().value == "ok"
            tasks = [
                pool.submit(ll.safe_invoke_text, first, "x", purpose="answer"),
                pool.submit(ll.invoke_text, second, "x"),
                pool.submit(
                    ll.safe_invoke_with_structured_output,
                    second,
                    [ll.HumanMessage(content="x")],
                    Result,
                    purpose="term",
                ),
            ]
            for task in tasks:
                task.result()
        assert counts["peak"] == 1
        assert counts["calls"] == 4
        cancel = b.Cancellation()
        cancel.cancel()
        with pytest.raises(b.InvocationCancelled):
            ll.safe_invoke_text(first, "x", purpose="answer", cancellation=cancel)
        assert counts["calls"] == 4
        assert ll.safe_invoke_text(first, "x", purpose="answer")


def test_scoped_question_extraction_cannot_use_original_as_success(monkeypatch):
    from auto_ontology.retrieval.entity_coverage.agents.question_extraction import (
        QuestionExtractionAgent,
    )
    from auto_ontology.retrieval.text_to_sql.base import AgentExecutionError

    with server(
        [
            '{"sanitized_question":"", "required_entity_name":[], "subject":"", "used_glossary_names":[]}'
        ]
    ) as (url, counts):
        client = local(monkeypatch, url)
        state = {
            "llm": client,
            "question": "retention-mixed.pdf 第4页是什么？",
            "path_state": {"document_preprocessing_budget": True},
        }
        with pytest.raises(AgentExecutionError):
            QuestionExtractionAgent().execute(state)
        assert counts["calls"] == 1


def test_mixed_hung_source_is_reaped_and_cannot_spend_fallback(monkeypatch):
    from auto_ontology.utils import llm_budget as b
    from unstructured_ao.extract import TermExtraction

    monkeypatch.setattr(b, "POLICIES", {b.Purpose.TERM: b.Policy(1, 2, 12)})
    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    with server(['{"value":"late"}'], delay=15) as (source_url, source):
        monkeypatch.setenv("NON_REASONING_PROVIDER", "default")
        monkeypatch.setenv("NON_REASONING_MODEL", "openai/test")
        monkeypatch.setenv("NON_REASONING_ENDPOINT", source_url + "/v1")
        monkeypatch.setenv("NON_REASONING_API_KEY", "nonsecret-test-key")
        with server(['{"name":"forbidden", "description":"late"}']) as (
            target_url,
            target,
        ):
            local(monkeypatch, target_url)
            started = time.monotonic()
            assert (
                ll.safe_invoke_structured_nr(
                    [ll.HumanMessage(content="x")], TermExtraction, purpose="term"
                )
                is None
            )
            assert time.monotonic() - started < 12.5
            assert target["calls"] == 0
            assert source["calls"] == 1


@pytest.mark.parametrize(
    "purpose,seconds",
    [
        ("intent", 65),
        ("question", 75),
        ("term", 95),
        ("attributes", 115),
        ("relevance", 85),
        ("answer", 95),
    ],
)
def test_public_wrappers_select_frozen_limits_and_no_secrets(
    monkeypatch, caplog, purpose, seconds
):
    import logging

    caplog.set_level(logging.INFO)
    with server(['{"value":"ok"}']) as (url, counts):
        client = local(monkeypatch, url)
        assert (
            ll.safe_invoke_with_structured_output(
                llm=client,
                messages=[ll.HumanMessage(content="PRIVATE_BODY")],
                schema=Result,
                purpose=purpose,
            ).value
            == "ok"
        )
    assert f"total_limit={seconds}.000" in caplog.text
    assert "PRIVATE_BODY" not in caplog.text


def test_empty_semantic_budget_constructs_no_client(monkeypatch):
    from auto_ontology.utils import llm_budget as b

    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "ollama")
    monkeypatch.setattr(
        ll, "get_non_reasoning_llm_client", lambda: pytest.fail("zero budget factory")
    )
    assert (
        ll.safe_invoke_structured_nr(
            [], Result, purpose="term", semantic_budget=b.SemanticBudget(0)
        )
        is None
    )


def test_cancel_active_request_closes_connection_before_reusing_slot(monkeypatch):
    import select
    from concurrent.futures import ThreadPoolExecutor
    from auto_ontology.utils import llm_budget as b

    entered, closed = threading.Event(), threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            entered.set()
            # Observe real client close, not the parent's Future finishing.
            ready, _, _ = select.select([self.connection], [], [], 3)
            if ready and self.connection.recv(1) == b"":
                closed.set()

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        client = local(monkeypatch, f"http://127.0.0.1:{http.server_port}")
        signal = b.Cancellation()
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(
                ll.safe_invoke_text, client, "x", purpose="answer", cancellation=signal
            )
            assert entered.wait(2)
            signal.cancel()
            with pytest.raises(b.InvocationCancelled):
                future.result(timeout=2)
            assert closed.wait(1)
        with server(["ok"]) as (url, counts):
            assert (
                ll.safe_invoke_text(local(monkeypatch, url), "x", purpose="answer")
                == "ok"
            )
            assert counts["calls"] == 1
    finally:
        http.shutdown()
        http.server_close()
        thread.join()


@pytest.mark.parametrize(
    "wrapper",
    [
        "safe_invoke_text_nr",
        "safe_invoke_structured_nr",
        "invoke_text",
        "safe_invoke_text",
        "invoke_with_structured_output",
    ],
)
def test_mixed_wrappers_share_original_deadline_and_single_target(monkeypatch, wrapper):
    from auto_ontology.utils import llm_budget as b
    from unstructured_ao.extract import TermExtraction

    monkeypatch.setenv("NON_REASONING_PROVIDER", "default")
    monkeypatch.setenv("NON_REASONING_API_KEY", "")
    monkeypatch.setenv("DEFAULT_MODELS_API_KEY", "")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setattr(ll, "_REASONING_FALLBACK_CLIENT", None)
    seen = []
    original = b.post

    def observe(*args):
        seen.append((args[2].deadline, args[2].started, args[2].fallback_used))
        return original(*args)

    monkeypatch.setattr(b, "post", observe)
    with server(['{"name":"Retention", "description":"Policy"}']) as (url, counts):
        local(monkeypatch, url)
        arguments = []
        if not wrapper.endswith("_nr"):
            monkeypatch.setattr(ll, "_NON_REASONING_API_KEY", "nonsecret-test-key")
            monkeypatch.setattr(ll, "_NON_REASONING_MODEL_NAME", "openai/test")
            arguments.append(ll.get_non_reasoning_llm_client())
        if "structured" in wrapper:
            arguments.extend([[ll.HumanMessage(content="x")], TermExtraction])
        else:
            arguments.append("x")
        assert getattr(ll, wrapper)(*arguments, purpose="term") is not None
        assert counts["calls"] == 1
        assert len(seen) == 1 and seen[0][2]
        assert seen[0][0] - seen[0][1] == 95


def test_fallback_lock_is_charged_to_original_budget(monkeypatch):
    from auto_ontology.utils import llm_budget as b

    monkeypatch.setattr(b, "POLICIES", {b.Purpose.TERM: b.Policy(1, 2, 6)})
    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setenv("NON_REASONING_PROVIDER", "default")
    monkeypatch.setenv("NON_REASONING_API_KEY", "")
    monkeypatch.setenv("DEFAULT_MODELS_API_KEY", "")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    with server(["{}"]) as (url, counts):
        local(monkeypatch, url)
        from unstructured_ao.extract import TermExtraction

        with ll._REASONING_FALLBACK_LOCK:
            start = time.monotonic()
            assert (
                ll.safe_invoke_structured_nr([], TermExtraction, purpose="term") is None
            )
            assert time.monotonic() - start < 6.3
        assert counts["calls"] == 0


def _spawn_budget_client(url, output, mixed):
    """Spawn entry also runs in a daemon Chat-like process."""
    from concurrent.futures import ThreadPoolExecutor
    from auto_ontology.utils import llm_invoke as child
    from unstructured_ao.extract import TermExtraction

    if mixed:
        result = child.safe_invoke_structured_nr([], TermExtraction, purpose="term")
        output.put(result is not None)
    else:
        client = child.get_llm_client()
        with ThreadPoolExecutor(2) as pool:
            calls = [
                pool.submit(child.safe_invoke_text, client, "x", purpose="answer")
                for _ in range(2)
            ]
            output.put(all(call.result() for call in calls))


@pytest.mark.parametrize("mixed", [False, True])
def test_spawn_daemon_worker_has_own_slot_and_can_reap_source(monkeypatch, mixed):
    import multiprocessing as mp

    with server(['{"name":"Retention", "description":"Policy"}'], delay=0.05) as (
        url,
        counts,
    ):
        for key, value in {
            "REASONING_PROVIDER": "ollama",
            "REASONING_MODEL": "existing-test",
            "REASONING_ENDPOINT": url,
            "NON_REASONING_PROVIDER": "default" if mixed else "ollama",
            "NON_REASONING_API_KEY": "",
            "DEFAULT_MODELS_API_KEY": "",
            "NVIDIA_API_KEY": "",
        }.items():
            monkeypatch.setenv(key, value)
        context = mp.get_context("spawn")
        output = context.Queue()
        process = context.Process(
            target=_spawn_budget_client, args=(url, output, mixed), daemon=True
        )
        process.start()
        try:
            assert output.get(timeout=18)
            process.join(timeout=5)
            assert process.exitcode == 0
        finally:
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)
            output.close()
            output.join_thread()
        assert counts["calls"] == (1 if mixed else 2)
        assert counts["peak"] == 1


def test_unsafe_mixed_binding_is_rejected_before_network(monkeypatch):
    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setattr(ll, "_REASONING_PROVIDER", "ollama")
    monkeypatch.setattr(ll, "_NON_REASONING_MODEL_NAME", "openai/test")
    monkeypatch.setattr(ll, "_NON_REASONING_API_KEY", "nonsecret-test-key")
    with server(["forbidden"]) as (url, counts):
        monkeypatch.setattr(ll, "_NON_REASONING_BASE_URL", url + "/v1")
        client = ll.get_non_reasoning_llm_client().bind(
            headers={"x-private": "do not forward"}
        )
        with pytest.raises(ValueError, match="safely reconstructed"):
            ll.safe_invoke_text(client, "x", purpose="answer")
        assert counts["calls"] == 0


@pytest.mark.parametrize(
    "original,rewritten,expected",
    [
        (
            "In warranty-zh.doc Table 2 what is the term?",
            "What is the term?",
            ["intent", "question"],
        ),
        (
            "What is the term?",
            "In warranty-zh.doc Table 2 what is the term?",
            [None, None],
        ),
    ],
)
def test_question_preprocessing_uses_original_scope(
    monkeypatch, original, rewritten, expected
):
    from auto_ontology.retrieval.text_to_sql.agents import question_intent as intent
    from auto_ontology.retrieval.entity_coverage.agents import (
        question_extraction as extraction,
    )
    from auto_ontology.retrieval.entity_coverage.models import QuestionExtractionModel

    selected = []

    def classify(client, messages, schema, **options):
        selected.append(options.get("purpose"))
        return intent.QuestionIntentModel(
            question_type="information",
            calculation_subtype=None,
            target_db=None,
            rewritten_question=rewritten,
            extracted_evidence="",
            relevant_sql_example_numbers=[],
        )

    def identify(client, messages, schema, **options):
        selected.append(options.get("purpose"))
        return QuestionExtractionModel(
            sanitized_question=rewritten,
            required_entity_name=["term"],
            subject="term",
            used_glossary_names=[],
        )

    monkeypatch.setattr(intent, "invoke_with_structured_output", classify)
    monkeypatch.setattr(extraction, "invoke_with_structured_output", identify)
    client = local(monkeypatch, "http://127.0.0.1:1")
    state = {
        "llm": client,
        "question": original,
        "initial_question": original,
        "path_state": {},
    }
    state.update(intent.QuestionIntentAgent().execute(state))
    extraction.QuestionExtractionAgent().execute(state)
    assert selected == expected


def test_failed_semantic_call_exhausts_balance_and_next_window_sends_nothing(
    monkeypatch,
):
    from auto_ontology.utils import llm_budget as b
    from unstructured_ao.extract import extract_term

    balance = b.SemanticBudget(0.1)
    with server(['{"name":"late", "description":"late"}'], delay=0.3) as (url, counts):
        local(monkeypatch, url, "non_reasoning")
        with pytest.raises(RuntimeError, match="Term extraction failed"):
            extract_term("x", semantic_budget=balance)
        assert balance.remaining == 0
        with pytest.raises(RuntimeError, match="Term extraction failed"):
            extract_term("x", semantic_budget=balance)
        assert counts["calls"] == 1


def test_pure_default_purpose_retains_three_attempts_and_single_fallback(monkeypatch):
    from auto_ontology.utils import llm_budget as b

    class Adapter:
        def __init__(self, fail):
            self.calls = 0
            self.fail = fail

        def with_structured_output(self, *args, **kwargs):
            return self

        def invoke(self, messages):
            assert b.CURRENT.get() is None
            self.calls += 1
            if self.fail:
                raise RuntimeError("503")
            return Result(value="default")

    source, target = Adapter(True), Adapter(False)
    monkeypatch.setattr(ll, "_REASONING_PROVIDER", "default")
    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setattr(ll, "_NON_REASONING_API_KEY", "nonsecret-test-key")
    monkeypatch.setattr(ll, "_REASONING_FALLBACK_CLIENT", target)
    monkeypatch.setattr(ll, "_build_client", lambda **kwargs: source)
    monkeypatch.setattr(ll.time, "sleep", lambda seconds: None)
    client = ll.get_non_reasoning_llm_client()
    result = ll.invoke_with_structured_output(client, [], Result, purpose="term")
    assert result.value == "default"
    assert source.calls == 3 and target.calls == 1


def test_mixed_target_correction_keeps_deadline_and_stops_at_two(monkeypatch):
    from auto_ontology.utils import llm_budget as b
    from unstructured_ao.extract import TermExtraction

    monkeypatch.setattr(ll, "_NON_REASONING_PROVIDER", "default")
    monkeypatch.setattr(ll, "_REASONING_FALLBACK_CLIENT", None)
    for name in ("NON_REASONING_API_KEY", "DEFAULT_MODELS_API_KEY", "NVIDIA_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("NON_REASONING_PROVIDER", "default")
    calls = []
    original = b.post

    def observed(url, payload, call, configured):
        calls.append((call.deadline, call.request_seconds(configured)))
        return original(url, payload, call, configured)

    monkeypatch.setattr(b, "post", observed)
    ledger = b.SemanticBudget(10)
    with server(["{}", "{}", '{"name":"forbidden","description":"third"}']) as (
        url,
        counts,
    ):
        local(monkeypatch, url)
        assert (
            ll.safe_invoke_structured_nr(
                [], TermExtraction, purpose="term", semantic_budget=ledger
            )
            is None
        )
        assert counts["calls"] == 2
        assert len({d for d, _ in calls}) == 1
        assert 0 < calls[1][1] < calls[0][1] < 10
        assert 0 < ledger.remaining < 10


def _spawn_owned_request(cancel_event, output):
    from auto_ontology.utils import llm_budget as child_budget
    from auto_ontology.utils import llm_invoke as child

    with child_budget.owner_cancellation(child_budget.Cancellation(cancel_event)):
        try:
            child.safe_invoke_text(child.get_llm_client(), "x", purpose="answer")
        except child_budget.InvocationCancelled:
            acquired = child._OLLAMA_HTTP_SLOT.acquire(blocking=False)
            if acquired:
                child._OLLAMA_HTTP_SLOT.release()
            output.put(acquired)
            return
    output.put(False)


def test_chat_owner_cancellation_closes_spawned_http_and_releases_slot(monkeypatch):
    import multiprocessing as mp
    import select
    from auto_ontology.server.chat.worker import PrewarmedWorker

    entered, closed = threading.Event(), threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            entered.set()
            ready, _, _ = select.select([self.connection], [], [], 5)
            if ready and self.connection.recv(1) == b"":
                closed.set()

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    for key, value in {
        "REASONING_PROVIDER": "ollama",
        "REASONING_MODEL": "existing-test",
        "REASONING_ENDPOINT": f"http://127.0.0.1:{http.server_port}",
        "REASONING_API_KEY": "",
    }.items():
        monkeypatch.setenv(key, value)
    context = mp.get_context("spawn")
    event = context.Event()
    output = context.Queue()
    process = context.Process(
        target=_spawn_owned_request, args=(event, output), daemon=True
    )
    worker = PrewarmedWorker.__new__(PrewarmedWorker)
    worker._proc, worker._cancel = process, event
    process.start()
    try:
        assert entered.wait(15)
        worker.kill()
        assert closed.wait(1), "owner cancellation left its HTTP connection open"
        assert output.get(timeout=1), "connection owner did not release its slot"
        assert process.exitcode == 0, "cooperative cleanup needed forced termination"
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        output.close()
        output.join_thread()
        http.shutdown()
        http.server_close()
        thread.join()
