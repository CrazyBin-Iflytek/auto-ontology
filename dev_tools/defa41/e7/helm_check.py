# SPDX-License-Identifier: Apache-2.0
"""Render and check the chart locally, exposing only public resource fields."""

import json
from pathlib import Path
import subprocess
import sys

import yaml

VALUES = {
    "UNSTRUCTURED_EXTRACTOR": "auto",
    "UNSTRUCTURED_PDF_OCR_MODE": "auto",
    "UNSTRUCTURED_OCR_LANG": "ch",
    "UNSTRUCTURED_MODEL_MANIFEST": "/opt/document-models/manifest.json",
    "UNSTRUCTURED_PDF_MAX_PAGES": "300",
    "UNSTRUCTURED_PARSE_TIMEOUT_SECONDS": "900",
    "UNSTRUCTURED_DOC_CONVERT_TIMEOUT_SECONDS": "120",
    "UNSTRUCTURED_PARSE_CONCURRENCY": "1",
}


def check(resources):
    backend = next(
        d
        for d in resources
        if d["kind"] == "Deployment" and d["metadata"]["name"] == "defa41"
    )["spec"]["template"]["spec"]
    container = next(c for c in backend["containers"] if c["name"] == "backend")
    env = {e["name"]: e.get("value") for e in container["env"]}
    assert all(env.get(k) == v for k, v in VALUES.items())
    assert {
        "name": "document-models",
        "mountPath": "/opt/document-models",
        "readOnly": True,
    } in container["volumeMounts"]
    assert {
        "name": "document-models",
        "persistentVolumeClaim": {"claimName": "document-models"},
    } in backend["volumes"]
    services = {d["metadata"]["name"] for d in resources if d["kind"] == "Service"}
    assert {"postgres", "frontend", "ingestion-service", "auto-ontology"} <= services
    waits = {}
    for name, init in (
        ("defa41", "wait-for-catalog-schema"),
        ("ingestion", "wait-for-catalog-schema"),
        ("frontend", "wait-for-schema"),
    ):
        pod = next(
            d
            for d in resources
            if d["kind"] == "Deployment" and d["metadata"]["name"] == name
        )["spec"]["template"]["spec"]
        waits[name] = [c["name"] for c in pod["initContainers"]]
        assert {"wait-for-postgres", init} <= set(waits[name])
    jobs = {}
    for name, action in (
        ("auto-ontology-migrate", "migrate"),
        ("frontend-migrate", "prisma/migrate.sh"),
    ):
        job = next(
            d
            for d in resources
            if d["kind"] == "Job" and d["metadata"]["name"].startswith(name + "-")
        )
        assert not job["metadata"].get("annotations", {}).get("helm.sh/hook")
        spec = job["spec"]["template"]["spec"]
        assert "wait-for-postgres" in {c["name"] for c in spec["initContainers"]}
        assert action in spec["containers"][0].get("command", []) + spec["containers"][
            0
        ].get("args", [])
        jobs[name] = dict(hook=False, action=action)
    return dict(
        resource_count=len(resources),
        services=sorted(services),
        variables=VALUES,
        readonly_model_claim=True,
        schema_waits=waits,
        migration_jobs=jobs,
    )


def main():
    helm = sys.argv[1]
    args = [
        "helm/auto-ontology",
        "-f",
        "helm/auto-ontology/examples/documents-full.yaml",
        "--set",
        "adminEmail=e7-render@example.test",
        "--set",
        "adminPassword=defa41-render-only-0605",
    ]
    version = subprocess.check_output([helm, "version", "--short"], text=True).strip()
    lint = subprocess.run(
        [helm, "lint", *args], check=True, text=True, capture_output=True
    )
    rendered = subprocess.run(
        [helm, "template", "defa41", *args], check=True, text=True, capture_output=True
    )
    result = check([x for x in yaml.safe_load_all(rendered.stdout) if x])
    result.update(
        version=version,
        args=args,
        lint=lint.stdout.strip(),
        lint_exit=lint.returncode,
        template_exit=rendered.returncode,
    )
    path = Path(".multica/e7/receipts/helm.json")
    path.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
