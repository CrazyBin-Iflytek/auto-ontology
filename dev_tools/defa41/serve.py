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

import httpx
from dotenv import dotenv_values
from dev_tools.defa41.run_local import environment, verify


def main() -> None:
    root = Path.cwd()
    env = {
        **{k: v for k, v in dotenv_values(".env").items() if v is not None},
        **environment(),
    }
    verify(env)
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
        DEFAULT_MODELS_MODEL=env.get("DEFA41_CHAT_MODEL", env.get("DEFAULT_MODELS_MODEL", "")),
        DEFAULT_MODELS_ENDPOINT=env.get("DEFAULT_MODELS_ENDPOINT", "http://127.0.0.1:11434/v1"),
        DEFAULT_MODELS_API_KEY=env.get("DEFAULT_MODELS_API_KEY", "ollama-local"),
        EMBED_MODEL=env.get("EMBED_MODEL", "bge-m3:latest"),
        UNSTRUCTURED_EXTRACTOR="auto",
        UNSTRUCTURED_PDF_OCR_MODE="auto",
        UNSTRUCTURED_OCR_LANG="ch",
        UNSTRUCTURED_MODEL_MANIFEST=str(root / ".defa41/models/manifest.json"),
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
    runtime.write_text(
        json.dumps(dict(email=env["AUTO_ONTOLOGY_ADMIN_EMAIL"], password=password))
    )
    runtime.chmod(0o600)
    stop = state / "services.stop"
    stop.unlink(missing_ok=True)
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
                    "auto_ontology.server.__main__:create_app",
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
