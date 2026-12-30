# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""LLM client construction and structured-output invocation wrappers."""

import contextlib
import logging
import functools
import inspect
import os
import random
import threading
import time  # noqa: F401 - retained for legacy wrapper integrations
import weakref
from typing import Any, Callable, Iterator, Literal, Type, TypeVar
from urllib.parse import urlsplit

import requests as _requests
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from auto_ontology.utils.model_config import resolve
from auto_ontology.utils import llm_budget as budget

logger = logging.getLogger(__name__)


class StrictLLMOutputModel(BaseModel):
    """Base for LLM structured-output schemas.

    Forbids genuine hallucinated fields (``extra="forbid"``) but first strips any
    key starting with ``$`` — some models leak tool-calling metadata (e.g. a stray
    ``$FUNCTION_NAME`` field echoing the tool name) into the arguments payload,
    which would otherwise fail validation and burn all retry attempts even though
    the real data is fine. Opt a schema into this by inheriting from it instead of
    ``BaseModel``.
    """

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _strip_provider_artifact_keys(cls, data):
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if not k.startswith("$")}
        return data


RETRY_MAX_ATTEMPTS = 3


def _timeout_from_env() -> int:
    raw = os.environ.get("LLM_INVOKE_TIMEOUT_S", "120")
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(
            f"LLM_INVOKE_TIMEOUT_S must be a whole number of seconds, got {raw!r}"
        ) from None
    if value <= 0:
        raise ValueError(f"LLM_INVOKE_TIMEOUT_S must be positive, got {raw!r}")
    return value


LLM_INVOKE_TIMEOUT_S = _timeout_from_env()

# Concurrent LLM requests are unbounded here by default. A process-wide cap used
# to live at this call site, defaulting to 6, to stop semantic compilation's
# nested fan-out (tables x terms) from saturating the endpoint's per-worker
# request cap and drawing HTTP 503s.
#
# The cost was paid by every caller. Callers that already bound their own
# concurrency -- a server handling N requests, an eval running N questions --
# gained nothing and hit a second, lower ceiling they could not see: measured on
# a 60-question benchmark at 12 workers, lifting this cap cut wall clock 25%
# with no change in error rate, because threads sat ~3s per node waiting on the
# semaphore before reaching the network.
#
# Fan-out that needs a bound now asks for one with `limit_inflight`, which
# applies it for the duration of a block. See `run_semantic_compilation`.
LLM_MAX_INFLIGHT = int(os.environ.get("LLM_MAX_INFLIGHT", "0"))

# The process-wide default, from the environment. None means unbounded. This is
# what the guard falls back to whenever no `limit_inflight` block is active.
_ENV_INFLIGHT: threading.BoundedSemaphore | None = (
    threading.BoundedSemaphore(LLM_MAX_INFLIGHT) if LLM_MAX_INFLIGHT > 0 else None
)

# Every `limit_inflight` block currently open, as (max_inflight, semaphore).
# Tracking the whole set rather than a save/restore of one global is what makes
# overlapping blocks safe: two blocks that overlap without nesting exit in the
# opposite order to a stack, and a save/restore would then have each one put
# back the value *it* captured -- dropping the bound of a block still running,
# and leaving a stale bound installed forever once both had exited.
_ACTIVE: list[tuple[int, threading.BoundedSemaphore]] = []
_ACTIVE_LOCK = threading.Lock()

# The bound in force. Rebound only under _ACTIVE_LOCK by `_refresh_inflight`,
# but read on the hot path without it: the read is a single attribute lookup,
# and a caller that reads a semaphore just as its block ends simply waits on a
# still-valid bound for that one invoke. That is a bounded staleness, not a
# correctness problem, and it keeps the lock off every LLM call.
_INFLIGHT: threading.BoundedSemaphore | None = _ENV_INFLIGHT


def _refresh_inflight() -> None:
    """Recompute the bound in force. Caller must hold ``_ACTIVE_LOCK``."""
    global _INFLIGHT
    # The most restrictive bound wins, and LLM_MAX_INFLIGHT is one of them: a
    # block may tighten the process-wide bound but never loosen it, or a
    # deployment that set LLM_MAX_INFLIGHT=1 to stay under a rate limit would
    # get the compilation default instead. Only one semaphore is ever
    # acquired, so nested blocks cannot deadlock against each other.
    bounds = list(_ACTIVE)
    if _ENV_INFLIGHT is not None:
        bounds.append((LLM_MAX_INFLIGHT, _ENV_INFLIGHT))
    _INFLIGHT = min(bounds, key=lambda entry: entry[0])[1] if bounds else None


@contextlib.contextmanager
def limit_inflight(max_inflight: int) -> Iterator[None]:
    """Bound concurrent LLM invokes to *max_inflight* for the duration of the block.

    For call paths whose own parallelism multiplies -- semantic compilation runs
    tables in parallel and fans out again within each -- where the resulting
    request rate can exceed what the endpoint will serve and come back as 503.

    The bound is process-wide, because the fan-out it exists to limit spans
    worker threads the caller does not own. While several blocks overlap the
    most restrictive one applies, in any nesting or interleaving; once the last
    one exits the process returns to ``LLM_MAX_INFLIGHT``. A block never
    loosens ``LLM_MAX_INFLIGHT``: when that is set and lower, it still applies.

    A value of 0 or less registers nothing and leaves any other block's bound
    alone -- "I need no bound" must not mean "remove someone else's".
    """
    if max_inflight <= 0:
        yield
        return
    entry = (max_inflight, threading.BoundedSemaphore(max_inflight))
    with _ACTIVE_LOCK:
        _ACTIVE.append(entry)
        _refresh_inflight()
    try:
        yield
    finally:
        with _ACTIVE_LOCK:
            # Removal is by identity of the semaphore, so concurrent blocks
            # asking for the same size still remove their own entry.
            for index, candidate in enumerate(_ACTIVE):
                if candidate[1] is entry[1]:
                    del _ACTIVE[index]
                    break
            _refresh_inflight()


