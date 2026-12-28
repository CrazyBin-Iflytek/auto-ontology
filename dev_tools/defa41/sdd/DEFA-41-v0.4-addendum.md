<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 SDD v0.4 addendum — opt-in Ollama structured output

Status: proposed for SDD review. This addendum supplements approved SDD v0.3 (`14f8a14a`) only for the explicitly authorized local Ollama compatibility gap. It does not authorize implementation until this addendum passes SDD review.

## Context and scope

The actual application adapter probes against the configured local Ollama-compatible `/v1` endpoint showed `QuestionIntentModel` returning no schema-valid object and `TermExtraction` sometimes exceeding the harness deadline. The supported Ollama `/api/chat` endpoint with `think:false` returned structured data quickly in direct probes. The installed ChatNVIDIA client does not forward that Ollama-specific option. The creator authorized an opt-in Ollama compatibility path in comment `01a2bb69-fa1a-7402-a0ff-9828877364cc` and required this SDD gate before product changes.

Implement an opt-in provider adapter for Ollama structured chat in `auto_ontology/utils/llm_invoke.py` and provider-focused tests. Existing provider selection, default endpoints, model names, request payloads, retry behavior and structured-output handling remain unchanged unless the corresponding role explicitly selects the Ollama provider. No dependency, lockfile or deployment-default change is proposed.

## Configuration contract

- Add `REASONING_PROVIDER` and `NON_REASONING_PROVIDER`, each accepting `default` (unset-equivalent) or `ollama`. Unknown values fail client construction with a safe configuration error. The default is `default` for both roles.
- When a role selects `ollama`, use that role's existing `REASONING_ENDPOINT` / `NON_REASONING_ENDPOINT` and `REASONING_MODEL` / `NON_REASONING_MODEL`. The endpoint is the Ollama HTTP origin, optionally ending in `/`; requests target `/api/chat`. This selector prevents accidentally sending Ollama fields to NVIDIA, OpenAI-compatible, Azure or other endpoints.
- `OLLAMA_THINK` is an optional boolean and defaults to `false` only for a role explicitly selecting `ollama`. Values other than case-insensitive `true` or `false` fail configuration validation. No key or credential is newly required for local Ollama. Existing API key resolution remains untouched for default providers.
- Do not infer provider from URL, model name, API key or response errors. Do not silently fall back between provider implementations.

## Structured request and response

The Ollama adapter implements the existing `BaseChatModel` structured invocation contract so existing callers continue to use `safe_invoke_with_structured_output` and existing Pydantic schemas.

- Convert the current `SystemMessage`, `HumanMessage` and other supported chat messages to Ollama `{role, content}` messages, preserving order and text. Unsupported multimodal/tool message forms return an explicit safe unsupported-input error. This task uses text-only structured calls.
- For a schema `S`, send `POST {endpoint}/api/chat` with JSON `{model, messages, stream:false, think:OLLAMA_THINK, format:S.model_json_schema()}`. Do not use free-form JSON mode when a schema is available. Respect the existing configured timeout and set the transport timeout explicitly. Do not log prompt, response body, model credentials or authorization headers.
- Read `message.content`, parse it as JSON, then validate using the exact Pydantic schema `S`. Return the validated model/object through the normal LangChain result shape. Empty content, invalid JSON, missing content, schema mismatch or non-success HTTP status is an invocation error and follows the existing structured invocation retry/error semantics. It must never be converted to `None` success or unstructured text success.
- Network errors and timeouts remain retryable only under existing `safe_invoke_with_structured_output` retry rules, with the existing finite attempt cap. Each HTTP request uses the configured timeout. No additional hidden retry loop is introduced in the adapter.
- Keep the existing hosted-provider fallback behavior for clients whose role is `default`; a role explicitly configured as `ollama` must not switch provider after an Ollama failure.

## Failure and compatibility semantics

- Configuration errors fail before network I/O with the relevant variable name and no secret values.
- Ollama HTTP/network/timeout/invalid JSON/schema failures produce a failed structured invocation via the established error path. Ingestion must retain its existing failed/retry state semantics, and Chat must retain its existing terminal error event semantics. Neither path may report success with missing structured fields.
- Changing either provider selector from `default` back to `default` restores the existing client path without migration. No persisted document, chunk, vector or API schema changes are required.
- The adapter is text-only for this change. Tool calls, image messages and streaming are out of scope and fail explicitly if passed to this provider.

## TDD and acceptance matrix

1. Defaults: with both selectors unset, assert the same existing client class, endpoint/model values, payload construction and structured-output path as before.
2. Opt-in routing: for each role independently, assert `ollama` constructs the Ollama adapter with only that role's endpoint/model and never constructs ChatNVIDIA or ChatOpenAI. Unknown selector and invalid `OLLAMA_THINK` fail before HTTP.
3. Request mapping: mock the HTTP transport and assert exact URL, `stream:false`, `think:false` by default, schema JSON in `format`, ordered role/content mapping, timeout, and absence of credentials from logs.
4. Response validation: valid schema JSON returns the exact Pydantic object. Empty response, malformed JSON, missing `message.content`, invalid schema, HTTP 4xx/5xx, connection failure and timeout each fail according to existing retry policy. Assert request count is bounded by `RETRY_MAX_ATTEMPTS`; no adapter-internal retry occurs.
5. Isolation: opt-in Ollama errors do not fall back to a different provider. Default provider tests prove no Ollama-specific field or route leaks into its requests.
6. Live compatibility probes: under the authorized isolated test environment and protected local settings, run the application's actual `QuestionIntentModel` structured call with the reasoning role and `TermExtraction` structured call with the non-reasoning role. Both must return schema-valid non-empty objects within the 120-second acceptance harness limit. Record model identifiers, structured results with synthetic input, and elapsed times, never credentials.
7. Conditional end-to-end: only if both live probes pass, retry synthetic scan PDF and genuine binary DOC uploads in the isolated database. Require terminal `ready`, ask the prescribed question, verify answer and unique document/chunk/page or table provenance, then refresh/reopen the conversation and verify persisted answer and sources. HTTP 202 alone is only acceptance/queue evidence.

The existing SDD v0.3 OCR/DOC, recovery, provenance, performance, deployment and privacy acceptance criteria remain unchanged. Passing the adapter unit tests alone does not satisfy upload, answer, citation or conversation acceptance.

## Implementation boundary and review gate

Expected code impact is limited to `auto_ontology/utils/llm_invoke.py` plus focused tests in `auto_ontology/utils/tests/test_llm_invoke.py` and any smallest integration test needed to verify role selection. Update deployment/environment documentation only if implementation adds operator-visible configuration examples; do not alter defaults. First submit this addendum for SDD review. On PASS, implement tests first, then adapter behavior. On FAIL, revise this document only. Do not enter functional review until the original SDD v0.3 end-to-end evidence is complete.
