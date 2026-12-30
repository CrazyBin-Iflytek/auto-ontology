<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 implementation evidence

Implementation follows SDD v0.3 at `14f8a14a` and the approved opt-in Ollama `think:false` addendum v0.6 at `b60a2e14` (PASS in comment `01a2bbb7-0a78-7d94-bc8a-e6e3af0a1bc6`). The spelling correction to `post_process_cells` is included. The default provider path remains unchanged. This record uses local dependency mode. Full-profile image construction is deferred by creator decision.

## Black-box environment repair · 2026-12-29

Scene E follows the environment-only FAIL in comment `01a2c0dd-e13f-750e-892d-9cc10321386e`. Product code and all five cached E7 images are unchanged from the reviewed `7e4c651d` inputs. The independent black-box worktree now has minimal local configuration links to the restricted synthetic test files. No main `.env` or entire `.multica` tree was copied, and no credentials were printed or attached.

The E7 runner now uses action-specific help parsing. Its isolated CLI regression first reproduced `inspect --help` failing without configuration, then both help paths passed. A live `inspect` also reproduced a conflict with the persistent owner's historical-job locks. Inspection now performs only the five identity checks, while `exercise` retains its existing lifetime locks. Live inspection passed with the owner running. The combined command `uv run --offline --frozen python -m pytest dev_tools/defa41/tests dev_tools/tests/test_licensing.py unstructured_ao/tests/test_extract_prompt.py -q` passed 24 tests. Ruff check, format check and diff checks passed. No expensive acceptance suite, model download, image build or remote inference was repeated.

A user-level systemd service, `defa41-e7-blackbox.service`, now owns the foreground wrapper independently of this development run. See the E7 README for launch, access, private log and stop commands. Login-page HTTP 200, anonymous document HTTP 401, authenticated login HTTP 200 and document-read HTTP 200 were verified. A new synthetic scan, `blackbox-handoff-scan.pdf`, moved through processing and extracting to ready in 46.676 seconds. Runtime attestation rechecked the image IDs, source hashes, five service roles, mounts, 17 model files, local Ollama and rejected external test address. This smoke check establishes the runnable environment and does not claim black-box upload, answer or provenance acceptance.

A SIGINT stop test ended the three application containers while preserving PostgreSQL and the volumes, then the service was recreated and HTTP/login rechecked. The first stop left ingestion with Docker exit 137 after its stop grace expired. No model request was in flight and no new incomplete document remained from the smoke test. The attestation also emitted a LibreOffice dconf cache-permission warning, while parsing, import and version checks succeeded. Both observations are retained as environment limitations. The service is healthy at handoff, with user linger enabled. It is a transient unit and does not guarantee automatic recovery after a host reboot. Historical jobs remain protected until its wrapper exits.

The independent worktree also passed the combined 24-test command, credential-free help and live five-client inspection. Helm v3.17.3 lint/template passed with 15 resources there. The first local Helm symlink referenced itself and failed with ELOOP. Repointing it to the existing business-directory binary resolved that setup mistake, without downloading any tool. The sanitized handoff receipt is `evidence/blackbox-handoff-20261229.json`. The current run queried the complete Semantica catalog, which returned six entries and no applicable DEFA-41 ontology. Previously recorded incorrect refusal provenance, filename-intent retry and in-flight estimation limitations remain. Remote hosted layout/vision and full-profile clean build/release remain deferred and unverified. Independent black-box verification is still required.

## E7 under approved v0.9 · 2026-12-29

The scoped local checks are complete for functional review. See [reproduction](e7/README.md) and [results](evidence/e7-local-20261229.json). The sections below this update are historical. The runtime was packaged from 30f8831e. Only documentation and receipts changed from 834d06e1 through that revision. The new harness and evidence leave product inputs unchanged. E1–E6 and the v0.8 quality record at 9c1d0a2a still apply, including the 877.363 second first-pass ready result for the fixed 300-page sample. The earlier full regression was not rerun for this tooling update.

### E7-A

