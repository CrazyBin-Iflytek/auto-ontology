# SPDX-License-Identifier: Apache-2.0
"""Run an acceptance command only after checking the dedicated database identity."""

from __future__ import annotations

import os
import subprocess
import sys

import psycopg
from dotenv import dotenv_values


def environment() -> dict[str, str]:
    """Explicit host-side configuration, never the default .env database."""
    env = dict(os.environ)
    env.update({k: v for k, v in dotenv_values(".env.defa41").items() if v is not None})
    env.update(
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT="55441",
        POSTGRES_DATABASE="auto_ontology_defa41_test",
        POSTGRES_USER=env["DEFA41_USER"],
        POSTGRES_PASSWORD=env["DEFA41_PASSWORD"],
        NODE_TLS_REJECT_UNAUTHORIZED="1",
    )
    return env


def verify(env: dict[str, str]) -> None:
    """Check the actual TCP server and recorded cluster before any migration/write."""
    with psycopg.connect(
        host=env["POSTGRES_HOST"],
        port=env["POSTGRES_PORT"],
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        dbname=env["POSTGRES_DATABASE"],
    ) as connection:
        row = connection.execute(
            "SELECT current_database(), inet_server_addr()::text, inet_server_port(), system_identifier::text FROM pg_control_system()"
        ).fetchone()
    if (
        row[0] != "auto_ontology_defa41_test"
        or row[2] != 5432
        or row[3] != env.get("DEFA41_SYSTEM_IDENTIFIER")
    ):
        raise RuntimeError("Refusing to run against an unverified acceptance database.")
    print(
        f"Verified isolated database {row[0]}, container TCP port {row[2]}, matching cluster identifier.",
        flush=True,
    )


def main() -> None:
    env = environment()
    verify(env)
    if len(sys.argv) > 1:
        raise SystemExit(subprocess.run(sys.argv[1:], env=env).returncode)


if __name__ == "__main__":
    main()
