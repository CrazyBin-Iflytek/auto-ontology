<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 SDD v0.6 addendum — opt-in Ollama structured output

Status: proposed for SDD review. This revises the v0.5 proposal (`9d4be161`) and supplements approved SDD v0.3 (`14f8a14a`). The changes below define the Ollama opt-in call path against all existing client factories and fallback wrappers, including construction errors. Product implementation remains gated on SDD PASS.

## Context and scope

The actual application adapter probes against the configured local Ollama-compatible `/v1` endpoint showed `QuestionIntentModel` returning no schema-valid object and `TermExtraction` sometimes exceeding the harness deadline. Direct Ollama `/api/chat` calls with `think:false` returned structured data quickly. The creator authorized an opt-in Ollama compatibility path in comment `01a2bb69-fa1a-7402-a0ff-9828877364cc` and required SDD review before product changes.

Implement an opt-in Ollama provider adapter in `auto_ontology/utils/llm_invoke.py` and provider-focused tests. Preserve the existing default provider path and the existing fallback behavior for default non-reasoning clients. No dependency, lockfile or deployment-default change is proposed.

## Configuration and client construction

- Add `REASONING_PROVIDER` and `NON_REASONING_PROVIDER`. Each accepts `default` (unset-equivalent) or `ollama`, with `default` as the default. Unknown values fail client construction with a safe configuration error naming the selector only.
- Resolve and validate the selected provider before checking the role's API key. For `default`, keep the existing required-key check and existing `_build_client` behavior byte-for-byte in semantics. A default provider with a missing key still raises the same role-specific `EnvironmentError` before client construction.
- For `ollama`, an empty role API key is valid and client construction must succeed without an API key. If that role's key is non-empty, ignore it. Never attach it to an Ollama request, include it in exception text, or log it. Existing endpoint/model env resolution remains in effect.
- For an `ollama` role, use that role's configured endpoint and model (`REASONING_ENDPOINT` / `REASONING_MODEL` or `NON_REASONING_ENDPOINT` / `NON_REASONING_MODEL`). Treat endpoint as the Ollama HTTP origin, trim a trailing slash, and target `/api/chat`. Do not infer provider from URL/model/key and do not silently switch providers.
- `OLLAMA_THINK` accepts case-insensitive `true` or `false`, defaults to `false` for Ollama, and is ignored by `default` providers. Invalid values fail before network I/O with no secret values in the message.
- Register each constructed client with identity metadata containing role (`reasoning` or `non_reasoning`), provider (`default` or `ollama`) and fallback policy. Identity lookup must follow the same bounded `.bound` chain used for existing client wrappers. Default non-reasoning clients retain `reasoning_fallback`. Explicit Ollama clients receive `no_cross_provider_fallback`.

## Structured request and response

The Ollama adapter implements the existing `BaseChatModel` structured invocation contract, allowing callers to continue using `safe_invoke_with_structured_output` and the existing Pydantic schemas.

- Convert supported text messages to Ollama `{role, content}` entries preserving order and content. Unsupported multimodal/tool forms fail explicitly. This compatibility path is text-only.
- For schema `S`, send `POST {endpoint}/api/chat` with `{model, messages, stream:false, think:OLLAMA_THINK, format:S.model_json_schema()}`. Use the existing configured per-request timeout. Do not introduce a second adapter retry loop.
- Parse `message.content` as JSON and validate with the exact Pydantic schema `S`. Return a schema-valid object through the normal model result shape. Empty/missing content, invalid JSON, schema mismatch, HTTP failure, network error or timeout is a failed invoke. No missing/invalid structured result may be converted to successful `None` or plain text.
- Never log prompt, response body, API key, auth header or other credentials. Since Ollama requests ignore configured role API keys, do not send Authorization headers.

## Retry and fallback semantics

- Existing `safe_invoke_with_structured_output` retry rules and finite `RETRY_MAX_ATTEMPTS` remain in force for one selected client. Each attempt targets that same provider. The adapter adds no retry layer.
- Both fallback-capable public wrappers, `invoke_with_structured_output` and `safe_invoke_text`, consult registered client identity after their selected client's existing retry path fails. The opt-in Ollama `no_cross_provider_fallback` policy terminates with that provider's failure. `invoke_with_structured_output` returns its existing `None` failure result after recording the error. `safe_invoke_with_structured_output` and `safe_invoke_text` preserve their existing propagated failure behavior. No reasoning client is constructed or invoked as fallback for an Ollama client.
- A `default` non-reasoning client keeps the existing single reasoning fallback behavior. If its configured reasoning role is explicitly `ollama`, that fallback uses the configured Ollama reasoning client, since the default non-reasoning client is the failed source. This does not authorize fallback from an Ollama-origin client.
- A `default` reasoning client retains its existing no-fallback behavior. No provider change is inferred after an error.
- Provider selection is authoritative for both construction and invocation. When the non-reasoning selector is explicitly `ollama`, every non-reasoning entry point must fail closed on any invalid selector value, missing/invalid endpoint or model configuration, adapter construction exception, request exception, timeout, or schema failure. These errors must never be caught and replaced with a reasoning-client call. If the selector itself is invalid, preserve and surface that configuration error without attempting either provider.
- This rule applies to `safe_invoke_structured_nr` and `safe_invoke_text_nr` when `get_non_reasoning_llm_client()` fails, so these wrappers must inspect validated provider intent before invoking their existing construction-error fallback. It also applies to `invoke_text` when passed a registered non-reasoning Ollama client, and to `safe_invoke_text` and `invoke_with_structured_output` as already specified. No route may interpret an Ollama opt-in construction error as an ordinary default non-reasoning failure.
- When the non-reasoning selector is `default`, all existing fallback paths remain unchanged, including construction-error fallback in both `safe_invoke_structured_nr` and `safe_invoke_text_nr`, and call-error fallback in `invoke_text`, `safe_invoke_text`, and `invoke_with_structured_output`. The fallback target is the reasoning role's selected provider, including Ollama when reasoning is explicitly configured as Ollama. A failure originating from an Ollama client still cannot fall back again.
- Ingestion keeps its existing failure/retry state behavior, and Chat keeps its existing terminal error event behavior. Neither reports a successful answer when an Ollama structured call fails.