Five API and two UI uploads progressed through processing and extracting to ready in 45.987–57.612 seconds without retries. Terms, chunks and attributes were present and vector IDs matched with multiplicity one. Thirty API Chat sessions across ten cases passed on fresh documents with three independent repetitions each. Terminal SSE, conversation readback, SQL and browser refresh agreed on the answer and single source. Scan PDF returned COPPER-829 and 83 months on page 1. Genuine binary DOC and native DOCX preserved separate table and heading identities for 29 and 47 months with no fabricated pages. Text PDF returned 37 days and USD 19 on page 2. CONTINUATION-003 returned 47 months with page 2 and pages [2, 3]. A separate browser submission and a seeded old-format replay passed. The missing lunar-probe fact elicited a refusal while the relevance model incorrectly selected the warranty table. This risk and the previous filename intent schema retries remain open.

Local Ollama 0.40.21 handled nine adapter probes with one attempt each. Recorded request/total seconds were 30/65 for intent, 45/95 for terms and 75/115 for attributes. The two serial windows contained 173 and 18 completed Chat and embedding requests, all HTTP 200. Reconstructed peak was one in each window. Journal precision and unfinished calls limit this estimate. The application process semaphore does not enforce machine-wide concurrency.

### E7-B and recovery notes

All five clients reached the existing isolated cluster on the project network. Only loopback port 55441 published PostgreSQL. Each migration ran eight times over two smoke attempts and two exercises, once directly and once via Compose per attempt. All sixteen before/after identity and row-count comparisons matched. Alembic used public revision a9d3e7c51f20. Prisma used frontend with no schema difference. Analytics had user_id and 107 initial rows, increasing to 137 after the main Chat series. Thirty historical jobs were protected. Both volumes and PostgreSQL were retained. Application services were stopped.

Anonymous reads returned 401. An authenticated synthetic account with null role returned 403 after session identity verification. Viewer reads returned 200 and upload, retry and delete returned 403 without changing the protected document, file or vectors. Admin invalid-file controls returned 202, failed as expected on both attempts and were deleted with 200. Helm v3.17.3 lint and template succeeded with 15 resources, regular migration Jobs and schema waits. No cluster installation.

The initial smoke failed backend health. The next reached healthy but a curl option was unsupported (exit 2). The final exercises used the application drivers and both exited zero. A permissions query was corrected to join attributes via terms. Relative screenshot output initially missed the intended directory. Rechecking the stored sessions with absolute paths produced the review images without repeating inference. Ready screenshots were cropped to the two synthetic rows. Image helpers match the delivered guard bytewise and the identity checker by Python syntax tree. The frontend wrapper records the offline build steps and was not independently rebuilt after wrapping.

### E7-C and scope

The isolated lightweight environment excluded Docling, RapidOCR, Torch and ONNX Runtime. Hosted imports passed and five suites passed 84 tests with controlled responses in a network namespace. Remote layout and vision remain P1 deferred and unverified. Future validation requires authorized page-elements and vision endpoints, models and protected configuration. Recheck real scans and image fixtures with remote receipts, answer, source and refreshed UI. Clean full-profile build and release verification remain deferred. The Semantica catalog had six entries with no applicable E7 definition.

## Scope and status (historical)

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

## 2026-12-29 local dependency mode

Scope follows creator comment `01a2bf50-1002-7f0b-8859-16369fcd4059` on DEFA-41, v0.3 and v0.6. Starting revision `ac0baf88`. Changes in `3879ee9f` restrict the shorter prompts to Ollama, preserve legacy prompts, fail on missing/blank local intent or term, and restore optional sources in the browser replay mapper. Revision `0675ca1a` keeps every input block in a long extraction window and asks for one representative supporting label per concept. Both keep the original Pydantic schemas, provider, 120 s request timeout and maximum three attempts. The v0.7 proposal is separate. No new models, Docker downloads or builds. Helm/chart and parser inputs are unchanged.

### Reproduction

The following commands use existing local installations and isolated test data. Verify the dedicated cluster on 55441, migrated database and model manifest before starting. Do not overlap the probe, uploads or questions. The live scripts exercise the real application and create new documents or conversations. Keep earlier output and use a fresh result directory for another run.

