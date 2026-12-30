# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Per-logical-call deadlines and cancellation for the opt-in model path."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import logging
import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Iterator

import httpx
from requests.exceptions import ReadTimeout

logger = logging.getLogger(__name__)


class Purpose(StrEnum):
    INTENT = "intent"
    QUESTION = "question"
    TERM = "term"
    ATTRIBUTES = "attributes"
    RELEVANCE = "relevance"
    ANSWER = "answer"


@dataclass(frozen=True)
class Policy:
    request: float
    attempts: int
    total: float


POLICIES = MappingProxyType(
    {
        Purpose.INTENT: Policy(30, 2, 65),
        Purpose.QUESTION: Policy(35, 2, 75),
        Purpose.TERM: Policy(45, 2, 95),
        Purpose.ATTRIBUTES: Policy(75, 2, 115),
        Purpose.RELEVANCE: Policy(40, 2, 85),
        Purpose.ANSWER: Policy(45, 2, 95),
    }
)


class BudgetExpired(ReadTimeout):
    """Logical deadline or queue exhaustion, never eligible for retry/fallback."""


class InvocationCancelled(BudgetExpired):
    """The owner withdrew this invocation."""


class Cancellation:
    """Thread-safe owner signal. Also accepts a process-shared Event."""

    def __init__(self, event: Any = None) -> None:
        self.event = event if event is not None else threading.Event()

    def cancel(self) -> None:
        self.event.set()

    def check(self) -> None:
        if self.event.is_set():
            raise InvocationCancelled("Model invocation cancelled")


@dataclass
class SemanticBudget:
    remaining: float = 300.0


@dataclass
class Call:
    purpose: Purpose
    deadline: float
    policy: Policy
    cancel: Cancellation
    started: float = field(default_factory=time.monotonic)
    fallback_used: bool = False
    attempt: int = 0

    def remaining(self) -> float:
        self.cancel.check()
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise BudgetExpired("Model invocation budget exhausted")
        return left

    def request_seconds(self, configured: float) -> float:
        if configured <= 0:
            raise ValueError("LLM_INVOKE_TIMEOUT_S must be positive")
        return min(self.policy.request, configured, self.remaining())


CURRENT: contextvars.ContextVar[Call | None] = contextvars.ContextVar(
    "model_call", default=None
)
OWNER_CANCEL: contextvars.ContextVar[Cancellation | None] = contextvars.ContextVar(
    "model_owner", default=None
)


@contextlib.contextmanager
def owner_cancellation(cancel: Cancellation) -> Iterator[None]:
    token = OWNER_CANCEL.set(cancel)
    try:
        yield
    finally:
        OWNER_CANCEL.reset(token)


@contextlib.contextmanager
def scope(
    purpose: Purpose | str,
    semantic: SemanticBudget | None = None,
    cancellation: Cancellation | None = None,
) -> Iterator[Call]:
    prior = CURRENT.get()
    if prior:
        prior.remaining()
        yield prior
        return
    policy = POLICIES[Purpose(purpose)]
    start = time.monotonic()
    call = Call(
        Purpose(purpose),
        start
        + min(
            policy.total, semantic.remaining if semantic is not None else policy.total
        ),
        policy,
        cancellation or OWNER_CANCEL.get() or Cancellation(),
        start,
    )
    token = CURRENT.set(call)
    try:
        call.remaining()
        yield call
        call.remaining()
    finally:
        duration = time.monotonic() - start
        if semantic is not None:
            semantic.remaining = max(0, semantic.remaining - duration)
        logger.info(
            "model_budget purpose=%s total_limit=%.3f elapsed=%.3f remaining=%.3f semantic_remaining=%s",
            call.purpose,
            policy.total,
            duration,
            max(0, call.deadline - time.monotonic()),
            None if semantic is None else round(semantic.remaining, 3),
        )
        CURRENT.reset(token)


@contextlib.contextmanager
def acquire(
    semaphore: Any, call: Call | None = None, timeout: float | None = None
) -> Iterator[None]:
    if semaphore is None:
        if call:
            call.remaining()
        yield
        return
    start = time.monotonic()
    deadline = (
        call.deadline if call else start + timeout if timeout is not None else None
    )
    held = False
    try:
        while not held:
            if call:
                call.remaining()
            left = None if deadline is None else deadline - time.monotonic()
            if left is not None and left <= 0:
                raise BudgetExpired("Model request queue expired")
            held = semaphore.acquire(
                timeout=min(0.05, left) if left is not None else 0.05
            )
        if call:
            call.remaining()
            logger.info(
                "model_queue purpose=%s seconds=%.3f",
                call.purpose,
                time.monotonic() - start,
            )
        yield
    finally:
        if held:
            semaphore.release()


def pause(seconds: float) -> None:
    call = CURRENT.get()
    if call is None:
        time.sleep(seconds)
        return
    if seconds >= call.remaining():
        raise BudgetExpired("Model retry cannot fit remaining budget")
    logger.info("model_backoff purpose=%s seconds=%.3f", call.purpose, seconds)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        call.remaining()
        time.sleep(min(0.05, max(0, end - time.monotonic())))
    call.remaining()


async def _http(
    url: str, payload: dict[str, Any], call: Call, configured: float
) -> httpx.Response:
    seconds = call.request_seconds(configured)
    single_deadline = min(call.deadline, time.monotonic() + seconds)
    started = time.monotonic()
    call.attempt += 1
    outcome = "cancelled"
    logger.info(
        "model_http_start purpose=%s attempt=%d request_limit=%.3f configured=%.3f effective=%.3f attempts_limit=%d offset=%.3f deadline_offset=%.3f",
        call.purpose,
        call.attempt,
        call.policy.request,
        configured,
        seconds,
        call.policy.attempts,
        started - call.started,
        call.deadline - call.started,
    )
    async with httpx.AsyncClient(
        trust_env=False,
        follow_redirects=False,
        transport=httpx.AsyncHTTPTransport(retries=0),
    ) as client:

        async def send() -> httpx.Response:
            async with asyncio.timeout(max(0, single_deadline - time.monotonic())):
                return await client.post(url, json=payload, timeout=seconds)

        task = asyncio.create_task(send())
        try:
            while not task.done():
                call.remaining()
                await asyncio.wait({task}, timeout=min(0.05, call.remaining()))
            call.remaining()
            response = await task
            outcome = "response"
            return response
        except BaseException as exc:
            outcome = type(exc).__name__
            raise
        finally:
            closing = time.monotonic()
            if not task.done():
                task.cancel()
            # The connection is closed before the synchronous holder returns
            # and releases the request slot, including explicit owner cancellation.
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            logger.info(
                "model_http_end purpose=%s attempt=%d outcome=%s seconds=%.3f cleanup=%.3f",
                call.purpose,
                call.attempt,
                outcome,
                time.monotonic() - started,
                time.monotonic() - closing,
            )


def post(
    url: str, payload: dict[str, Any], call: Call, configured: float
) -> dict[str, Any]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Synchronous model invocation requires a worker thread")
    try:
        response = asyncio.run(_http(url, payload, call, configured))
    except BudgetExpired:
        raise
    except (TimeoutError, httpx.TimeoutException):
        raise ReadTimeout("Ollama request timed out") from None
    except httpx.HTTPError:
        raise RuntimeError("Connection error contacting Ollama") from None
    if response.status_code != 200:
        raise RuntimeError(f"Ollama HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise ValueError("Invalid Ollama response JSON") from None
