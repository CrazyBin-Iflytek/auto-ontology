<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 implementation evidence

Implementation follows SDD v0.3 at `14f8a14a`, approved in comment `01a2ba7c-f34c-7895-9072-bac2bb978ac0`. The spelling correction to `post_process_cells` is included.

## Scope and status

S1–S4 implementation is present, but the implementation evidence package is incomplete and is not submitted for functional review yet. No black-box validation was started. The repository's pre-existing `AGENTS.md` change and private `.multica/` workspace data are preserved.

## TDD and automated checks

- Capability/routing, OCR coverage, parser isolation, recovery, provenance, API, and UI cases were developed with failing tests followed by implementation.
- Final focused locked-environment run `uv run --frozen pytest unstructured_ao/tests/test_docling_extract.py unstructured_ao/tests/test_ocr_coverage.py unstructured_ao/tests/test_parse_worker.py unstructured_ao/tests/test_ingest_recovery.py -q` passed 32 tests with 3 skips.
- `uv run ruff check ...` passed. Frontend Vitest passed 2 tests and `npm run lint` completed with one existing `window.location.href` warning.
- Full `uv run --frozen pytest -q` reached 2,584 passed and 152 skipped, with one unrelated failure caused by inherited `BASE_URL` selecting the local model in a unit test, and 13 catalog database setup errors because the configured source database user cannot create databases. This is not a clean full-suite pass.
- A plain system-Python focused run failed because that interpreter lacks `reportlab`; the locked project environment run above passed.
- `git diff --check` passed.

## Real parsing and storage evidence

- Real English and Chinese scans, mixed native/scanned pages, genuine binary `.doc` tables, and a cross-page table were parsed. The cross-page table retained `page=2` and `pages=[2,3]`.
- Five real-model OCR fault injections covered missing native body text under force mode, missing mixed-page native title, and recognition absent from final blocks. They passed.
- An isolated test database was used for structured ingestion and semantic compilation. Missing OCR model manifest returned API 503 while health/live remained 200 and the document count did not change.
- Expanded Compose configuration routes clients and both migrations to the dedicated `auto_ontology_defa41_test` database, container port 5432 and host port 55441.
- `uv run --frozen python dev_tools/defa41/recovery_probe.py` passed against the isolated database. It terminated a child process immediately after vector-store commit (exit 77), then resumed in a fresh process. The final document was ready with one chunk and exactly one matching vector, the orphan ID was gone, the unrelated document snapshot hash stayed unchanged, and a controlled cleanup failure stopped ingestion before writes.
- UI/API upload was repeated with a refreshed authenticated session and all 11 synthetic files were accepted with HTTP 202. Parsing produced a real 10.2-second parse log with peak RSS 725,484 KiB. The full upload batch remains processing because semantic embedding/extraction calls to the local Qwen endpoint time out, so terminal states for every upload are not established.
- Real Chat requests still do not produce a terminal result. The actual failure stage is `QuestionIntentModel` in the text-to-SQL graph, followed by `TermExtraction` during uploads. HTTP calls exceed the agent's 120-second bound and Ollama's 60-second read timeout, causing fallback to the reasoning model. Direct Ollama requests using the API's `think:false` parameter returned structured JSON in 0.55 seconds and a representative answer in 6.87 seconds. The installed LangChain adapter does not pass this Ollama-specific parameter. Required support is a compatible local model adapter or a responsive approved inference endpoint. The acceptance harness reports the missing terminal SSE event explicitly. No answer/source or conversation replay assertion is claimed.

## Performance and deployment gaps

- The initial 300-page parse completed conversion in 809.5 seconds with peak RSS about 3.68 GiB, then took 993.2 seconds overall, exceeding the 900-second candidate budget.
- A rerun under a 4-CPU/8-GiB limit hit the 900-second parser timeout. The 300-page budget is not met.
- Full-profile Docker build is still in the dependency synchronization layer. The Dockerfile and metadata/base layers are cached, while the active locked `uv sync` downloads large CUDA/Torch and OCR wheels. The current buildkit cache reports 1.098 GB, and the cache mount for the dependency layer remains mutable/in progress. No full-profile image has completed yet.
- Helm v3.17.3 is available and checksum-verified. `helm lint helm/auto-ontology` with the local-parsing enabled values and non-secret dummy admin values passes with only the chart icon recommendation. `helm template` with `backend.documents.localParsing.enabled=true` and the isolated model claim renders 15 resources. The output contains the expected extractor, OCR mode, model manifest, page limit, parse timeout, conversion timeout, and concurrency environment settings. No Kubernetes cluster deployment was attempted.
- OCR coverage remains conservative for ambiguous foreground graphics. It can reject pages where text overlaps graphic regions, which is an intentional fail-closed risk requiring review against more samples.

