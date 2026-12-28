<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 implementation evidence

Implementation follows SDD v0.3 at `14f8a14a` and the approved opt-in Ollama `think:false` addendum v0.6 at `b60a2e14` (PASS in comment `01a2bbb7-0a78-7d94-bc8a-e6e3af0a1bc6`). The spelling correction to `post_process_cells` is included. The default provider path remains unchanged. This record uses local dependency mode. Full-profile image construction is deferred by creator decision.

## Scope and status

Current validation uses **local dependency mode** with existing host dependencies, Docling/RapidOCR/LibreOffice installation, and local Ollama models. Full-profile image construction is deferred by creator decision. No image download or build was started in this run, no cache was deleted, and the process check found no active build child to terminate. The cache snapshot and prior failure reason are recorded in `evidence/build-deferred-20261228.json`. The earlier locally cached image remains historical evidence and does not mean a currently deliverable full-profile image build is complete.

S1–S4 changes are under implementation and validation. The evidence package is still incomplete and is not submitted for functional review. No black-box validation was started. The repository's pre-existing `AGENTS.md` change and private `.multica/` workspace data are preserved.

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
- Real Chat requests still do not produce a terminal result. The actual failure stage is `QuestionIntentModel` in the text-to-SQL graph, followed by `TermExtraction` during uploads. HTTP calls exceed the agent's 120-second bound and the ChatNVIDIA client's 60-second read timeout, causing fallback to the reasoning model. Direct Ollama requests using the API's `think:false` parameter returned structured JSON in 0.55 seconds and a representative answer in 6.87 seconds. The installed LangChain adapter does not pass this Ollama-specific parameter. Required support is a compatible local model adapter or a responsive approved inference endpoint. The acceptance harness reports the missing terminal SSE event explicitly. No answer/source or conversation replay assertion is claimed.

## Performance and deployment gaps

- The earlier 300-page measurement reported 809.5 seconds parsing and 993.2 seconds overall. The later 612.3-second remeasurement below supersedes that performance result. Neither measurement establishes end-to-end ready.
- An earlier constrained attempt hit the 900-second parser timeout. The later complete measurement meets the candidate parsing budget, while constrained headroom and end-to-end ready remain unproven.
- The default full-profile build using the repository Dockerfile and locked uv 0.11.29 failed during dependency sync after 3,473 seconds when download/extraction of `nvidia-nccl-cu13==2.30.7` timed out. A local-cache fallback build later completed using host uv 0.8.3, Python 3.12.11, locally cached wheels and temporary files under private `.multica/`. The lockfile was unchanged. This fallback result depends on those machine-local inputs and is not a clean-environment reproduction of the default build.
- Helm v3.17.3 is available and checksum-verified. `helm lint helm/auto-ontology` with the local-parsing enabled values and non-secret dummy admin values passes with only the chart icon recommendation. `helm template` with `backend.documents.localParsing.enabled=true` and the isolated model claim renders 15 resources. The output contains the expected extractor, OCR mode, model manifest, page limit, parse timeout, conversion timeout, and concurrency environment settings. No Kubernetes cluster deployment was attempted.
- OCR coverage remains conservative for ambiguous foreground graphics. It can reject pages where text overlaps graphic regions, which is an intentional fail-closed risk requiring review against more samples.

## Latest verification pass

- Actual upload retest authenticated against the isolated local UI/API, then received 202 for all 11 generated synthetic inputs. Uploaded documents were queued and parsing began, but semantic processing stalled on local inference timeouts. The Chat harness exited without a terminal result event. After retrying with current credentials, the same timeout behavior was observed.
- A direct Ollama chat call with `think:false` completed in 0.55 seconds and returned valid JSON. The running application adapter's request path does not send this Ollama-specific flag and timed out during QuestionIntentModel and TermExtraction calls. This is the concrete external/local model compatibility blocker. No answer or citation assertion is claimed.
- The recovery probe passed after it reached an actual child-process exit immediately after vector commit. Reconciliation removed the orphan and resumed the same document to ready with one chunk and one matching vector. The unrelated document snapshot hash was unchanged. Injected vector cleanup failure stopped work and marked the target failed.
- Latest isolated full regression used the locked environment, removed inherited model/manifest variables and pointed DB tests at the dedicated PostgreSQL server. After applying the checked-in migrations, it reported 2,601 passed and 149 skipped. The earlier four failures and ten errors were traced to wrong/unmigrated database targeting, two missing SPDX headers, and a vision endpoint test that inherited the machine default-model triplet. The source/test assumptions were fixed in follow-up commits. A prior unisolated run also showed a PostgreSQL create-database privilege issue.
- At this point in the previous run, the full-profile build was still downloading large locked dependencies. The later terminal results are recorded below. Helm v3.17.3 was fetched and checksum-verified, and lint/template passed. Compose expansion passed against `.env.defa41` and confirms both database migrations and clients target the isolated database.
- 300-page remeasurement with the locked local OCR manifest completed in 612.3 seconds overall. Parser reported 488.8 seconds parse time and peak RSS 5,819,416 KiB. The earlier unconstrained pass took 993.2 seconds overall (parser 809.5 seconds, 3.68 GiB peak); a constrained pass without the manifest failed at parser startup. The latest complete measurement is within the 900-second candidate budget, but resource-limited headroom remains untested.


