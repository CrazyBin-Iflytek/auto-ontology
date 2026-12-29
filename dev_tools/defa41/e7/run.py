# SPDX-License-Identifier: Apache-2.0
"""Foreground acceptance runner for the existing DEFA-41 Compose project."""

from pathlib import Path
import argparse
import json
import os
import secrets
import subprocess

import psycopg

from dev_tools.defa41.e7.audit import CLIENTS, audit
from dev_tools.defa41.run_local import environment, verify

ROOT = Path.cwd()
STATE = ROOT / ".multica/e7"
RECEIPTS = STATE / "receipts"
COMPOSE = ["docker", "compose", "--env-file", ".env.defa41", "-p", "defa41-documents"]
for filename in (
    "docker-compose.yml",
    "docker-compose.documents-full.yml",
    "docker-compose.defa41-test.yml",
    "dev_tools/defa41/e7/compose.yml",
):
    COMPOSE.extend(["-f", filename])


def private(path, data):
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w"
    ) as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(data)


def setup(env):
    endpoint = "http://host.docker.internal:11434"
    model = "defa33-qwen3:8b-ctx16k"
    password = secrets.token_urlsafe(24)
    email = f"defa41-e7-{secrets.token_hex(4)}@example.test"
    runtime = dict(
        DEFA41_SYSTEM_IDENTIFIER=env["DEFA41_SYSTEM_IDENTIFIER"],
        AUTO_ONTOLOGY_ADMIN_EMAIL=email,
        AUTO_ONTOLOGY_ADMIN_PASSWORD=password,
        AUTH_SECRET=secrets.token_urlsafe(48),
        APP_URL="http://127.0.0.1:33041",
        DEFAULT_MODELS_MODEL=model,
        DEFAULT_MODELS_ENDPOINT=endpoint + "/v1",
        DEFAULT_MODELS_API_KEY="ollama-local",
        EMBED_API_KEY="ollama-local",
        EMBED_ENDPOINT=endpoint + "/v1",
        EMBED_MODEL="bge-m3:latest",
        REASONING_PROVIDER="ollama",
        NON_REASONING_PROVIDER="ollama",
        REASONING_ENDPOINT=endpoint,
        NON_REASONING_ENDPOINT=endpoint,
        REASONING_MODEL=model,
        NON_REASONING_MODEL=model,
        OLLAMA_THINK="false",
        LLM_MAX_INFLIGHT="1",
        UNSTRUCTURED_EXTRACT_ON_UPLOAD="true",
        HF_HUB_OFFLINE="1",
        CONNECTION_STRINGS="sqlite:////data/structured.db",
        UV_OFFLINE="1",
        DOTENV_CONFIG_QUIET="true",
    )
    private(STATE / "runtime.env", "".join(f"{k}={v}\n" for k, v in runtime.items()))
    private(STATE / "runtime.json", json.dumps(dict(email=email, password=password)))


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "prepare", help="Validate configuration without starting services"
    )
    actions.add_parser(
        "inspect", help="Verify the five database clients without migrating"
    )
    exercise = actions.add_parser(
        "exercise", help="Run a command while services are up"
    )
    exercise.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "exercise" and not args.command:
        exercise.error("a foreground acceptance command is required")
    env = environment()
    verify(env)
    env.update(
        DOCUMENT_MODELS_DIR=str(ROOT / ".defa41/models"),
        E7_HISTORIC_UPLOADS=str(ROOT / ".defa41/uploads"),
        E7_HISTORIC_RECOVERY=str(ROOT / ".defa41/recovery"),
    )
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    if args.action == "prepare" and not (STATE / "runtime.env").exists():
        setup(env)

    def compose(*rest, **kw):
        return subprocess.run([*COMPOSE, *rest], env=env, check=True, **kw)

    config = json.loads(
        compose("config", "--format", "json", capture_output=True).stdout
    )
    for role in CLIENTS:
        actual = config["services"][role]["environment"]
        assert actual["POSTGRES_USER"] == env["DEFA41_USER"]
        assert actual["POSTGRES_PASSWORD"] == env["DEFA41_PASSWORD"]
        assert not actual.get("DATABASE_URL")
    (RECEIPTS / "compose.json").write_text(json.dumps(audit(config), indent=2) + "\n")
    if args.action == "prepare":
        return

    image_ids = {
        k: subprocess.check_output(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                "{{.Id}}",
                config["services"][k]["image"],
            ],
            text=True,
        ).strip()
        for k in CLIENTS
    }
    with psycopg.connect(
        host="127.0.0.1",
        port=55441,
        user=env["DEFA41_USER"],
        password=env["DEFA41_PASSWORD"],
        dbname="auto_ontology_defa41_test",
        autocommit=True,
    ) as conn:
        if args.action == "exercise":
            # Only the service owner protects recovery jobs for its whole lifetime.
            # Read-only inspection can run while that owner holds the locks.
            rows = conn.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(id::text, 0)) FROM unstructured_document "
                "WHERE status IN ('processing','extracting')"
            ).fetchall()
            assert all(row[0] for row in rows), "Historical ingest already running"
            print(f"Protected {len(rows)} unfinished historical jobs", flush=True)
        with (RECEIPTS / "database.log").open("a") as f:
            for role in CLIENTS:
                compose(
                    "run",
                    "--rm",
                    "--no-deps",
                    "--pull",
                    "never",
                    role,
                    "python",
                    "/e7/identify.py",
                    stdout=f,
                )
        if args.action == "inspect":
            return
        try:
            for role in ("auto-ontology-migrate", "frontend-migrate"):
                with (RECEIPTS / (role + ".log")).open("a") as f:
                    compose(
                        "run", "--rm", "--no-deps", "--pull", "never", role, stdout=f
                    )
            # Replace only the acceptance clients with the audited images.
            # Hold the tested Postgres container and its volume in place.
            compose(
                "up",
                "--no-start",
                "--no-deps",
                "--force-recreate",
                "--no-build",
                "--pull",
                "never",
                *CLIENTS,
            )
            # Start the full dependency graph. Canonical migration containers
            # execute the same guards as the one-shot checks above.
            compose(
                "up",
                "-d",
                "--no-recreate",
                "--no-build",
                "--pull",
                "never",
                "auto-ontology-frontend",
            )
            for role, expected in image_ids.items():
                cid = (
                    compose("ps", "-a", "-q", role, capture_output=True)
                    .stdout.decode()
                    .strip()
                )
                assert cid
                actual = subprocess.check_output(
                    ["docker", "inspect", "-f", "{{.Image}}", cid], text=True
                ).strip()
                assert actual == expected
            subprocess.run(args.command, env=env, check=True)
        finally:
            for role in ("auto-ontology-migrate", "frontend-migrate"):
                with (RECEIPTS / (role + ".log")).open("a") as f:
                    compose("logs", "--no-color", role, stdout=f)
            compose(
                "stop", "auto-ontology-frontend", "auto-ontology", "ingestion-service"
            )


if __name__ == "__main__":
    main()