```bash
uv run --offline --frozen python -m dev_tools.defa41.live_probe
uv run --offline --frozen python dev_tools/defa41/run_local.py bash -c 'cd frontend && NEXT_TELEMETRY_DISABLED=1 pnpm exec next build'
systemd-run --user --scope --quiet -p MemoryMax=8G -p CPUQuota=400% env DEFA41_ISOLATE_BACKLOG=1 uv run --offline --frozen python dev_tools/defa41/serve.py
# After readiness, from a second shell in the same checkout
uv run --offline --frozen python -m dev_tools.defa41.serial_upload --output .multica/recheck
uv run --offline --frozen python -m dev_tools.defa41.verify_chat .multica/recheck/states.jsonl .multica/recheck-qa
uv run --offline --frozen python -m dev_tools.defa41.serial_upload --long --output .multica/recheck-long
touch .defa41/services.stop
```

The complete verify_chat command above is a reproduction recipe. This run combined the existing acceptance.py harness with additional verify_chat cases below. A separate test-only observer timed actual adapter calls and revalidated returned JSON using the same schema without storing payloads. Its first browser attempt failed before inference because Python spawn executed the observer's server entry point twice. The parent was stopped, the entry point guarded, and a fresh authenticated browser run used. This failed harness attempt is excluded from successful counts.

### Concurrency and measurements

Before startup, 20 processing and 10 extracting historical jobs had no active ingest leases. The harness acquired all 30 session advisory locks and released them on shutdown. No historical document was deleted. One local model, Ollama 0.40.21, defa33-qwen3:8b-ctx16k, think=false, LLM_MAX_INFLIGHT=1. Local embedding uses the existing bge-m3. The limit is per process. To verify actual overlap, reconstruct each local Ollama GIN POST interval from journal end time minus reported duration, then sweep chat and embeddings together. Times are approximate because of server rounding. The historical host window (Dec 28 18:15–18:31 host local time) reached three concurrent requests, two chat, with seven chat HTTP 500 responses at 120 s. It cannot identify the originating job of every request. The initial Dec 29 batch reached two total, one chat. The second batch issued one upload at a time and waited for each terminal state. All 47 POSTs (18 chat, 29 embeddings) were HTTP 200 with peak one. No HTTP or document retries in that batch.

- See `evidence/live-ollama-20261229.json` for three one-attempt schema checks apiece for intent, term and attributes. The synthetic attribute has a supporting label. An empty optional quote is not a verified verbatim citation.
- See `evidence/local-tuning-20261229.json` for the same filename question under the old prompt (ValidationError after 3 attempts, 36.470 s) and scoped prompt (three first-attempt successes, 7.714–8.241 s), plus individual upload outcomes, parsing, RSS and model timings.
- Both nine-file batches reached ready. All nine serial documents had non-empty terms. The mixed marker fixture produced a valid empty attribute array. The English scan had one attribute. Each document's relational IDs matched its own non-null chunk and attribute vector IDs including multiplicity. The synthetic mixed document has exactly the four expected markers on pages 1/3/4 with no page 2 chunk.
- For 300 pages, the service group was limited to 4 CPUs and 8 GiB. Queue and conversion were each 0.000 s. Child parser 694.382 s, peak RSS 5,790,292 KiB, group peak 6,384,951,296 bytes. All 300 ordered pages and both lines per page matched after whitespace removal, one chunk and matching vector per page. Parent validation and storage are outside the child timer. Chunk embedding POST interval spanned about 7.13 s. Extracting first observed at 827.027 s, term 24.53 s, first attribute window timed out three times at 120 s. Terminal failed at 1,219.366 s. After the long-window change the same document ID recovered to ready in 35.210 s, term 6.699 s and two attribute windows 11.768/8.752 s. Chunk IDs, text and vector snapshot digest were unchanged, with one final attribute and one attribute vector. This proves recovery. A clean first-pass 300-page ready run under the proposed budgets remains outstanding.

### Regression