## Version support

Support stable Ollama server versions `>=0.9.0` and `<1.0.0` for this opt-in path. The required API behavior is `/api/chat` with `stream:false`, boolean `think`, and `format` accepting a JSON Schema object. Reject or document as unsupported pre-release builds and versions outside this range. Before a live probe, record the server API version from `GET /api/version`, exact model identifier, response schema-validity and elapsed time. Do not record credentials. The pinned compatibility floor and current live environment version must be verified during implementation. If a server reports a supported numeric version but does not honor `think` or schema `format`, the live probe fails and the deployment is not accepted.

## TDD and acceptance matrix

1. **Default regressions.** With both selectors unset, assert the same existing default client constructors and request behavior. Missing reasoning or non-reasoning API key still raises the existing role-specific error before any client is made.
2. **No-key construction.** With `REASONING_PROVIDER=ollama` and empty reasoning key, `get_llm_client` constructs the Ollama client. With `NON_REASONING_PROVIDER=ollama` and empty non-reasoning key, `get_non_reasoning_llm_client` constructs and registers it. Assert no HTTP call occurs during construction. Repeat with non-empty role keys and assert neither key is sent nor logged.
3. **Provider selection.** Test each role selected as default and Ollama independently. Assert only that role's endpoint/model is used and the other role's selection is unaffected. Invalid selectors and invalid `OLLAMA_THINK` fail before HTTP. Default requests contain no Ollama-specific payload or route.
4. **Request/response mapping.** Mock HTTP and assert exact `/api/chat` URL, `stream:false`, boolean `think`, JSON Schema `format`, ordered role/content mapping, configured timeout, and no Authorization header. Assert valid JSON returns the exact schema object. Empty/missing content, malformed JSON, invalid schema, 4xx/5xx, connection failure and timeout fail. Count Ollama HTTP attempts and assert at most `RETRY_MAX_ATTEMPTS` per wrapper invocation.
5. **Fallback identity and invocation counts.** Test through every relevant wrapper with injected clients/counters. (a) reasoning=default, non-reasoning=ollama: exhaust calls through `invoke_with_structured_output`, `safe_invoke_text`, and `invoke_text` on the non-reasoning Ollama client. Assert bounded Ollama requests and zero reasoning constructions/requests. (b) Configure non-reasoning Ollama with invalid selector/endpoint or inject adapter construction failure, then call `safe_invoke_structured_nr` and `safe_invoke_text_nr`. Assert original configuration/construction failure is preserved and neither reasoning client construction nor request occurs. (c) reasoning=ollama, non-reasoning=default: fail default non-reasoning via `safe_invoke_structured_nr`, `safe_invoke_text_nr`, `invoke_with_structured_output` and `safe_invoke_text`, and assert the existing fallback invokes the Ollama reasoning client as the target, bounded by that target's retry count. (d) both roles=ollama: a failure originating from either role never invokes the other role's client. (e) both roles=default: existing default non-reasoning construction and call fallback paths still occur once, while default reasoning does not fall back. Include `.bind()` wrappers to prove identity survives wrapping.
6. **Live compatibility probes.** In the authorized isolated test environment, use the actual application adapter for reasoning `QuestionIntentModel` and non-reasoning `TermExtraction`. Both must return schema-valid non-empty objects within the 120-second acceptance harness limit. Record `/api/version`, model identifiers, synthetic structured output and elapsed time, never credentials.
7. **Conditional end-to-end.** Only after both live probes pass, retry synthetic scan PDF and genuine binary DOC uploads in the isolated database. Require terminal `ready`, prescribed answer, unique document/chunk/page or table provenance, and identical persisted answer/source after conversation refresh. HTTP 202 alone is queue acceptance, not readiness.

All approved SDD v0.3 OCR/DOC, recovery, provenance, performance, deployment and privacy criteria remain unchanged. Adapter unit tests alone do not satisfy upload, answer, citation or conversation acceptance.

## Implementation boundary and review gate

Expected code impact is `auto_ontology/utils/llm_invoke.py` and focused tests in `auto_ontology/utils/tests/test_llm_invoke.py`, plus only the smallest integration tests needed for role selection/fallback identity. Update deployment/environment docs only if operator-visible configuration examples are added. No product source change is authorized until this v0.6 addendum passes SDD review. On PASS, implement tests first, then behavior. On FAIL, revise this document only. Do not enter functional review until the v0.3 end-to-end evidence is complete.
