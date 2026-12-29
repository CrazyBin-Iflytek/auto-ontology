# SPDX-License-Identifier: Apache-2.0
"""Record a whitelist of runtime metadata and hashes from the E7 containers."""

import hashlib
import json
import subprocess

from dev_tools.defa41.e7.run import RECEIPTS

SPECS = {
    "postgres": (),
    "backend": (
        "/app/unstructured_ao/ingest.py",
        "/app/auto_ontology/utils/llm_budget.py",
        "/app/uv.lock",
        "/usr/local/bin/entrypoint.sh",
    ),
    "ingestion": ("/app/uv.lock", "/usr/local/bin/entrypoint.sh"),
    "backend-migrate": (
        "/app/alembic.ini",
        "/app/uv.lock",
        "/usr/local/bin/entrypoint.sh",
    ),
    "frontend": (
        "/app/frontend/server.js",
        "/app/frontend/.next/routes-manifest.json",
        "/app/frontend/.next/server/app-paths-manifest.json",
    ),
    "frontend-migrate": (
        "/app/migrate/prisma/schema.prisma",
        "/app/migrate/prisma.config.ts",
        "/app/migrate/prisma/migrate.sh",
    ),
}


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def inside(role, *args):
    return command("docker", "exec", "-u", "1000", f"defa41-{role}", *args)


def main():
    report = {}
    for role, files in SPECS.items():
        name = f"defa41-{role}"
        row = json.loads(command("docker", "inspect", name))[0]
        assert (
            row["Config"]["Labels"]["com.docker.compose.project"] == "defa41-documents"
        )
        networks = row["NetworkSettings"]["Networks"]
        assert set(networks) == {"defa41-documents_default"}
        binds = row["HostConfig"]["PortBindings"] or {}
        for rules in binds.values():
            assert all(x["HostIp"] == "127.0.0.1" for x in rules)
        mounts = [
            {k: x[k] for k in ("Type", "Destination", "RW")}
            | ({"Name": x["Name"]} if x["Type"] == "volume" else {})
            for x in row["Mounts"]
        ]
        hashes = {}
        if not row["State"]["Running"] and files:
            # The exited migration container retains the exact executed filesystem.
            for path in files:
                archive = subprocess.check_output(
                    ["docker", "cp", f"{name}:{path}", "-"]
                )
                import io
                import tarfile

                with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                    entry = tar.extractfile(tar.getmembers()[0])
                    assert entry
                    hashes[path] = hashlib.file_digest(entry, "sha256").hexdigest()
        elif files:
            hashes = {
                path: inside(role, "sha256sum", path).split()[0] for path in files
            }
        report[role] = dict(
            image=row["Image"],
            image_tag=row["Config"]["Image"],
            revision=row["Config"]["Labels"].get("org.opencontainers.image.revision"),
            network=networks["defa41-documents_default"]["IPAddress"],
            ports=binds,
            mounts=mounts,
            hashes=hashes,
            entrypoint=row["Config"]["Entrypoint"],
            command=row["Config"]["Cmd"],
        )
    assert any(
        x["Destination"] == "/opt/document-models" and not x["RW"]
        for x in report["backend"]["mounts"]
    )
    assert any(
        x.get("Name") == "defa41-documents_postgres_data"
        for x in report["postgres"]["mounts"]
    )
    assert any(
        x.get("Name") == "defa41-documents_documents_data"
        for x in report["backend"]["mounts"]
    )

    report["backend"]["checks"] = json.loads(
        inside(
            "backend",
            "python",
            "-c",
            """
import json, socket, urllib.request
from importlib.metadata import version
from unstructured_ao.capabilities import model_manifest
from auto_ontology.server.__main__ import create_app
from auto_ontology.utils import llm_budget
from auto_ontology.utils.llm_invoke import _OllamaChatModel
manifest = model_manifest()
assert len(manifest['files']) == 17
try:
    socket.create_connection(('192.0.2.1', 443), timeout=2).close()
except OSError:
    denied = True
else:
    raise AssertionError('Egress test address was unexpectedly reachable')
endpoint = 'http://host.docker.internal:11434'
def get(path):
    return json.load(urllib.request.urlopen(endpoint + path, timeout=3))
models = {'defa33-qwen3:8b-ctx16k', 'bge-m3:latest'}
assert models <= {tag['name'] for tag in get('/api/tags')['models']}
print(json.dumps(dict(versions={k:version(k) for k in ('docling-slim','rapidocr','onnxruntime','torch')},
                      model_files=manifest['files'], external_test_address_rejected=denied,
                      ollama=get('/api/version')['version'], ollama_models=sorted(models))))
""",
        ).splitlines()[-1]
    )
    report["backend"]["python"] = inside("backend", "python", "--version")
    report["backend"]["libreoffice"] = inside("backend", "soffice", "--version")
    report["frontend"]["node"] = inside("frontend", "node", "--version")
    report["frontend"]["version"] = inside(
        "frontend",
        "node",
        "-p",
        "require('./frontend/node_modules/next/package.json').version",
    )
    report["frontend"]["rewrite_manifest"] = json.loads(
        inside("frontend", "cat", "/app/frontend/.next/routes-manifest.json")
    )["rewrites"]
    assert not any(report["frontend"]["rewrite_manifest"].values())
    assert (
        inside("frontend", "printenv", "PYTHON_API_URL") == "http://auto-ontology:3001"
    )
    report["frontend"]["python_proxy_target"] = "http://auto-ontology:3001"
    (RECEIPTS / "runtime-attestation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