- RED included default-provider prompt drift, failed local intent falling through to calculation, a missing long-window grouping instruction and a replay mapper dropping pages/table/section/content type. The real browser displayed only page 2 before the fix.
- GREEN included 110 focused tests, then 3 extraction prompt tests after the long-window adjustment. `cd frontend && pnpm exec vitest run` passed 4 tests. Next production build passed. Ruff checks passed on changed Python files.
- Full suite on a separate database auto_ontology_defa41_regress_1229 on the verified test cluster. Use the same isolated environment with POSTGRES_DATABASE overridden to this database, clear inherited BASE_URL, MODEL_NAME, DEFAULT_MODELS_ENDPOINT, DEFAULT_MODELS_MODEL, DEFAULT_MODELS_API_KEY, UNSTRUCTURED_MODEL_MANIFEST and role provider selectors. Run `.venv/bin/alembic upgrade head` then `.venv/bin/python -m pytest -q`. First pass 2,652 passed and one licensing failure for five historical generated log files. Added the supported .license sidecars without changing original bytes. Retest 2,653 passed. After the extra long-window test the result was **2,654 passed, 152 skipped, 9 warnings in 176.62 s**.

### Chat, browser and remaining gates

See `evidence/local-acceptance-20261229.json` and the DEFA-41 issue evidence archive. It contains 45 synthetic SSE streams and 47 cropped browser reply images named by conversation ID, plus the document-list capture. The two browser-submitted chats were checked in live UI, via persisted messages and on reload. They have no separate raw SSE capture. All 47 sessions gave the expected facts and a single matching document/chunk, with browser load and refresh checks. Distinguish two cohorts:

1. Initial harness, 24 sessions (eight questions three times). API scan questions, English DOC, both Chinese DOC tables, Chinese DOCX, native PDF and third-page continuation. Answers and persisted metadata matched. Browser replays were checked after fixing the metadata mapper. This early cohort predates the final failure guard and per-attempt instrumentation, so it cannot establish per-call retry or fallback counts.
2. Instrumented cohort, 23 sessions. Browser-uploaded English and Chinese scans submitted via the browser, COPPER-829 and 83 months on page 1. The remaining 21 ran with verify_chat using `--samples warranty-zh.doc retention-mixed.pdf orion-warranty-handbook.docx` on serial uploads and `--samples warranty-zh.doc orion-warranty-handbook.doc` on the successful UI upload rows. Three independent conversations per case. The Chinese chapter-qualified questions returned 29/47 months with the expected unique section and table UUID and excluded the other duration. The mixed question returned SCAN-BODY-004 on original page 4. Each English Word format answered 29 months. Six first-attempt intent ValidationErrors on the English DOC and DOCX questions required a valid second attempt. All other calls succeeded on the first attempt. For these 23 sessions there were 29 intent requests (7.133–16.164 s), 23 question extraction (6.288–13.010 s), 23 relevance (3.900–13.593 s), and 23 answer requests (1.283–4.572 s). No calculation default, provider fallback, empty result or timed-out request was accepted.

The force-mode mixed upload used a test-only service override of UNSTRUCTURED_PDF_OCR_MODE and reached ready in 47.10 s. Both modes matched the four markers exactly. Four browser negatives correctly failed, including PDF_PAGE_LIMIT for 301 pages. Unmodified bad DOC/PDF failed again on the same IDs with unchanged original hashes and zero rows/vectors for chunks and attributes. This run did not demonstrate every E6 fault through the UI, an absence-of-answer question, or the complete E7 deployment matrix. During local tests the optional semantic compilation status endpoint on 33241 was unavailable. Historical functional tests and the earlier Helm evidence do not replace those missing checks. The 300-page retry passed but a new first-pass 300-page success and the v0.7 budget gate are still required. No functional or black-box handoff.

## 2026-12-29 v0.8 implementation in local dependency mode

The approved addendum is `11eb8984`, following review comment `01a2bfbf-e071-7650-9e49-2d279f0bf36e`. Product implementation commits are `c8044a6a`, `097ca825`, `60bb1423` and `977ad255`. Test-only fault and cancellation acceptance is in `dc02b27d`. The last commit formats five existing integration files with identical Python ASTs. Existing `AGENTS.md` edits and private task state were preserved. No model, image or dependency was downloaded. No full-profile build was started. The default provider remains unchanged.

### Implementation boundaries