## Model adapter compatibility retest

- Retested through the application's actual `get_llm_client` / `get_non_reasoning_llm_client` builders and `safe_invoke_with_structured_output`, using local Ollama triplets for both reasoning and non-reasoning roles. The test inputs were a representative question-intent classification and a short retention-policy term extraction.
- `TermExtraction` using `defa33-qwen3:8b-ctx16k` passed structured validation in 64.15 seconds. `QuestionIntentModel` using `defa33-qwen3:8b-ctx16k` returned `None` after 66.47 seconds (the saved adapter warning identifies that model), so it did not produce the required schema. A second probe with reasoning model `qwen3.5:latest` reached the adapter's 60-second HTTP read timeout and completed after 180.22 seconds.
- Direct Ollama `/api/chat` calls with `think:false` remain fast and return structured JSON (0.55 seconds for the schema probe and 6.87 seconds for a representative response), but that provider-specific option is not passed by the current application LangChain adapter. Current local reasoning/non-reasoning triplets therefore do not establish a compatible complete path.
- Required external support: provide an approved reasoning endpoint/model that returns `QuestionIntentModel` through the current application adapter within the configured timeout, the current non-reasoning model already passes the `TermExtraction` schema probe. Alternatively, approve and implement adapter support for Ollama `think:false`, then rerun both model probes. Until then, uploads remain accepted with HTTP 202 but do not reach a proven `ready` terminal state, and no answer/source/conversation replay evidence is claimed.
- The 120-second harness bound is exceeded because a request reaches the underlying 60-second HTTP read timeout and retries/fallback can continue. Evidence for current probes is in the private run workspace and is not part of the commit.

## Deployment recheck

- Helm v3.17.3 passed chart lint and rendered 15 resources with local parsing enabled, the isolated model claim, and local dummy required admin values. The rendered backend has the expected document parsing environment settings. No chart installation was attempted.
- The earlier 12-minute stop was based on incomplete observation. The subsequent complete default build ran for about 3,473 seconds and failed at the NCCL wheel download, while the separately cached fallback build succeeded. During the default build, network receive and mutable cache grew even when logs were quiet, so a quiet log interval alone was not treated as proof of a stall.

## Build terminal evidence (2026-12-28)

- Default command: `docker build --progress=plain --build-arg DOCUMENT_PROFILE=full -t auto-ontology:defa41-full .`. Docker reused cached base, package, metadata and vendor layers. Dependency synchronization downloaded several large wheels and ran for about 3,473 seconds, then failed because `nvidia-nccl-cu13==2.30.7` download/extraction timed out. Terminal log is `evidence/build-default-20261228.log`.
- Fallback command used private `.multica/defa41-uv-seed`, `.multica/defa41-uv-tool`, and generated `.multica/defa41-local-tool.Dockerfile` build inputs with host uv 0.8.3 and Python 3.12.11. It completed as image `sha256:28475a10d7b41bb4053aa9412113f34b1a8ef9ddd1874e41633c30465c396b86`, 7,931,578,301 bytes. `evidence/image-20261228.json` records the exact command and image metadata. This demonstrates a successful full-profile image under the present local cache/tool setup, while the default route remains blocked by the specific large-wheel network timeout.
- Offline image smoke succeeded and reported LibreOffice 7.3.7.2. Parser smoke extracted `COPPER-829`, 83 months, and original page 1 from a scanned PDF, and the genuine binary DOC smoke extracted the industrial scanner 29-month table at table index 1. These are parser/image checks only, not upload-to-ready or answer/source acceptance.


## Current HEAD audit and adapter evidence (2026-12-28)

