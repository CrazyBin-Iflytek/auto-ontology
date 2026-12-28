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
- Full-profile Docker build retry got through LibreOffice installation and entered large dependency downloads, but did not finish during this run. Image build status remains unconfirmed.
- Helm tooling is unavailable in this environment. Helm lint/template checks were not run.
- OCR coverage remains conservative for ambiguous foreground graphics. It can reject pages where text overlaps graphic regions, which is an intentional fail-closed risk requiring review against more samples.

## Latest verification pass

- Actual upload retest authenticated against the isolated local UI/API, then received 202 for all 11 generated synthetic inputs. Uploaded documents were queued and parsing began, but semantic processing stalled on local inference timeouts. The Chat harness exited without a terminal result event. After retrying with current credentials, the same timeout behavior was observed.
- A direct Ollama chat call with `think:false` completed in 0.55 seconds and returned valid JSON. The running application adapter's request path does not send this Ollama-specific flag and timed out during QuestionIntentModel and TermExtraction calls. This is the concrete external/local model compatibility blocker. No answer or citation assertion is claimed.
- The recovery probe passed after it reached an actual child-process exit immediately after vector commit. Reconciliation removed the orphan and resumed the same document to ready with one chunk and one matching vector. The unrelated document snapshot hash was unchanged. Injected vector cleanup failure stopped work and marked the target failed.
- Latest isolated full regression used the locked environment, removed inherited model/manifest variables and pointed DB tests at the dedicated PostgreSQL server. After applying the checked-in migrations, it reported 2,601 passed and 149 skipped. The earlier four failures and ten errors were traced to a mix of wrong/unmigrated database targeting, missing SPDX headers in two new files, and a vision endpoint test that inherited the machine default-model triplet. Those reproducible issues were fixed in the follow-up commit. A prior unisolated run also showed a PostgreSQL create-database privilege issue.
- Full-profile Docker build is still downloading large locked dependencies including Torch/CUDA and OCR wheels, with no completed image result observed. Previous and latest build attempts reuse the existing builder cache, currently about 4.49 GiB. Helm binary is absent. Compose expansion passed against `.env.defa41` and confirms both database migrations and clients target the isolated database.
- 300-page remeasurement with the locked local OCR manifest completed in 612.3 seconds overall. Parser reported 488.8 seconds parse time and peak RSS 5,819,416 KiB. The earlier unconstrained pass took 993.2 seconds overall (parser 809.5 seconds, 3.68 GiB peak); a constrained pass without the manifest failed at parser startup. The latest complete measurement is within the 900-second candidate budget, but resource-limited headroom remains untested.