def _inflight_guard() -> "contextlib.AbstractContextManager[object]":
    """The active concurrency bound, or a no-op when unbounded."""
    semaphore = _INFLIGHT
    return semaphore if semaphore is not None else contextlib.nullcontext()


# Substrings that indicate a transient, retryable server condition.
_RETRYABLE_TOKENS = (
    "429",
    "Too Many Requests",
    "503",
    # A reverse proxy in front of a self-hosted model answers 502 while the
    # model server restarts or reloads. The SDK puts the status in brackets,
    # so "[502]" does not match a 502 that is only part of the message text.
    "[502]",
    "Bad Gateway",
    "ResourceExhausted",
    "Service Unavailable",
    "timed out",
    "APITimeoutError",
    "ReadTimeout",
    # Azure / LiteLLM connection failures
    "Connection error",
    "APIConnectionError",
    "AzureException",
    "InternalServerError",
    "litellm",
)

# Exception *type* names that are always transient/retryable regardless of
# message text. Needed because str(exception) for openai's typed errors
# (e.g. openai.InternalServerError) returns only the message body — never
# the class name — so a message like "upstream connect error or
# disconnect/reset before headers... Connection refused" silently fails
# every _RETRYABLE_TOKENS substring check above even though
# "InternalServerError" is right there in the token list. Matching on
# type(e).__name__ catches these regardless of how the provider phrases
# the underlying message.
_RETRYABLE_EXCEPTION_TYPES = frozenset(
    {
        "InternalServerError",
        "APIConnectionError",
        "APITimeoutError",
        "RateLimitError",
        "ServiceUnavailableError",
    }
)


def _is_retryable(e: Exception) -> bool:
    """Whether *e* signals a transient, retryable server condition."""
    return any(tok in str(e) for tok in _RETRYABLE_TOKENS) or (
        type(e).__name__ in _RETRYABLE_EXCEPTION_TYPES
    )


class _TimeoutSession(_requests.Session):
    """requests.Session that enforces a default timeout on every request."""

    def __init__(self, timeout: float = LLM_INVOKE_TIMEOUT_S, **kwargs):
        super().__init__(**kwargs)
        self._default_timeout = timeout

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", self._default_timeout)
        return super().request(method, url, **kwargs)


T = TypeVar("T", bound=BaseModel)

_REASONING_PROVIDER = os.environ.get("REASONING_PROVIDER", "default").strip().lower()
_NON_REASONING_PROVIDER = (
    os.environ.get("NON_REASONING_PROVIDER", "default").strip().lower()
)
_OLLAMA_THINK = os.environ.get("OLLAMA_THINK", "false").strip().lower()


def _role_settings(prefix: str, provider: str) -> tuple[str, str, str]:
    if provider == "default":
        return (
            resolve(prefix, "ENDPOINT"),
            resolve(prefix, "MODEL"),
            resolve(prefix, "API_KEY"),
        )

    # Preserve explicitly configured shared and legacy settings but never
    # substitute hosted, key-dependent defaults for a local server.
    def configured(field: str, legacy: str) -> str:
        return (
            os.getenv(f"{prefix}_{field}")
            or os.getenv(f"DEFAULT_MODELS_{field}")
            or os.getenv(legacy, "")
        )

    return configured("ENDPOINT", "BASE_URL"), configured("MODEL", "MODEL_NAME"), ""


_BASE_URL, _MODEL_NAME, _API_KEY = _role_settings("REASONING", _REASONING_PROVIDER)
_NON_REASONING_BASE_URL, _NON_REASONING_MODEL_NAME, _NON_REASONING_API_KEY = (
    _role_settings("NON_REASONING", _NON_REASONING_PROVIDER)
)


_OLLAMA_HTTP_SLOT = threading.BoundedSemaphore(1)


def _reset_ollama_slot() -> None:
    global _OLLAMA_HTTP_SLOT
    _OLLAMA_HTTP_SLOT = threading.BoundedSemaphore(1)


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_ollama_slot)


def _budgeted(fn: Callable) -> Callable:
    @functools.wraps(fn)
    def wrapped(
        *args: Any,
        purpose: budget.Purpose | str | None = None,
        semantic_budget: budget.SemanticBudget | None = None,
        cancellation: budget.Cancellation | None = None,
        **kwargs: Any,
    ) -> Any:
        if budget.CURRENT.get() is not None:
            return fn(*args, **kwargs)
        bound = inspect.signature(fn).bind(*args, **kwargs)
        bound.apply_defaults()
        normalized = tuple(bound.arguments.values())
        nr = fn.__name__.endswith("_nr")
        identity = None if nr else _client_identity(normalized[0])
        selected = (
            _provider_for("non_reasoning") if nr else identity[1] if identity else None
        )
        mixed = (
            selected == "default"
            and (nr or identity[0] == "non_reasoning")
            and _provider_for("reasoning") == "ollama"
        )
        if purpose is None or (selected != "ollama" and not mixed):
            return fn(*args, **kwargs)
        try:
            with budget.scope(purpose, semantic_budget, cancellation) as call:
                if mixed:
                    return _mixed_call(fn.__name__, normalized, {}, call)
                if identity and _provider_for(identity[0]) != identity[1]:
                    raise ValueError("Model provider identity changed")
                return fn(*args, **kwargs)
        except Exception:
            if fn.__name__ in {
                "invoke_with_structured_output",
                "safe_invoke_structured_nr",
            }:
                return None
            raise

    return wrapped


