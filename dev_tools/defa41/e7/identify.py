# SPDX-License-Identifier: Apache-2.0
"""Runtime database guard for the DEFA-41 acceptance images."""

import json
import os
import subprocess
import sys

import psycopg
from psycopg import sql

# Use the same URL resolver as the application and Alembic.
from postgres import get_postgres_connection_string


def identify(role):
    url = get_postgres_connection_string()
    frontend = role.startswith("frontend") or role.endswith("frontend")
    schema = "frontend" if frontend else "public"
    if frontend:
        url = subprocess.check_output(
            [
                "node",
                "-e",
                "process.stdout.write(require('./prisma.config.ts').default.datasource.url)",
            ],
            cwd="/app/migrate",
            env={**os.environ, "DOTENV_CONFIG_QUIET": "true"},
            text=True,
        ).strip()
        if not url.endswith("?schema=frontend"):
            raise ValueError("Prisma did not resolve frontend as its datasource schema")
        url = url.removesuffix("?schema=frontend")
    with psycopg.connect(
        url,
        options=("-c search_path=frontend " if frontend else "")
        + "-c default_transaction_read_only=on",
    ) as conn:
        identity = conn.execute(
            "select current_database(), host(inet_server_addr()), inet_server_port(), system_identifier::text,current_schema() from pg_control_system()"
        ).fetchone()
        if list(identity) != [
            "auto_ontology_defa41_test",
            "172.25.0.2",
            5432,
            os.environ["DEFA41_SYSTEM_IDENTIFIER"],
            schema,
        ]:
            raise ValueError(
                "Database identity differs from the witnessed test service"
            )
        if not frontend:
            default_schema = conn.execute("select current_schema()").fetchone()[0]
            assert default_schema == "public"
        counts = {}
        for table in (
            "public.unstructured_document",
            "frontend.conversation_analytics",
            "frontend.user",
            "frontend.messages",
            "frontend.conversations",
        ):
            if conn.execute("select to_regclass(%s)", (table,)).fetchone()[0]:
                ref = sql.Identifier(*table.split("."))
                counts[table] = conn.execute(
                    sql.SQL("select count(*) from {}").format(ref)
                ).fetchone()[0]
        analytics_column = conn.execute(
            "select exists (select from information_schema.columns where table_schema='frontend' and table_name='conversation_analytics' and column_name='user_id')"
        ).fetchone()[0]
        if not analytics_column and counts.get("frontend.conversation_analytics", 0):
            raise ValueError(
                "Unsafe migration. The old analytics table has historical rows."
            )
        alembic = conn.execute(
            "select version_num from public.alembic_version"
        ).fetchone()[0]
        if alembic != "a9d3e7c51f20":
            # This particular acceptance only authorizes a no-diff rerun.
            raise ValueError(
                "Unreviewed Alembic upgrade would change the preserved database"
            )
        print(
            json.dumps(
                dict(
                    role=role,
                    identity=identity,
                    counts=counts,
                    analytics_user_id=analytics_column,
                    alembic=alembic,
                )
            ),
            flush=True,
        )
        return counts


def main():
    role = os.environ["E7_ROLE"]
    before = identify(role)
    if len(sys.argv) == 1:
        return
    if role == "frontend-migrate":
        # Test for a no-diff reconciliation before invoking migrate.sh.
        subprocess.run(
            [
                "node",
                "node_modules/prisma/build/index.js",
                "migrate",
                "diff",
                "--from-config-datasource",
                "--to-schema",
                "prisma/schema.prisma",
                "--exit-code",
            ],
            cwd="/app/migrate",
            check=True,
        )
    result = subprocess.run(sys.argv[1:], check=False)
    print(f"guarded migration exit={result.returncode}", flush=True)
    if before != identify(role):
        raise ValueError("Historical row counts changed during migration")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