- `auto_ontology/utils/llm_budget.py` owns the immutable six-purpose policy, monotonic deadline, cancellation signal and 300-second semantic ledger. Queue waits, source startup/reaping, correction, backoff and response validation consume the same deadline. The outer scope charges the semantic ledger once.
- `auto_ontology/utils/llm_source.py` contains the controlled default-source subprocess for tagged mixed-provider calls. JSON travels through anonymous pipes. The parent retains the deadline and fallback decision, confirms process-group exit and rejects late results. Unsupported custom bindings fail before network access.
- `llm_invoke.py` supplies one process-local capacity-one slot for every native Ollama request, including untagged calls. Tagged HTTP uses the installed httpx asynchronous client with a deadline around the complete request and response. The outer synchronous holder releases the slot after connection cleanup. There is no extra adapter retry loop.
- The Chat owner creates a process-shared Event and signals it before its existing termination path. The invocation owner carries that signal through a ContextVar. The synchronous transport polls it at most every 50 ms in its internal loop, cancels the HTTP task, awaits connection closure and then releases its slot. Worker termination allows 1.25 seconds for cooperative cleanup before escalation. These limits remain process-local. They do not provide a machine-wide lock.
- Term and attribute windows share one semantic ledger. Scoped question preprocessing retains eligibility from the original question. Missing local intent, term, question extraction or relevance output reaches the business failure branch. A valid empty attribute array remains valid.
- Test-only factory `dev_tools.defa41.fault_backend` is restricted to the guarded database on host port 55441. A local control file under `.defa41` selects faults for explicit synthetic filenames. Product app construction never imports this factory. The parser subprocess still uses the production audit hook and offline models.

### TDD and regression receipts

The red sequence covered schema correction exceeding two attempts, missing deadline enforcement, mixed-source fallback losing the budget, question preprocessing accepting fallback text and worker termination failing to signal its owner. The issue evidence archive retains the red and green logs.

```bash
uv run --offline --frozen pytest auto_ontology/utils/tests/test_llm_budget.py -q
uv run --offline --frozen pytest auto_ontology/utils/tests/test_llm_budget.py auto_ontology/server/chat/tests/test_worker.py auto_ontology/retrieval/text_to_sql/tests/test_prediction_override.py -q
uv run --offline --frozen pytest dev_tools/defa41/tests/test_fault_harness.py -q
uv run --offline --frozen ruff check auto_ontology
uv run --offline --frozen ruff format --check auto_ontology
```

- The budget matrix passed 28 cases in 54.58 seconds. It includes real local HTTP, active cancellation, queue expiry with zero HTTP, shared-slot peak one, a hung default source, daemon-spawn worker behavior, all fallback-bearing wrappers, correction limits and the original deadline across fallback.
- The final HEAD-focused command passed 44 cases in 64.67 seconds.
- The isolated full suite passed **2,682 tests, 152 skipped, 9 warnings in 197.65 seconds**. It used `auto_ontology_defa41_regress_1229` on the verified test cluster after migration. Inherited model/provider settings were cleared. The first run found three worker-test fixtures that bypassed construction and lacked the new cancellation Event. Their fixtures were corrected before this complete green run.
- The full suite precedes the final extra mixed correction test and test-harness additions. Those additions passed separately. Production changes after the full run are annotation/format changes, with semantic AST equivalence receipts. The full count is not presented as a fresh run of later added tests.
- Ruff passed for all backend files, with 441 files already formatted at the initial checkpoint. The final expanded check covers auto_ontology, unstructured_ao and dev_tools, with 523 files formatted. Four additional files received AST-equivalent formatting. Diff whitespace checks passed. The test-only harness has separate Ruff and pytest receipts.

### Actual model probes and serial acceptance

`evidence/live-ollama-v08-20261229.json` records three successful application-adapter probes each for QuestionIntentModel, TermExtraction and AttributeExtraction on Ollama 0.40.21, existing `defa33-qwen3:8b-ctx16k`, think=false. Every probe used one HTTP request and validated its Pydantic schema. Intent took 12.172, 4.337 and 4.243 seconds. Term took 2.692, 2.484 and 2.506 seconds. Attributes took 4.934, 4.659 and 4.588 seconds. The report records the actual frozen and effective bounds.

