<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# Deploying Auto-Ontology on Kubernetes

## Released artifacts

Releases are published to the public NGC Catalog under the `nvidia` org:

| Artifact | Location |
|---|---|
| Backend + ingestion image | `nvcr.io/nvidia/auto-ontology` |
| Frontend (Next.js) image | `nvcr.io/nvidia/auto-ontology-frontend` |
| MCP server image | `nvcr.io/nvidia/auto-ontology-mcp` |
| Helm chart | `auto-ontology` in the `https://helm.ngc.nvidia.com/nvidia` Helm repo (also listed in the NGC Catalog) |

Each release tags its images with the chart version, and the chart pins its
own images to that tag.

## Deploying a Release

To install the latest published release:

1. Add the NGC Helm repo:

   ```bash
   helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
   helm repo update
   ```

   `helm search repo nvidia/auto-ontology --versions` lists the available
   releases.

2. Put the secrets in a values file. Create it in an editor rather than on
   the command line, so they stay out of shell history and process arguments,
   restrict it with `chmod 600`, and keep it out of git:

   ```yaml
   # auto-ontology-secrets.yaml
   defaultModelsApiKey: <API-KEY>
   postgresPassword: <POSTGRES-PASSWORD>
   adminEmail: <ADMIN-EMAIL>
   adminPassword: <ADMIN-PASSWORD>
   connectionStrings: <CONNECTION-STRINGS>   # optional; or add connections in the UI
   ```

3. Install the chart:

   ```bash
   helm install auto-ontology nvidia/auto-ontology -f auto-ontology-secrets.yaml
   ```

   This installs the latest release; add `--version <version>` to pin one.
   `helm list` shows which chart version was installed.

   `adminEmail` and `adminPassword` are required: self-service sign-up is
   disabled, so they create the first admin, and the install fails without
   them. If users will reach the app somewhere other than
   `http://localhost:3000` (the port-forward below), also set `appUrl` to that
   exact origin.

4. Expose the UI:

   ```bash
   kubectl port-forward svc/frontend 3000:3000
   ```

   The frontend (and pgAdmin) Services are `ClusterIP` by default. To expose
   the frontend on a node port instead, install with
   `--set frontend.service.type=NodePort` (port `frontend.service.nodePort`,
   default 30000) and set `appUrl` to that origin. Upgrading from a chart
   version that defaulted to NodePort? Set `frontend.service.type=NodePort`
   (and `pgadmin.service.type=NodePort`) to keep your existing access.

## Offline OCR and legacy Word documents

The default backend image uses hosted PDF parsing and leaves OCR disabled.
For Chinese/English scans and genuine Word 97–2003 `.doc` files, build the
optional full profile and prepare its offline model directory beforehand.

```bash
uv sync --frozen --extra unstructured
uv run --no-sync python -m dev_tools.defa41.prefetch_models --output ./document-models
export DOCUMENT_MODELS_DIR="$PWD/document-models"
docker compose -f docker-compose.yml -f docker-compose.documents-full.yml build
```

Review `document-models/manifest.json` before deployment. It lists model source,
revision, license and SHA-256, including layout, TableFormer and RapidOCR ONNX
files. Mount this directory read-only at `/opt/document-models`. Production
startup performs a nonfatal capability check. Missing artifacts keep health and
list APIs available, while affected uploads receive 503 before a document or
upload directory is created. After repair, upload the file again.

The full Compose override sets OCR `auto`, language `ch` (simplified Chinese and
English), one local parser, a candidate 300-page limit, 900-second parse deadline
and 120-second DOC conversion deadline. `force` replaces native PDF text with
OCR output. `off` preserves the existing PDF route. Combining hosted-only
parsing with enabled OCR is a capability error. Parsing never silently falls
back after OCR failure. The UI document-answer setting must also be enabled by
an administrator. Chat retains its existing compiled-semantic-layer prerequisite.

Failed originals retain their bytes. An unchanged corrupt file will fail again
on retry. A repaired file is a new upload. After a temporary timeout is resolved,
the same document can be retried. Original PDF pages and optional table/section
identity are retained in Sources and conversation history. Ambiguous picture
regions without independent evidence remain subject to the coverage gate and
can be rejected. Handwriting and severely degraded scans have no accuracy
commitment.

### Isolated DEFA-41 acceptance database

Acceptance uses Compose project `defa41-documents`, its own named volumes,
database `auto_ontology_defa41_test` and loopback port 55441. Generate independent
credentials in a private `.env.defa41`. Never point acceptance migrations at a
shared database. Combine the test override last, using Compose 2.24.4 or later.

```bash
docker compose --env-file .env.defa41 -p defa41-documents \
  -f docker-compose.yml -f docker-compose.documents-full.yml \
  -f docker-compose.defa41-test.yml config
```

The expanded configuration contains credentials, so keep it private. Inspect
`depends_on` for backend, ingestion service, both migration services and
frontend. Verify every client targets the Compose `postgres` service on its
internal 5432 and the dedicated database. The published host port is 55441.
Backend, ingestion, frontend and optional pgAdmin publish 33141, 33241, 33041
and 33541. The override replaces default environment files and published ports.
Check database identity with `current_database()`, `inet_server_port()` and
`pg_control_system()` before migrations. `dev_tools.defa41.run_local` performs
this identity guard for host-side acceptance commands using a recorded
`DEFA41_SYSTEM_IDENTIFIER`. Frontend schema provisioning follows the repository's
Prisma `db push` workflow. Backend uses Alembic. Recheck both actual targets
after provisioning. Do not use the shared host 5432 as an alternative.

For Helm, enable `backend.documents.localParsing.enabled`, set
`backend.documents.localParsing.existingModelClaim` to a prepopulated model PVC,
and use the full image. The model mount is read-only. Helm does not fetch models.
Treat the CPU/memory and timeout defaults as candidates pending acceptance on
your hardware. See the DEFA-41 design and implementation evidence for measured
limits and remaining validation gaps.
