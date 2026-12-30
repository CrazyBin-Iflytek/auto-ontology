# SPDX-License-Identifier: Apache-2.0
"""Foreground-owned acceptance services, stopped together on sentinel or timeout."""

from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import signal
import sqlite3
import subprocess
import time
import uuid

import httpx
import psycopg
from dev_tools.defa41.run_local import environment, verify


def main() -> None:
    root = Path.cwd()
    env = environment()
    verify(env)
    if os.getenv("DEFA41_ISOLATE_BACKLOG") == "1":
        resume_ids = [
            str(uuid.UUID(value))
            for value in env.get("DEFA41_RESUME_IDS", "").split(",")
            if value
        ]
        # Hold the same session locks as the production worker so historical
        # interrupted uploads cannot occupy the local inference queue.
        with psycopg.connect(
            host=env["POSTGRES_HOST"],
            port=env["POSTGRES_PORT"],
            user=env["POSTGRES_USER"],
            password=env["POSTGRES_PASSWORD"],
            dbname=env["POSTGRES_DATABASE"],
            autocommit=True,
        ) as conn:
            rows = conn.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(id::text, 0)) "
                "FROM unstructured_document WHERE status IN ('processing', 'extracting') "
                "AND NOT (id::text = ANY(%s))",
                (resume_ids,),
            ).fetchall()
            if not all(row[0] for row in rows):
                raise RuntimeError(
                    "An ingest worker already owns a pending test document"
                )
            print(f"Isolating {len(rows)} historical jobs until shutdown.", flush=True)
            serve(root, env)
    else:
        serve(root, env)


def serve(root: Path, env: dict[str, str]) -> None:
    state = root / ".defa41"
    state.mkdir(exist_ok=True)
    password = secrets.token_urlsafe(24)
    env.update(
        AUTO_ONTOLOGY_ADMIN_EMAIL="defa41-admin@example.test",
        AUTO_ONTOLOGY_ADMIN_PASSWORD=password,
        AUTH_SECRET=secrets.token_urlsafe(48),
        APP_URL="http://127.0.0.1:33041",
        PYTHON_API_URL="http://127.0.0.1:33141",
        INGESTION_SERVICE_URL="http://127.0.0.1:33241",
        DEFAULT_MODELS_MODEL=env.get("DEFA41_CHAT_MODEL", "defa33-qwen3:8b-ctx16k"),
        DEFAULT_MODELS_ENDPOINT="http://127.0.0.1:11434/v1",
        DEFAULT_MODELS_API_KEY="ollama-local",
        EMBED_API_KEY="ollama-local",
        EMBED_ENDPOINT="http://127.0.0.1:11434/v1",
        HF_HUB_OFFLINE="1",
        REASONING_PROVIDER="ollama",
        REASONING_ENDPOINT="http://127.0.0.1:11434",
        REASONING_MODEL=env.get("DEFA41_CHAT_MODEL", "defa33-qwen3:8b-ctx16k"),
        REASONING_API_KEY="",
        NON_REASONING_PROVIDER="ollama",
        NON_REASONING_ENDPOINT="http://127.0.0.1:11434",
        NON_REASONING_MODEL=env.get("DEFA41_CHAT_MODEL", "defa33-qwen3:8b-ctx16k"),
        NON_REASONING_API_KEY="",
        OLLAMA_THINK="false",
        # The local single-model test endpoint is CPU/GPU constrained. Keep the
        # app's existing process-wide call limiter enabled for this harness only.
        LLM_MAX_INFLIGHT="1",
        EMBED_MODEL="bge-m3:latest",
        UNSTRUCTURED_EXTRACTOR="auto",
        UNSTRUCTURED_PDF_OCR_MODE=env.get("DEFA41_OCR_MODE", "auto"),
        UNSTRUCTURED_OCR_LANG="ch",
        UNSTRUCTURED_MODEL_MANIFEST=env.get(
            "DEFA41_MODEL_MANIFEST", str(root / ".defa41/models/manifest.json")
        ),
        UNSTRUCTURED_UPLOAD_DIR=str(state / "uploads"),
        UNSTRUCTURED_EXTRACT_ON_UPLOAD="true",
        CONNECTION_STRINGS="sqlite:///" + str(state / "structured.db"),
        NODE_TLS_REJECT_UNAUTHORIZED="1",
        PORT="33141",
    )
    with sqlite3.connect(state / "structured.db") as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS office(id INTEGER PRIMARY KEY, name TEXT, region TEXT)"
        )
        c.execute("INSERT OR IGNORE INTO office VALUES (1,'Orion','Synthetic')")
    runtime = state / "runtime.json"
    runtime.touch(mode=0o600, exist_ok=True)
    runtime.chmod(0o600)
    runtime.write_text(
        json.dumps(dict(email=env["AUTO_ONTOLOGY_ADMIN_EMAIL"], password=password))
    )
    stop = state / "services.stop"
    stop.unlink(missing_ok=True)
    (state / "services.ready").unlink(missing_ok=True)
    processes = []
    files = []
    try:
        subprocess.run(
            ["pnpm", "exec", "prisma", "db", "push"],
            cwd=root / "frontend",
            env=env,
            check=True,
        )
        commands = [
            (
                "backend",
                [
                    str(root / ".venv/bin/python"),
                    "-m",
                    "uvicorn",
                    (
                        "dev_tools.defa41.fault_backend:create_app"
                        if env.get("DEFA41_FAULT_FILE")
                        else "auto_ontology.server.__main__:create_app"
                    ),
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "33141",
                ],
                root,
            ),
            (
                "frontend",
                [
                    "pnpm",
                    "exec",
                    "next",
                    "start",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    "33041",
                ],
                root / "frontend",
            ),
        ]
        for name, cmd, cwd in commands:
            log = (root / ".multica" / f"defa41-{name}.log").open("w")
            files.append(log)
            p = subprocess.Popen(
                cmd, cwd=cwd, env=env, stdout=log, stderr=log, start_new_session=True
            )
            processes.append(p)
        (state / "services.pids.json").write_text(
            json.dumps([p.pid for p in processes])
        )
        with httpx.Client(timeout=3) as client:
            for url in [
                "http://127.0.0.1:33141/api/health",
                "http://127.0.0.1:33041/login",
            ]:
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    if any(p.poll() is not None for p in processes):
                        raise RuntimeError("Acceptance service exited")
                    try:
                        if client.get(url).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError("Acceptance readiness deadline exceeded")
        print("Acceptance services ready on loopback 33041 and 33141.", flush=True)
        (state / "services.ready").write_text("ready")
        deadline = time.monotonic() + 7200
        while not stop.exists() and time.monotonic() < deadline:
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("Acceptance service exited")
            time.sleep(1)
    finally:
        (state / "services.ready").unlink(missing_ok=True)
        for p in processes:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
        for p in processes:
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
        for log in files:
            log.close()
        print("Acceptance service process groups reaped.", flush=True)


if __name__ == "__main__":
    main()