```bash
uv run --offline --frozen python -m dev_tools.defa41.live_probe --output .multica/recheck-probe.json
# Start the guarded host services with existing dependencies and a fresh log destination.
env DEFA41_ISOLATE_BACKLOG=1 systemd-run --user --scope -p MemoryMax=8G -p CPUQuota=400% uv run --offline --frozen python -m dev_tools.defa41.serve
# Run drivers serially from another shell and wait for each to finish.
uv run --offline --frozen python -m dev_tools.defa41.serial_upload --output .multica/recheck-nine
uv run --offline --frozen python -m dev_tools.defa41.verify_chat .multica/recheck-nine/states.jsonl .multica/recheck-answers --repeat 3
uv run --offline --frozen python -m dev_tools.defa41.serial_upload --long --output .multica/recheck-300
touch .defa41/services.stop
```

All nine sample files reached terminal ready on their first accepted upload, with no retry POSTs. Terms were non-empty. Chunk and attribute vector identities matched their corresponding relational identities with multiplicity one. The marker-only mixed sample had a valid empty attribute result. Both Chinese tables, their duplicate imports and DOCX counterparts retained independent identities.

There was one operator-induced interruption of the serial driver. A browser settings click disabled the feature and the next upload was refused with HTTP 409. The feature was restored and the resumable harness verified already-ready IDs before continuing. No failed ingestion was hidden or replaced. The archive preserves both driver logs.

The nine-file API cohort passed 33 independent conversations. Browser-uploaded DOCs passed another nine conversations, with three repetitions per table case. Two further conversations were submitted through the browser against browser-uploaded English and Chinese scans. All 44 returned expected facts and the single target document/chunk, page or table. All 44 passed browser load and refresh checks. Raw SSE and persisted replay receipts are retained for API-submitted conversations. Browser-submitted conversations have their live UI, stored messages and screenshots, without a separate raw SSE capture.

The cross-page question asks about CONTINUATION-003 on the third page. Its source consistently has `page=2` and `pages=[2,3]` in SSE, persistence and refreshed UI. Chinese dual-table questions returned 29 and 47 months from the uniquely named target file, chapter and table. The mixed question returned SCAN-BODY-004 on original page 4.

The normal-service telemetry contains 46 question paths, including two missing-answer probes. There were 61 intent requests, so 15 paths required a second schema attempt. All other purpose requests used one attempt. No timeout or empty result was accepted as success. A missing lunar-probe warranty question produced an explicit refusal and invented neither 29 nor 47 months. The relevance model nevertheless emitted a false-positive internal rationale and selected the table as a source. This is retained as a quality risk. The initial negative harness required an error SSE, exceeding the stated requirement to avoid invented facts, and its failed assertion is preserved.

### Fresh 300-page terminal result

The fresh document `c97c6cde-d5b7-43d2-9c37-65eec980a870` reached ready in **877.363 seconds**, with zero retry POSTs. The process group was limited to four CPUs and 8 GiB. Processing was first observed at 0.667 seconds and extracting at 827.323 seconds. Parser queue and conversion were each 0.000 seconds. Child parsing took **696.921 seconds**, with peak RSS 5,689,120 KiB. Group peak memory was 6,125,572,096 bytes. The first term and two attribute calls took 20.800, 17.869 and 6.008 seconds. The semantic ledger retained about 255.314 seconds.

Storage readback checked all 300 original page numbers and exact normalized two-line tokens, one block and one matching vector per page, plus one final attribute with one corresponding vector. This fixed clean sample meets the 900-second parsing budget. It does not predict arbitrary 300-page document latency. Ready latency includes validation, embedding and semantic work outside the child parse timer.

### Deployment and outstanding scope

The expanded Compose dependency graph was re-read without exporting secrets. Backend, ingestion service, both migration services and frontend all target the isolated database through the Compose postgres service. Host port is 55441. Docker, lockfile, chart and frontend inputs are unchanged from approved v0.8. The installed Helm remains v3.17.3. Existing successful lint/template evidence with 15 rendered resources is reused through this input comparison. No Kubernetes installation was attempted.