def _mixed_call(name: str, args: tuple, kwargs: dict, call: budget.Call) -> Any:
    from auto_ontology.utils.llm_source import execute, SourceFailed

    nr = name.endswith("_nr")
    structured = "structured" in name
    if nr:
        spec = {"factory": {}, "bindings": {}}
        rest = args
    else:
        spec = _source_spec(args[0])
        rest = args[1:]
    messages = rest[0] if structured else [HumanMessage(content=rest[0])]
    schema = (rest[1] if len(rest) > 1 else kwargs["schema"]) if structured else None
    try:
        return execute(spec, name, messages, schema, call)
    except SourceFailed:
        # The source was reaped. Only the original fallback-bearing wrappers
        # may select the single reasoning target, under the original deadline.
        if name == "safe_invoke_with_structured_output":
            raise
        call.remaining()
        target = _budget_fallback()
        if structured:
            try:
                return safe_invoke_with_structured_output(target, messages, schema)
            except Exception:
                if name in {
                    "invoke_with_structured_output",
                    "safe_invoke_structured_nr",
                }:
                    return None
                raise
        return (
            _invoke_text_once(target, rest[0])
            if name == "invoke_text"
            else _safe_invoke_text(target, rest[0])
        )


def _budget_fallback() -> BaseChatModel:
    global _REASONING_FALLBACK_CLIENT
    call = budget.CURRENT.get()
    call.remaining()
    if call.fallback_used:
        raise RuntimeError("Reasoning fallback already selected")
    call.fallback_used = True
    with budget.acquire(_REASONING_FALLBACK_LOCK, call):
        call.remaining()
        if _REASONING_FALLBACK_CLIENT is None:
            _REASONING_FALLBACK_CLIENT = get_llm_client()
        call.remaining()
        client = _REASONING_FALLBACK_CLIENT
        if _client_identity(client) != (
            "reasoning",
            "ollama",
            "no_cross_provider_fallback",
        ):
            raise ValueError("Reasoning fallback identity mismatch")
    logger.info("model_fallback purpose=%s target=ollama count=1", call.purpose)
    return client


class _OllamaChatModel(BaseChatModel):
    """Text-only Ollama chat adapter with native JSON Schema structured output."""

    model: str
    base_url: str
    role: Literal["reasoning", "non_reasoning"]
    temperature: float
    max_tokens: int
    think: bool = False
    timeout: float = LLM_INVOKE_TIMEOUT_S

    @property
    def _llm_type(self) -> str:
        return "ollama_chat"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model": self.model, "base_url": self.base_url, "role": self.role}

    @staticmethod
    def _messages_payload(messages: list[BaseMessage]) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        for message in messages:
            if isinstance(message, SystemMessage):
                role = "system"
            elif isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage) and not (
                message.tool_calls
                or message.invalid_tool_calls
                or message.additional_kwargs.get("tool_calls")
            ):
                role = "assistant"
            else:
                raise ValueError(
                    "Ollama provider supports text system/user/assistant messages only"
                )
            if not isinstance(message.content, str):
                raise ValueError("Ollama provider supports text message content only")
            result.append({"role": role, "content": message.content})
        return result

    def _post(self, messages: list[BaseMessage], schema: type[BaseModel] | None) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages_payload(messages),
            "stream": False,
            "think": self.think,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }
        if schema is not None:
            payload["format"] = schema.model_json_schema()
        call = budget.CURRENT.get()
        with budget.acquire(_OLLAMA_HTTP_SLOT, call, self.timeout):
            if call:
                body = budget.post(
                    f"{self.base_url}/api/chat",
                    payload,
                    call,
                    min(self.timeout, LLM_INVOKE_TIMEOUT_S),
                )
            else:
                # The untagged provider path retains v0.6 transport semantics.
                try:
                    with _requests.Session() as session:
                        session.trust_env = False
                        response = session.post(
                            f"{self.base_url}/api/chat",
                            json=payload,
                            timeout=self.timeout,
                            allow_redirects=False,
                        )
                        if response.status_code != 200:
                            raise RuntimeError(f"Ollama HTTP {response.status_code}")
                        body = response.json()
                except _requests.exceptions.Timeout:
                    raise _requests.exceptions.ReadTimeout("Ollama timed out") from None
                except ValueError:
                    raise ValueError("Invalid Ollama response JSON") from None
                except _requests.RequestException:
                    raise RuntimeError("Connection error contacting Ollama") from None
        if isinstance(body, dict) and (
            body.get("done") is False or body.get("done_reason") == "length"
        ):
            raise ValueError("Incomplete Ollama response")
        message = (
            body.get("message")
            if isinstance(body, dict) and not body.get("error")
            else None
        )
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Ollama response is missing message.content")
        return content

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        content = self._post(messages, None)
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=content))]
        )

    def with_structured_output(
        self,
        schema: type[BaseModel],
        **kwargs: Any,
    ) -> RunnableLambda:
        """Return a runnable that validates native Ollama JSON Schema output."""

        def invoke(messages: list[BaseMessage]) -> BaseModel:
            content = self._post(messages, schema)
            try:
                return schema.model_validate_json(content)
            except ValidationError:
                # The shared retry wrapper logs exceptions and echoes validation
                # errors to the model. Never include the response in either.
                raise ValidationError.from_exception_data(
                    schema.__name__,
                    [
                        {
                            "type": "value_error",
                            "loc": (),
                            "input": None,
                            "ctx": {
                                "error": ValueError(
                                    "Ollama output did not match schema"
                                )
                            },
                        }
                    ],
                ) from None

        return RunnableLambda(invoke)


def _provider_for(role: Literal["reasoning", "non_reasoning"]) -> str:
    provider = _REASONING_PROVIDER if role == "reasoning" else _NON_REASONING_PROVIDER
    if provider not in {"default", "ollama"}:
        variable = (
            "REASONING_PROVIDER" if role == "reasoning" else "NON_REASONING_PROVIDER"
        )
        raise ValueError(f"{variable} must be 'default' or 'ollama'")
    return provider