- Starting HEAD is `44c8a176d35c217e604ea0159cbbb89c16e92067`. Only the existing `AGENTS.md` modification and private `.multica/` directory were present. No credentials were read for this verification. The visible saved public settings still select the local Ollama `/v1` endpoint and `defa33-qwen3:8b-ctx16k`, with no explicit reasoning/non-reasoning model overrides. Ollama reports version 0.40.21. The isolated PostgreSQL service is healthy on host port 55441. Test backend/frontend services are currently stopped.
- The reproducible local probe is `PYTHONPATH=. uv run --frozen python dev_tools/defa41/evidence/adapter-probe-20261228.py`. It uses the actual application client constructors and `safe_invoke_with_structured_output`, one application-wrapper attempt, the saved public model name for both roles, a synthetic prompt and an explicit local placeholder key. It does not load credential files or modify external model/service configuration. It writes results under `.multica/`; exit 1 denotes any schema probe failure.
- The equivalent probe executed in this run returned `None` for `QuestionIntentModel` in **94.699 seconds**. `TermExtraction` passed in **136.025 seconds**, returning `{"name":"COPPER-829 Retention Policy","description":"A policy specifying the retention period of 83 months for the industrial scanner code COPPER-829."}`. Structured output and timings are retained in `evidence/adapter-20261228.json`. Running the checked-in reproduction script again confirmed the same outcome with exit 1, with intent returning `None` in 87.938 seconds and term extraction passing in 103.704 seconds (`evidence/adapter-reproduction-20261228.json`). Both schemas must pass before end-to-end retry. No new uploads or answers are claimed. The term probe also exceeds the earlier 120-second harness wait.
- The installed ChatNVIDIA adapter (1.4.3) tries direct guided JSON, NVIDIA `nvext`, then OpenAI `response_format` for a local endpoint. That is up to three HTTP calls inside a single wrapper attempt. Its internal client defaults to 60 seconds and passes an explicit transport timeout, overriding the application's session default. This explains why a wrapper configured for 120 seconds can return later. It does not prove that timeout adjustment alone resolves empty intent output.
- No in-scope, already-configured option was found that passes the missing intent schema. The approved SDD covers the document parser, storage/recovery and provenance changes and does not define a new Ollama provider path. No `think:false` support, model alias/template change, dependency change or endpoint/model reconfiguration was implemented. Minimal additional authorization would cover an **opt-in Ollama compatibility path** in `auto_ontology/utils/llm_invoke.py` (and provider-specific tests), forwarding an explicitly configured thinking-disabled option with structured schemas to the supported local API. Current default providers and behavior would remain unchanged. The authorized API/parameter mapping must be validated through both actual schema probes before any upload/answer evidence. A separate compatible endpoint/model supplied through existing protected configuration would avoid that source change.

The creator authorized the opt-in compatibility path in comment `01a2bb69-fa1a-7402-a0ff-9828877364cc`, with an explicit SDD-before-code gate. `sdd/DEFA-41-v0.4-addendum.md` captures configuration, request mapping, failure semantics and validation matrix for SDD review. No product source was changed in response to this authorization.

### Reuse of existing expensive verification

`git diff --quiet 1968fe75 HEAD -- auto_ontology unstructured_ao frontend dev_tools/defa41/acceptance.py dev_tools/defa41/recovery_probe.py Dockerfile pyproject.toml uv.lock helm` exits 0. Changes after that baseline are evidence documentation. `evidence/head-audit-20261228.json` records relevant input hashes and original log hashes.

| Evidence | Existing actual result | Applicability to starting HEAD |
| --- | --- | --- |
| Isolated full regression | 2,601 passed, 149 skipped, 9 warnings in 132.32 seconds | Product, test, lock and build inputs unchanged. Not rerun. |
| Fixed 300-page local OCR sample | 300 blocks, 612.312 seconds total, 488.794 seconds parse, zero logged queue/conversion time, peak RSS 5,819,416 KiB | Parser, locked dependencies and sample generator unchanged. Not rerun. Ready/semantic latency is still unproven. |
| Helm v3.17.3 | Lint passed, 15 resources rendered with local parsing enabled and isolated model claim | Chart and values unchanged. Existing rendered environment settings and model volume were inspected. No cluster installation. |

Semantica catalog read at 2026-12-28 06:33 UTC returned all six entries without a task-applicable document-ingestion ontology. Current approved SDD and actual source/test evidence remain authoritative.

## Post-v0.6 implementation retest (2026-12-28)

The paragraphs above describing the adapter as unimplemented and claiming no answer/source evidence are historical checkpoints. The v0.6 design is now implemented in the working changes. `evidence/live-ollama-20261228.json` records both current application-adapter structured probes passing on Ollama 0.40.21 and model `defa33-qwen3:8b-ctx16k`: QuestionIntentModel in 8.171 seconds and TermExtraction in 4.655 seconds. Requests use native `/api/chat`, `think:false`, and structured schema validation.

`uv run --frozen python dev_tools/defa41/run_local_e2e.py` uploaded nine synthetic files against the isolated database. One reached `ready`, two reached `failed` after repeated 120-second semantic attribute-extraction timeouts, and six were still processing/extracting when that batch was stopped to run a targeted answer check. The remaining statuses are not acceptance passes. A targeted real Chat request answered the ready image-only PDF question with COPPER-829 and 83 months, returned exactly one source for its document ID, chunk ID, and original page 1, and passed persisted conversation replay equality. The raw answer and source metadata are saved in `evidence/live-e2e-20261228.json`. During this concurrent batch, QuestionIntentModel itself exhausted structured retries and used the existing calculation default. This is a remaining reliability risk despite the clean standalone schema probe passing.

The adapter, chat-worker, document-answer, parser, OCR-coverage, and recovery focused suites were rerun after the implementation changes. The isolated full regression result of 2,601 passed/149 skipped predates this code delta and is not represented as a run against the current worktree. The 300-page parsing measurement and Helm v3.17.3 lint/template evidence remain applicable because the parser performance path and Helm chart/values were not changed in this delta. Full-profile image construction remains deferred by creator decision and was not started.