Full-profile build verification stays deferred by creator decision. Existing historical image and build receipts remain historical. They are not a current image build of these commits. Hosted-provider live deployment and the complete container E7 matrix have not been established in this local-only mode. No new external inference endpoint or download is authorized. These gaps must be accounted for before claiming the complete original deployment matrix.

The run's Semantica catalog returned all six registered entries and no applicable provider/budget ontology. The approved SDD and actual tests remain the specification and evidence for this change.

### Failure and recovery acceptance from the same local run

- Browser negatives covered bad DOC/PDF, all-blank PDF and 301 pages. Their terminal errors were LEGACY_DOC_INVALID, PARSER_PROCESS_FAILED, NO_EXTRACTABLE_CONTENT and PDF_PAGE_LIMIT. Unchanged bad originals failed again on the same IDs, retained their SHA-256 values and had zero chunks or vectors. Repaired DOC/PDF files were uploaded under new IDs and reached ready while the original failed rows and bytes remained unchanged.
- A server started with an actually missing model manifest kept both health endpoints at HTTP 200 and its document list available. API and browser uploads were refused with HTTP 503, with no document, chunk, attribute, vector or upload-directory increment. Restoring the existing manifest and submitting a new PDF reached ready with the UI showing Ready.
- Five actual offline OCR cases removed a retained cell or final output text in auto/force. All failed with OCR_FAILED, the expected original page and region, and zero persisted chunks, attributes or vectors. The force cases explicitly removed original page 1 native body and page 4 native title while other pages succeeded. Both normal auto and force uploads reached ready with the four expected tokens on original pages 1/3/4 and no page 2 chunk. UI badges retained the exact failure strings.
- A generated genuine CFB DOC round-tripped through installed LibreOffice with both DrawingML and its text token present. A test hook paused only after the real parser reached the drawing. The 45-second test timeout reaped that parser PID and removed its scratch directory. There was no soffice left during parsing. A concurrent healthy DOC completed. Removing the hook and retrying the same ID reached ready with one vector per chunk. Separate conversion testing used the real LibreOffice helper with a deliberately shortened 0.05-second timeout. DOC_CONVERSION_TIMEOUT appeared in API/UI, with zero blocks/vectors and no soffice, profile or scratch increment. The unchanged same-ID retry then reached ready.
- The vector probe again exited 77 after the vector store committed and before the relational chunk transaction committed. A fresh process recovered ready, removed the orphan, produced one vector for the final chunk and left an unrelated document snapshot unchanged. A cleanup failure stopped writes with VECTOR_CLEANUP_FAILED. This probe exercises the actual storage and fresh-process pipeline. The separate complete API-service restart and UI recovery sequence is recorded below.
- A semantic fault after the real attribute vector commit left one orphan attribute vector and no committed attributes. The API showed failed and the browser retained its error. Same-ID retry reached ready with exactly one attribute and matching vector. Chunk IDs, contents and full vector snapshots were unchanged, as was an unrelated document.
- The additional cancellation-chain test used a spawned daemon process, the actual Chat owner kill method, a shared Event and real HTTP. It observed the socket close, verified slot reuse and confirmed cooperative exit without forced termination. It passed separately in 4.99 seconds. Six fault-harness safety tests passed separately.

The normal browser driver, fault driver and model calls ran serially. During the DrawingML test only parser concurrency was temporarily two, with distinct task directories. Historical pending jobs remained protected by their advisory locks and were not deleted. Model concurrency is checked separately from parser concurrency using the complete local Ollama service window.

The archive also retains harness errors. A SQL check initially assumed a nonexistent attribute document_id column. A vector snapshot initially assumed the text column was named document. Both were corrected to the actual DAL/schema before passing checks. The first drawing monitor inspected `/tmp` while the runtime used its own TMPDIR, so it missed the marker. The corrected monitor used tempfile.gettempdir and observed the complete cleanup/retry sequence. None of these failed harness attempts is counted as a passing case.

### Remaining evidence boundaries