## Latest verification pass

- Actual upload retest authenticated against the isolated local UI/API, then received 202 for all 11 generated synthetic inputs. Uploaded documents were queued and parsing began, but semantic processing stalled on local inference timeouts. The Chat harness exited without a terminal result event. After retrying with current credentials, the same timeout behavior was observed.
- A direct Ollama chat call with `think:false` completed in 0.55 seconds and returned valid JSON. The running application adapter's request path does not send this Ollama-specific flag and timed out during QuestionIntentModel and TermExtraction calls. This is the concrete external/local model compatibility blocker. No answer or citation assertion is claimed.
- The recovery probe passed after it reached an actual child-process exit immediately after vector commit. Reconciliation removed the orphan and resumed the same document to ready with one chunk and one matching vector. The unrelated document snapshot hash was unchanged. Injected vector cleanup failure stopped work and marked the target failed.
- Latest isolated full regression used the locked environment, removed inherited model/manifest variables and pointed DB tests at the dedicated PostgreSQL server. After applying the checked-in migrations, it reported 2,601 passed and 149 skipped. The earlier four failures and ten errors were traced to wrong/unmigrated database targeting, two missing SPDX headers, and a vision endpoint test that inherited the machine default-model triplet. The source/test assumptions were fixed in follow-up commits. A prior unisolated run also showed a PostgreSQL create-database privilege issue.
- Full-profile Docker build is still downloading large locked dependencies including Torch/CUDA and OCR wheels, with no completed image result observed. The later buildkit cache inspection reports 1.098 GB total in this daemon, with the active dependency cache mount mutable. Helm v3.17.3 was fetched and checksum-verified, and the lint/template recheck below passed. Compose expansion passed against `.env.defa41` and confirms both database migrations and clients target the isolated database.
- 300-page remeasurement with the locked local OCR manifest completed in 612.3 seconds overall. Parser reported 488.8 seconds parse time and peak RSS 5,819,416 KiB. The earlier unconstrained pass took 993.2 seconds overall (parser 809.5 seconds, 3.68 GiB peak); a constrained pass without the manifest failed at parser startup. The latest complete measurement is within the 900-second candidate budget, but resource-limited headroom remains untested.


## Model adapter compatibility retest

- Retested through the application's actual `get_llm_client` / `get_non_reasoning_llm_client` builders and `safe_invoke_with_structured_output`, using local Ollama triplets for both reasoning and non-reasoning roles. The test inputs were a representative question-intent classification and a short retention-policy term extraction.
- `TermExtraction` using `defa33-qwen3:8b-ctx16k` passed structured validation in 64.15 seconds. `QuestionIntentModel` using the configured reasoning model `qwen3.5:latest` returned `None` after 66.47 seconds with the non-reasoning model triplet configured, so it did not produce the required schema. A second probe with reasoning model `qwen3.5:latest` reached the adapter's 60-second HTTP read timeout and completed after 180.22 seconds.
- Direct Ollama `/api/chat` calls with `think:false` remain fast and return structured JSON (0.55 seconds for the schema probe and 6.87 seconds for a representative response), but that provider-specific option is not passed by the current application LangChain adapter. Current local reasoning/non-reasoning triplets therefore do not establish a compatible complete path.
- Required external support: provide an approved reasoning endpoint/model that returns `QuestionIntentModel` through the current application adapter within the configured timeout, the current non-reasoning model already passes the `TermExtraction` schema probe. Alternatively, approve and implement adapter support for Ollama `think:false`, then rerun both model probes. Until then, uploads remain accepted with HTTP 202 but do not reach a proven `ready` terminal state, and no answer/source/conversation replay evidence is claimed.
- The 120-second harness bound is exceeded because a request reaches the underlying 60-second HTTP read timeout and retries/fallback can continue. Evidence for current probes is in the private run workspace and is not part of the commit.

## Deployment recheck

- Helm v3.17.3 passed chart lint and rendered 15 resources with local parsing enabled, the isolated model claim, and local dummy required admin values. The rendered backend has the expected document parsing environment settings. No chart installation was attempted.
- Full-profile Docker build was stopped after 12 minutes without new dependency-layer output. Cached layers cover the base image, package installation, metadata, and vendor copy. The full extra still needs multi-gigabyte Torch/CUDA and OCR downloads. The builder reports 1.098 GB total cache in this environment, with the current dependency cache mount mutable; no completed image tag has been verified. The observed bottleneck is stalled large-wheel dependency download with no measurable cache growth or completion, so this environment did not establish full-profile image buildability.