def purpose_options(
    purpose: budget.Purpose | str,
    client: object | None = None,
    *,
    role: Literal["reasoning", "non_reasoning"] = "non_reasoning",
) -> dict[str, Any]:
    """Pass explicit purposes only to eligible provider paths.

    Kept at call sites so unrelated/default paths retain their public contract.
    Identity is required for already-constructed clients. Selectors decide
    before constructing a role client, including the controlled mixed source.
    """
    identity = _client_identity(client) if client is not None else None
    if client is not None and identity is None:
        return {}
    selected = identity[1] if identity else _provider_for(role)
    actual_role = identity[0] if identity else role
    eligible = selected == "ollama" or (
        actual_role == "non_reasoning" and _provider_for("reasoning") == "ollama"
    )
    return {"purpose": budget.Purpose(purpose)} if eligible else {}


def allow_reasoning_fallback() -> bool:
    """Whether non-reasoning construction errors may use legacy fallback."""
    return _NON_REASONING_PROVIDER == "default"


def _ollama_client(
    *,
    role: Literal["reasoning", "non_reasoning"],
    model: str,
    endpoint: str,
    temperature: float,
    max_tokens: int,
) -> _OllamaChatModel:
    if not model.strip():
        raise ValueError(f"{role.upper()}_MODEL must be configured for Ollama")
    try:
        parsed = urlsplit(endpoint)
        valid = (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            and parsed.username is None
            and parsed.port != 0
            and parsed.path in ("", "/")
            and not parsed.query
            and not parsed.fragment
            and not any(c.isspace() or c in "?#\\" for c in endpoint)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            f"{role.upper()}_ENDPOINT must be an absolute HTTP URL for Ollama"
        )
    if _OLLAMA_THINK not in {"true", "false"}:
        raise ValueError("OLLAMA_THINK must be 'true' or 'false'")
    return _OllamaChatModel(
        model=model,
        base_url=endpoint.rstrip("/"),
        role=role,
        temperature=temperature,
        max_tokens=max_tokens,
        think=_OLLAMA_THINK == "true",
    )


def _build_client(
    *,
    model: str,
    api_key: str,
    base_url: str,
    temperature: float,
    max_tokens: int,
) -> BaseChatModel:
    """Build a chat client for the given model/endpoint.

    OpenAI-family models (``openai/``, ``azure/``, ``aws/`` prefixes) go through
    ``ChatOpenAI``, which supports structured output. Everything else uses
    ``ChatNVIDIA``.
    """
    if model.startswith(("openai/", "azure/", "aws/")):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            # temperature omitted: gpt-5.x/o-series reject any explicit value and
            # only allow the server default (1). Unset => langchain sends no
            # temperature field, so the provider default applies.
            # temperature=temperature,
            max_tokens=max_tokens,
            timeout=LLM_INVOKE_TIMEOUT_S,
            max_retries=0,
        )

    from langchain_nvidia_ai_endpoints import ChatNVIDIA

    client = ChatNVIDIA(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
        # ChatNVIDIA's client passes its own timeout (default 60 s) on every
        # request, which takes precedence over _TimeoutSession's default below.
        timeout=LLM_INVOKE_TIMEOUT_S,
    )
    client._client.get_session_fn = lambda: _TimeoutSession(LLM_INVOKE_TIMEOUT_S)
    return client