The full container and hosted-provider live E7 matrix remains unverified under the creator's local-only constraints. The raw OCR and controlled dependency-discovery cases were subsequently verified through API/UI as described below. Host packages were kept installed. The outstanding deployment matrix and relevance-model false positive are disclosed separately. No independent functional or black-box review was dispatched from this run.


The subsequent API restart case closes the hard-crash startup gap. HTTP accepted genuine DOC `a014c6d9-6a73-473e-b34c-f67e4a64e165`, then the test factory exited the API process with code 77 after two vectors committed and before any chunk committed. The supervised service reported the expected process exit and reaped its frontend. On an explicit fresh service start, the harness left this ID unlocked while retaining locks on all historical pending jobs. Production startup recovery automatically removed both orphan IDs and reached ready with two new chunk/vector identities. The browser showed the same document Ready and an unrelated full-vector snapshot remained unchanged. The receipt is `api-startup-recovery.json` in the archive. This is separate from, and supplements, the earlier fresh-process storage probe.

The startup cleanup-failure branch was then exercised through the API service as well. A new guarded synthetic TXT was crashed after a real vector commit, leaving one orphan and no committed chunk. On service restart the controlled cleanup failure produced VECTOR_CLEANUP_FAILED before parsing or embedding. API and UI showed failed. After clearing the storage fault, the same-ID API retry reached ready, removed the orphan and produced exactly one vector for its chunk. The unrelated snapshot stayed unchanged. `startup-cleanup.json` records this case. Test-harness follow-up commit `b5c0c96e` adds explicit UUID allowlisting of these new recovery IDs while preserving advisory locks on historical pending jobs.

Across the complete real-service acceptance window, the Ollama journal recorded **384 completed chat/embedding requests, all HTTP 200**, with conservative reconstructed peak concurrency one. GIN duration precision limits the overlap estimate, so the report includes the raw interval measurements and method. All controlled drivers finished before shutdown. Test services and browser were closed and their run-owned process groups reaped. The temporary browser authentication file was removed. The application cancellation regression uses a separate local synthetic HTTP server and is not included in the Ollama count.

The final test-only harness, licensing and extraction-prompt command passed 20 cases in 1.30 seconds. Final expanded Ruff check passed and format check reported 523 files formatted. The earlier expanded format check found four files requiring formatting. Their AST-equivalence receipt and the failed check are retained. The repository contains real local commits. No PR was opened while acceptance remains incomplete, and no functional-review mention was sent.


### Final raw OCR and dependency acceptance

Commit `834d06e1` adds only isolated test-harness fault paths and AST-equivalent formatting. Raw OCR faults ran the installed Docling/RapidOCR path against the real mixed PDF. Clearing original page 4 layout, returning an empty OCR-engine result, and shrinking recognized boxes below required coverage each produced OCR_FAILED on page 4 region 2. Measured coverage was respectively 0.0%, 0.0% and 36.8%. Other pages remained normal. Every case had zero chunks, attributes and vectors, and its exact API error appeared in the browser. Receipts are raw-faults.jsonl and raw-fault-ui.json.

The guarded test factory temporarily changes only dependency discovery during the real missing_dependency check. It does not uninstall or download packages. Controlled RapidOCR and soffice absence each kept both health endpoints at 200 and the document list available. API and browser uploads returned 503 with the correct dependency name and no document, chunk, attribute, vector or upload-directory increment. The original missing-manifest startup test remains a separate actual startup condition. After restoring dependency discovery, new scan PDF and genuine DOC uploads were verified to terminal ready, with matching chunk/vector identities and browser Ready badges. See dependency-faults.json and dependency-restored.json.

Reproduction uses the guarded factory selected by DEFA41_FAULT_FILE, the existing isolated database and local dependencies. The archive contains the exact raw_faults.py, raw_fault_ui.py, dependency_faults.py and dependency_restored.py drivers. Run each serially, collect its terminal result, then stop the supervised services. No new image or model download was started.

The original E7 container and lightweight hosted-provider live checks still require an approved deployment environment and compatible existing inference configuration. The current host-only evidence and Helm template receipts do not establish those deployment results. Full-image work remains deferred by creator decision. This run stops before functional review and black-box handoff.
