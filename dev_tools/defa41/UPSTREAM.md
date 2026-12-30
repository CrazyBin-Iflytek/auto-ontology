<!-- SPDX-License-Identifier: Apache-2.0 -->

# Maintaining the DEFA-41 integration

The annotated tag `defa41-v1.0.0` identifies the accepted document branch.
The local integration starts at NVIDIA commit `70e75e5b` and retains the
accepted branch as its second parent. The deployment tag identifies the
result after integration. Keep NVIDIA as `upstream` and the fork as `origin`.

## Rehearse each upstream update

Run from the main checkout. Pick an unused worktree and branch per attempt.

```sh
git fetch upstream main
git log --oneline main..upstream/main
git worktree add -b integration/nvidia-next ../ao-next main
cd ../ao-next
git -c rerere.enabled=true merge --no-ff --no-commit upstream/main
```

Review the result even when Git can reuse an earlier conflict resolution.
Keep both parents so the next merge can identify previously integrated
changes. Avoid rebasing published releases or resolving all files from one
side. Keep deployment secrets, model artifacts and overrides outside Git.

- Keep the upstream ReAct query pipeline. The document branch enters through
  `retrieval/text_to_sql/document_pipeline.py` under `auto_ontology/`.
  Exercise both the disabled path and fallback when evidence is insufficient.
  Check streaming, cancellation, database selection and saved sources together.
- Inspect `alembic heads`. If upstream and the fork advanced independently,
  review both sets of DDL, reconcile conflicts and create a merge revision
  for the two heads. Retain applied revision IDs. Check the Helm migration
  expectation and Prisma schema. Restore a recent backup to an isolated
  database before testing Alembic and Prisma migrations and row counts.
- Resolve dependencies in `pyproject.toml`, regenerate `uv.lock` with
  `uv lock` and verify `uv sync --locked --extra kumo --group document-tests`.
  Use the additional `unstructured` extra for offline OCR validation.
  Regenerate API artifacts with `python -m dev_tools.generate_backend_openapi`
  and `pnpm openapi` in the frontend directory for the second command.
- Run Python tests against the isolated instance, frontend Vitest, type
  checking and production build. Exercise a structured query, a scanned PDF
  and a binary DOC through the web API. Check source identity and replay.
  Record skipped external integrations separately.

## Promote and roll back

After review, stage resolved files and commit the merge with sign-off.
Fast-forward local main to that merge, check both parent histories with
`git merge-base --is-ancestor`, and tag the tested commit. Run services
from a detached worktree at that tag. Use a separate checkout for the
next merge. Back up the database and uploaded files before deployment.
If rollback is required, stop writers, preserve subsequent writes, verify
schema compatibility and switch to the previous deployment checkout. Restore
a matching backup into an isolated database first if migrations preclude
a code-only rollback. Recheck health, authentication and retrieval.