def get_llm_client(
    *,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 8192,
) -> BaseChatModel:
    """Create an LLM client for the main reasoning model.

    Parameters
    ----------
    model : str | None
        Override the default ``REASONING_MODEL`` env var for this client.
    """
    provider = _provider_for("reasoning")
    if provider == "ollama":
        client = _ollama_client(
            role="reasoning",
            model=model or _MODEL_NAME,
            endpoint=_BASE_URL,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        _remember_client(client, "reasoning", "ollama", "no_cross_provider_fallback")
        return client
    if not _API_KEY:
        raise EnvironmentError("REASONING_API_KEY is not set")

    client = _build_client(
        model=model or _MODEL_NAME,
        api_key=_API_KEY,
        base_url=_BASE_URL,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    _remember_client(client, "reasoning", "default", "no_cross_provider_fallback")
    return client


def get_non_reasoning_llm_client(
    *,
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 8192,
) -> BaseChatModel:
    """Create an LLM client for the non-reasoning model.

    Uses ``NON_REASONING_API_KEY`` / ``NON_REASONING_ENDPOINT`` /
    ``NON_REASONING_MODEL`` so it can target a different endpoint than the
    main agent model.

    Parameters
    ----------
    model : str | None
        Override the default ``NON_REASONING_MODEL`` env var for this client.
    """
    provider = _provider_for("non_reasoning")
    if provider == "ollama":
        client = _ollama_client(
            role="non_reasoning",
            model=model or _NON_REASONING_MODEL_NAME,
            endpoint=_NON_REASONING_BASE_URL,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        _remember_client(
            client, "non_reasoning", "ollama", "no_cross_provider_fallback"
        )
        return client
    if not _NON_REASONING_API_KEY:
        raise EnvironmentError("NON_REASONING_API_KEY is not set")

    client = _build_client(
        model=model or _NON_REASONING_MODEL_NAME,
        api_key=_NON_REASONING_API_KEY,
        base_url=_NON_REASONING_BASE_URL,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    _remember_client(client, "non_reasoning", "default", "reasoning_fallback")
    _CLIENT_SPECS[id(client)] = dict(
        model=model, temperature=temperature, max_tokens=max_tokens
    )
    try:
        weakref.finalize(client, _CLIENT_SPECS.pop, id(client), None)
    except TypeError:
        pass  # Identity registry retains non-weak-referenceable legacy stubs.
    return client


# Identity of every live non-reasoning client. Model name is not enough: the two
# roles can be configured to the same model string, and the langchain clients
# compare equal by their fields, so a reasoning call must not match a
# non-reasoning client that happens to share its configuration. ``.bind()``
# returns a wrapper whose ``bound`` is the client registered here.
_CLIENT_SPECS: dict[int, dict] = {}

_CLIENT_IDENTITIES: dict[int, tuple[object | None, str, str, str]] = {}
_REASONING_FALLBACK_CLIENT: BaseChatModel | None = None
_REASONING_FALLBACK_LOCK = threading.Lock()

# How many ``bound`` links to follow. Real ``.bind()`` chains are a level or two
# deep; the cap stops the walk on objects whose ``bound`` never ends — a
# ``MagicMock`` returns a fresh mock for every attribute access.
_MAX_BINDING_DEPTH = 8


def _remember_client(
    client: object,
    role: str,
    provider: str,
    fallback_policy: str,
) -> None:
    """Remember provider/role semantics for this client and bounded bind wrappers."""
    client_id = id(client)
    _CLIENT_IDENTITIES[client_id] = (None, role, provider, fallback_policy)
    try:
        weakref.finalize(client, _CLIENT_IDENTITIES.pop, client_id, None)
    except TypeError:
        # Keep non-weak-referenceable clients alive so Python cannot reuse their
        # registered id for an unrelated reasoning client.
        _CLIENT_IDENTITIES[client_id] = (client, role, provider, fallback_policy)


def _remember_non_reasoning(client: object) -> None:
    """Compatibility helper for tests and legacy callers."""
    _remember_client(client, "non_reasoning", "default", "reasoning_fallback")


def _client_identity(llm: object) -> tuple[str, str, str] | None:
    """Find a client identity while following a bounded LangChain `.bound` chain."""
    current = llm
    for _ in range(_MAX_BINDING_DEPTH):
        identity = _CLIENT_IDENTITIES.get(id(current))
        if identity is not None:
            registered, role, provider, fallback_policy = identity
            if registered is None or registered is current:
                return role, provider, fallback_policy
        bound = getattr(current, "bound", None)
        if bound is None or isinstance(bound, (str, bytes, int, float, bool)):
            return None
        current = bound
    return None


def _source_spec(client: object) -> dict[str, Any]:
    bindings = {}
    current = client
    for _ in range(_MAX_BINDING_DEPTH):
        if id(current) in _CLIENT_SPECS:
            return {"factory": _CLIENT_SPECS[id(current)], "bindings": bindings}
        # Only ordinary text stop bindings are replayable. Config/callbacks,
        # credentials and arbitrary SDK objects never cross this boundary.
        values = getattr(current, "kwargs", None)
        if not isinstance(values, dict) or set(values) - {"stop"}:
            break
        if getattr(current, "config", None):
            break
        if "stop" in values:
            stop = values["stop"]
            if not isinstance(stop, list) or not all(isinstance(x, str) for x in stop):
                break
        bindings = {**values, **bindings}
        current = getattr(current, "bound", None)
    raise ValueError("Default client cannot be safely reconstructed")


def is_ollama_client(llm: object) -> bool:
    """Check the provider of the selected client, including bound runnables."""
    identity = _client_identity(llm)
    return identity is not None and identity[1] == "ollama"


def _is_non_reasoning_client(llm: object) -> bool:
    """Whether *llm* is a non-reasoning client, including a ``.bind()`` wrapper."""
    identity = _client_identity(llm)
    return identity is not None and identity[0] == "non_reasoning"


def _get_reasoning_fallback_client() -> BaseChatModel:
    """Build the default reasoning fallback once and reuse its connection pool."""
    global _REASONING_FALLBACK_CLIENT
    if _REASONING_FALLBACK_CLIENT is None:
        with _REASONING_FALLBACK_LOCK:
            if _REASONING_FALLBACK_CLIENT is None:
                _REASONING_FALLBACK_CLIENT = get_llm_client()
    return _REASONING_FALLBACK_CLIENT


def _reasoning_fallback_client(llm: object) -> BaseChatModel | None:
    """The reasoning client when *llm* is non-reasoning, else ``None``.

    A missing reasoning client leaves the original failure in place.
    """
    call = budget.CURRENT.get()
    identity = _client_identity(llm)
    if identity != ("non_reasoning", "default", "reasoning_fallback"):
        return None
    if call:
        return _budget_fallback()
    try:
        return _get_reasoning_fallback_client()
    except Exception:
        logger.warning(
            "Non-reasoning LLM failed and the reasoning LLM client could not be created",
            exc_info=budget.CURRENT.get() is None,
        )
        return None


def _log_non_reasoning_fallback(exc: Exception, schema_name: str | None = None) -> None:
    """Log the handoff from a failed non-reasoning call to the reasoning model."""
    detail = (type(exc).__name__, str(exc)[:120])
    if schema_name is None:
        logger.warning(
            "Non-reasoning LLM exhausted %d retries (%s: %s) — falling back to reasoning LLM",
            RETRY_MAX_ATTEMPTS,
            *detail,
        )
        return
    logger.warning(
        "Non-reasoning LLM exhausted %d retries for %s (%s: %s) — falling back to reasoning LLM",
        RETRY_MAX_ATTEMPTS,
        schema_name,
        *detail,
    )


def _ensure_non_system_message(messages: list[BaseMessage]) -> list[BaseMessage]:
    """Guarantee at least one non-system message.

    Anthropic/Bedrock (via the OpenAI-compatible gateway) reject requests that
    contain only system messages with "bedrock requires at least one non-system
    message". Many agents build a single ``SystemMessage`` prompt, so when no
    user/assistant message is present we promote the last system message to a
    ``HumanMessage`` (its content is the actual instruction). No-op when a
    non-system message already exists.
    """
    if not messages or any(not isinstance(m, SystemMessage) for m in messages):
        return messages
    converted = list(messages)
    converted[-1] = HumanMessage(content=converted[-1].content)
    return converted


def _is_claude(llm: BaseChatModel) -> bool:
    """True when *llm* serves an Anthropic/Claude model, matched by name."""
    model = str(getattr(llm, "model_name", "") or getattr(llm, "model", "") or "")
    lowered = model.lower()
    return "anthropic" in lowered or "claude" in lowered


def _system_messages_first(
    llm: BaseChatModel, messages: list[BaseMessage]
) -> list[BaseMessage]:
    """Move every system message ahead of the conversation for Claude models.

    Claude takes a single system prompt ahead of the conversation, but agents
    can interleave them, e.g. system, user, system, system, user, or a retry
    that appends a system message after the user turn.
    On the inference-api gateway, ``azure/anthropic/*`` rejects every request
    with a system message after a user message, because the gateway attaches
    prompt-cache markers in an order Anthropic refuses::

        messages.1.content.0.cache_control.ttl: a ttl='1h' cache_control block
        must not come after a ttl='5m' cache_control block.

    Measured against the live endpoint: system, user, system, user fails every
    time on ``azure/anthropic/claude-opus-5-5`` and succeeds once the system
    messages lead. Relative order within each group is kept. Other models keep
    the order they were given.
    """
    if not _is_claude(llm):
        return messages
    system = [m for m in messages if isinstance(m, SystemMessage)]
    rest = [m for m in messages if not isinstance(m, SystemMessage)]
    return system + rest


def _structured_output_kwargs(llm: BaseChatModel) -> dict:
    """Pick the ``with_structured_output`` method for *llm*.

    Anthropic/Claude models served through the OpenAI-compatible gateway (e.g.
    ``aws/anthropic/bedrock-claude-opus-4-8``) reject the default json_schema /
    ``response_format`` path ("output_config.format: Extra inputs are not
    permitted"), but they support tool calling — so force ``function_calling``
    for them. Everything else keeps langchain's default (json_schema for
    OpenAI), which is preferred where supported.

    ``tool_choice=None`` suppresses the tool-choice langchain would otherwise set.
    Bedrock behind LiteLLM rejects the request when one is present, because the gateway
    both maps it into ``toolConfig.toolChoice`` and forwards the original
    ``tool_choice.type``::

        The additional field tool_choice/type conflicts with the existing field
        toolConfig.toolChoice.tool. Remove tool_choice/type and try again.

    Measured against the live endpoint: every explicit value ("auto", "any",
    "required", and langchain's default of naming the tool) hits that conflict, and only
    omitting it succeeds. The model still calls the tool without being forced to, and
    the caller retries if it ever answers without one.
    """
    if _is_claude(llm):
        return {"method": "function_calling", "tool_choice": None}
    return {}


def _is_hosted_chat_nvidia(llm: object) -> bool:
    """Whether *llm* is a ``ChatNVIDIA`` client for the hosted NVIDIA API,
    including a ``.bind()`` wrapper.

    Self-hosted NIMs are left to ``with_structured_output``, whose format
    negotiation can fall back to ``response_format`` where ``guided_json`` is
    not supported.
    """
    try:
        from langchain_nvidia_ai_endpoints import ChatNVIDIA
    except ImportError:
        return False
    current = llm
    for _ in range(_MAX_BINDING_DEPTH):
        if isinstance(current, ChatNVIDIA):
            return bool(getattr(current._client, "is_hosted", False))
        bound = getattr(current, "bound", None)
        if bound is None or isinstance(bound, (str, bytes, int, float, bool)):
            return False
        current = bound
    return False


def _response_text(response: object) -> str:
    content = getattr(response, "content", response)
    if isinstance(content, list):
        content = "".join(
            part if isinstance(part, str) else str(part.get("text", ""))
            for part in content
            if isinstance(part, (str, dict))
        )
    return content if isinstance(content, str) else str(content)


def _invoke_guided_json(
    llm: BaseChatModel, messages: list[BaseMessage], schema: Type[T]
) -> T | None:
    """Structured call for ``ChatNVIDIA`` with ``guided_json`` at the payload top level.

    ``ChatNVIDIA.with_structured_output`` (langchain-nvidia-ai-endpoints 1.4.3)
    tries OpenAI ``response_format``, then top-level ``guided_json``, then
    ``nvext.guided_json``, re-raising only the last failure. Against the hosted
    ``integrate.api.nvidia.com`` endpoint ``response_format`` comes back with
    empty content and ``nvext.guided_json`` is rejected with HTTP 400 ("unknown
    field `guided_json`"), so every failed attempt cost three requests and
    surfaced the misleading ``nvext`` 400. Top-level ``guided_json`` is the shape
    the endpoint accepts, and the one self-hosted NIMs are tried with first.

    Parsing here instead of in langchain's forgiving parser means a malformed
    answer raises ``ValidationError`` and reaches the self-correcting retry,
    rather than turning into ``None``. Empty content returns ``None``.

    Thinking is turned off: a hybrid-reasoning model otherwise spends its token
    budget and the request timeout reasoning before it writes any JSON, which
    comes back as empty content or a timeout.
    """
    response = llm.bind(
        guided_json=schema.model_json_schema(),
        chat_template_kwargs={"enable_thinking": False},
    ).invoke(messages)
    text = _response_text(response).strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0].strip()
    if not text:
        return None
    return schema.model_validate_json(text)


def _attempt_limit(llm: object) -> int:
    call = budget.CURRENT.get()
    return (
        min(RETRY_MAX_ATTEMPTS, call.policy.attempts)
        if call and is_ollama_client(llm)
        else RETRY_MAX_ATTEMPTS
    )


def _invoke_text_once(llm: BaseChatModel, prompt: str) -> str:
    response = llm.invoke([HumanMessage(content=prompt)])
    if budget.CURRENT.get():
        budget.CURRENT.get().remaining()
    content = getattr(response, "content", response)
    return content if isinstance(content, str) else str(content)


@_budgeted
def invoke_text(llm: BaseChatModel, prompt: str) -> str:
    """Invoke the LLM with a single system-message *prompt* and return its text.

    Free-text counterpart to :func:`invoke_with_structured_output`, for callers
    that parse the raw response themselves (e.g. the text-to-PQL pipeline).
    A non-reasoning client that fails is retried once on the reasoning model.
    """
    try:
        return _invoke_text_once(llm, prompt)
    except Exception as exc:
        fallback = _reasoning_fallback_client(llm)
        if fallback is None:
            raise
        logger.warning(
            "Non-reasoning LLM call failed (%s: %s) — falling back to reasoning LLM",
            type(exc).__name__,
            str(exc)[:120],
        )
        return _invoke_text_once(fallback, prompt)


def invoke_with_retry(
    llm: BaseChatModel,
    messages: list[BaseMessage],
    *,
    max_attempts: int = RETRY_MAX_ATTEMPTS,
    base_wait: float = 2.0,
    max_wait: float = 60.0,
):
    """``llm.invoke(messages)``, retried with exponential backoff on transient errors.

    For a caller whose call sits in the middle of a longer conversation, where
    giving up means losing everything said so far. The waits double from
    *base_wait* up to *max_wait*, which is how long a saturated or
    rate-limited endpoint needs; the shorter waits of the other helpers here
    do not outlast it. An error that is not transient is raised at once, and
    so is the last one once the attempts run out.
    """
    for attempt in range(max(max_attempts, 1)):
        try:
            with _inflight_guard():
                return llm.invoke(messages)
        except Exception as e:
            if not _is_retryable(e) or attempt >= max_attempts - 1:
                raise
            wait = min(max_wait, base_wait * 2**attempt) + random.uniform(0, 1)
            logger.warning(
                "Retryable LLM error on attempt %d/%d — retrying in %.1fs: %s",
                attempt + 1,
                max_attempts,
                wait,
                str(e)[:120],
            )
            time.sleep(wait)
    raise RuntimeError("invoke_with_retry exhausted its attempts")


def _safe_invoke_text(llm: BaseChatModel, prompt: str) -> str:
    """invoke_text with retry/backoff for 503/429 and the inflight semaphore."""
    messages = [HumanMessage(content=prompt)]
    for attempt in range(_attempt_limit(llm)):
        if budget.CURRENT.get():
            budget.CURRENT.get().remaining()
        try:
            with (
                budget.acquire(_INFLIGHT, budget.CURRENT.get())
                if budget.CURRENT.get()
                else _inflight_guard()
            ):
                response = llm.invoke(messages)
            if budget.CURRENT.get():
                budget.CURRENT.get().remaining()
            content = getattr(response, "content", response)
            return content if isinstance(content, str) else str(content)
        except budget.BudgetExpired:
            raise
        except _requests.exceptions.ReadTimeout:
            logger.error(
                "LLM invoke timed out after %ds on attempt %d/%d",
                LLM_INVOKE_TIMEOUT_S,
                attempt + 1,
                RETRY_MAX_ATTEMPTS,
            )
            if attempt < _attempt_limit(llm) - 1:
                budget.pause(2 ** (attempt + 1) + random.uniform(0, 1))
                continue
            raise
        except Exception as e:
            is_retryable = _is_retryable(e)
            if is_retryable and attempt < _attempt_limit(llm) - 1:
                wait = 2 ** (attempt + 1) + random.uniform(0, 1)
                logger.warning(
                    "Retryable LLM error on attempt %d/%d — retrying in %.1fs: %s",
                    attempt + 1,
                    RETRY_MAX_ATTEMPTS,
                    wait,
                    type(e).__name__ if budget.CURRENT.get() else str(e)[:120],
                )
                budget.pause(wait)
                continue
            raise
    raise RuntimeError("safe_invoke_text exhausted retries")


@_budgeted
def safe_invoke_text(llm: BaseChatModel, prompt: str) -> str:
    """invoke_text with retry/backoff, then the reasoning model if this client is non-reasoning."""
    try:
        return _safe_invoke_text(llm, prompt)
    except Exception as exc:
        fallback = _reasoning_fallback_client(llm)
        if fallback is None:
            raise
        _log_non_reasoning_fallback(exc)
        return _safe_invoke_text(fallback, prompt)


@_budgeted
def safe_invoke_with_structured_output(
    llm: BaseChatModel,
    messages: list[BaseMessage],
    schema: Type[T],
) -> T:
    """LLM structured call with retry."""
    current_messages = _ensure_non_system_message(messages.copy())
    schema_name = getattr(schema, "__name__", str(schema))
    structured_kwargs = _structured_output_kwargs(llm)
    guided_json = _is_hosted_chat_nvidia(llm)

    for attempt in range(_attempt_limit(llm)):
        if budget.CURRENT.get():
            budget.CURRENT.get().remaining()
        try:
            ordered = _system_messages_first(llm, current_messages)
            with (
                budget.acquire(_INFLIGHT, budget.CURRENT.get())
                if budget.CURRENT.get()
                else _inflight_guard()
            ):
                if guided_json:
                    result = _invoke_guided_json(llm, ordered, schema)
                else:
                    result = llm.with_structured_output(
                        schema, **structured_kwargs
                    ).invoke(ordered)
                if (
                    budget.CURRENT.get()
                    and result is not None
                    and not isinstance(result, schema)
                ):
                    result = schema.model_validate(result)
                if budget.CURRENT.get():
                    budget.CURRENT.get().remaining()
        except budget.BudgetExpired:
            raise
        except _requests.exceptions.ReadTimeout:
            logger.error(
                "LLM invoke timed out after %ds on attempt %d/%d for %s",
                LLM_INVOKE_TIMEOUT_S,
                attempt + 1,
                RETRY_MAX_ATTEMPTS,
                schema_name,
            )
            if attempt < _attempt_limit(llm) - 1:
                wait = 2 ** (attempt + 1) + random.uniform(0, 1)
                budget.pause(wait)
                continue
            raise
        except ValidationError as e:
            if attempt < _attempt_limit(llm) - 1:
                if attempt == 0:
                    # First retry: append the error so the model can self-correct.
                    current_messages.append(
                        SystemMessage(
                            content=(
                                "Your previous output did not validate. "
                                f"Validation errors:\n{str(e)}\n"
                                "Please return a **fully valid** object that satisfies the schema. "
                                "Do not omit required fields. Do not include extra keys."
                            )
                        )
                    )
                else:
                    # Subsequent retries: the accumulated error context didn't help —
                    # reset to fresh messages to avoid compounding the confusion.
                    logger.warning(
                        "Structured output still failing after error-context retry "
                        "(attempt %d/%d) for %s — resetting to fresh messages",
                        attempt + 1,
                        RETRY_MAX_ATTEMPTS,
                        schema_name,
                    )
                    current_messages = _ensure_non_system_message(messages.copy())
                continue
            else:
                logger.error(
                    f"Validation failed after {RETRY_MAX_ATTEMPTS} attempts for {schema_name}"
                )
                raise
        except Exception as e:
            is_retryable = _is_retryable(e)
            if is_retryable and attempt < _attempt_limit(llm) - 1:
                wait = 2 ** (attempt + 1) + random.uniform(0, 1)
                logger.warning(
                    "Retryable LLM error (endpoint saturated/rate-limited) on attempt "
                    "%d/%d for %s — retrying in %.1fs",
                    attempt + 1,
                    RETRY_MAX_ATTEMPTS,
                    schema_name,
                    wait,
                )
                budget.pause(wait)
                continue
            logger.error(
                f"Unexpected error on attempt {attempt + 1}/{RETRY_MAX_ATTEMPTS} for {schema_name}: "
                f"{type(e).__name__}: {'budgeted call failed' if budget.CURRENT.get() else e}",
                exc_info=True,
            )
            raise

        if result is None:
            logger.warning(
                "LLM returned None for %s on attempt %d/%d — retrying.",
                schema_name,
                attempt + 1,
                RETRY_MAX_ATTEMPTS,
            )
            if attempt < _attempt_limit(llm) - 1:
                wait = 2 ** (attempt + 1) + random.uniform(0, 1)
                budget.pause(wait)
            continue
        if isinstance(result, schema):
            return result
        return schema.model_validate(result)


@_budgeted
def invoke_with_structured_output(
    llm: BaseChatModel,
    messages: list[BaseMessage],
    schema: Type[T],
) -> T | None:
    """Safe wrapper that returns None on failure.

    A non-reasoning client that still fails after its retries is tried once more
    on the reasoning model. Reasoning clients are not retried on a second model.
    """
    schema_name = getattr(schema, "__name__", str(schema))
    try:
        return safe_invoke_with_structured_output(llm, messages, schema)
    except Exception as e:
        fallback = _reasoning_fallback_client(llm)
        if fallback is not None:
            _log_non_reasoning_fallback(e, schema_name)
            try:
                return safe_invoke_with_structured_output(fallback, messages, schema)
            except Exception as e2:
                logger.error(
                    "Reasoning LLM also failed for %s: %s: %s",
                    schema_name,
                    type(e2).__name__,
                    str(e2)[:120],
                )
                return None
        logger.error(
            f"invoke_with_structured_output failed for {schema_name} after {RETRY_MAX_ATTEMPTS} attempts: "
            f"{type(e).__name__}: {'budgeted call failed' if budget.CURRENT.get() else e}",
            exc_info=budget.CURRENT.get() is None,
        )
        return None


@_budgeted
def safe_invoke_text_nr(prompt: str) -> str:
    """Free-text call on the non-reasoning LLM.

    ``safe_invoke_text`` retries, then falls back to the reasoning model for
    that single call when the non-reasoning endpoint stays down.
    """
    try:
        client = get_non_reasoning_llm_client()
    except Exception as exc:
        if not allow_reasoning_fallback():
            raise
        _log_non_reasoning_fallback(exc)
        client = _get_reasoning_fallback_client()
    return safe_invoke_text(client, prompt)


@_budgeted
def safe_invoke_structured_nr(
    messages: list[BaseMessage],
    schema: Type[T],
) -> T | None:
    """Structured call on the non-reasoning LLM.

    ``invoke_with_structured_output`` retries, then falls back to the reasoning
    model for that single call. Returns ``None`` when both models fail.
    """
    try:
        client = get_non_reasoning_llm_client()
    except Exception as exc:
        if not allow_reasoning_fallback():
            raise
        schema_name = getattr(schema, "__name__", str(schema))
        _log_non_reasoning_fallback(exc, schema_name)
        try:
            client = _get_reasoning_fallback_client()
        except Exception as fallback_exc:
            logger.error(
                "Reasoning LLM also failed for %s: %s: %s",
                schema_name,
                type(fallback_exc).__name__,
                str(fallback_exc)[:120],
            )
            return None
    return invoke_with_structured_output(client, messages, schema)
