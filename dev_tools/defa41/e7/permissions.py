# SPDX-License-Identifier: Apache-2.0
"""Verify E7's real authorization routes using only synthetic test identities."""

from contextlib import ExitStack
import json
import subprocess
import time
from uuid import uuid4

import httpx
import psycopg

from dev_tools.defa41.acceptance import documents
from dev_tools.defa41.e7.accept import BASE, STATE, ready
from dev_tools.defa41.run_local import environment, verify

DOCS = "/api/documents"


def user(conn, admin_email, role):
    """Reuse the synthetic bootstrap password hash without reading it into Python."""
    identity = uuid4().hex
    email = f"e7-role-{identity}@example.test"
    with conn.transaction():
        conn.execute(
            """insert into frontend."user"
            (id,name,email,"emailVerified","updatedAt",role)
            values (%s,'E7 test account',%s,true,now(),%s)""",
            (identity, email, role),
        )
        result = conn.execute(
            """insert into frontend.account
            (id,"accountId","providerId","userId",password,"updatedAt")
            select %s,%s,'credential',%s,a.password,now()
            from frontend.account a join frontend."user" u on u.id=a."userId"
            where u.email=%s and a."providerId"='credential'""",
            (uuid4().hex, identity, identity, admin_email),
        )
        assert result.rowcount == 1
    return email, identity


def snapshot(conn, doc_id, absent_name):
    row = conn.execute(
        "select row_to_json(d), d.path from unstructured_document d where id=%s",
        (doc_id,),
    ).fetchone()
    assert row and row[1].startswith("/data/documents/")
    files = subprocess.check_output(
        ["docker", "exec", "-u", "1000", "defa41-backend", "sha256sum", row[1]],
        text=True,
    ).splitlines()
    values = [row[0], files]
    for schema, tables in (
        (
            "public",
            ("unstructured_chunk", "unstructured_attribute", "unstructured_term"),
        ),
        ("vdb", ("unstructured_chunks", "unstructured_attributes")),
    ):
        for table in tables:
            condition = (
                "term_id in (select id from public.unstructured_term where document_id=%s)"
                if table == "unstructured_attribute"
                else "document_id=%s"
            )
            values.append(
                conn.execute(
                    f"select md5(coalesce(string_agg(row_to_json(d)::text, '' "
                    f"order by row_to_json(d)::text), '')) from {schema}.{table} d "
                    f"where {condition}",
                    (doc_id,),
                ).fetchone()[0]
            )
    count = conn.execute(
        "select count(*) from unstructured_document where name=%s", (absent_name,)
    ).fetchone()[0]
    assert count == 0
    return values


def exercise(conn, auth, doc_id, report):
    with ExitStack() as stack:

        def session():
            return stack.enter_context(
                httpx.Client(base_url=BASE, timeout=30, trust_env=False)
            )

        admin, anonymous = session(), session()
        admin.post("/api/auth/sign-in/email", json=auth).raise_for_status()
        assert admin.get("/api/auth/get-session").json()["user"]["role"] == "admin"
        roster = {}
        for role in ("viewer", None):
            client = session()
            email, identity = user(conn, auth["email"], role)
            client.post(
                "/api/auth/sign-in/email",
                json=dict(email=email, password=auth["password"]),
            ).raise_for_status()
            authenticated = client.get("/api/auth/get-session").json()["user"]
            assert authenticated["id"] == identity and authenticated.get("role") == role
            roster[role] = client

        def denied(resp, code):
            assert resp.status_code == code, (resp.request.method, resp.status_code)
            assert resp.json() == {
                "error": {401: "Unauthorized", 403: "Forbidden"}[code]
            }
            return code

        report["anonymous_list"] = denied(anonymous.get(DOCS), 401)
        report["authenticated_no_role_list"] = denied(roster[None].get(DOCS), 403)
        viewer = roster["viewer"]
        assert any(x["id"] == doc_id for x in documents(viewer))
        report["viewer_list"] = 200

        name = f"e7-permission-control-{uuid4().hex}.pdf"
        content = {"file": (name, b"synthetic permission probe")}
        path = f"{DOCS}/{doc_id}"
        before = snapshot(conn, doc_id, name)
        report["viewer_upload"] = denied(viewer.post(DOCS, files=content), 403)
        report["viewer_retry"] = denied(viewer.post(path + "/retry"), 403)
        report["viewer_delete"] = denied(viewer.delete(path), 403)
        assert before == snapshot(conn, doc_id, name)
        report["denied_requests_leave_document_file_chunks_and_vectors_intact"] = True

        def await_failed(ident, since):
            row = ready(
                admin,
                lambda rows: next((x for x in rows if x["id"] == ident), None),
                since,
            )
            assert row["status"] == "failed"
            return row["status"]

        start = time.monotonic()
        upload = admin.post(DOCS, files=content)
        assert upload.status_code == 202
        report["admin_upload"] = 202
        ident = upload.json()["data"]["id"]
        report["admin_invalid_control_terminal"] = await_failed(ident, start)
        start = time.monotonic()
        assert admin.post(f"{DOCS}/{ident}/retry").status_code == 202
        report["admin_retry"] = 202
        assert await_failed(ident, start) == "failed"
        assert admin.delete(f"{DOCS}/{ident}").status_code == 200
        assert before == snapshot(conn, doc_id, name)
        report["admin_delete"] = 200


def main():
    env = environment()
    verify(env)
    receipts = STATE / "receipts"
    live = sorted(receipts.glob("live-*/storage.jsonl"))[-1]
    target = json.loads(live.read_text().splitlines()[0])["id"]
    auth = json.loads((STATE / "runtime.json").read_text())
    report = {}
    with psycopg.connect(
        host="127.0.0.1",
        port=55441,
        dbname="auto_ontology_defa41_test",
        user=env["DEFA41_USER"],
        password=env["DEFA41_PASSWORD"],
        autocommit=True,
    ) as conn:
        try:
            exercise(conn, auth, target, report)
        finally:
            (receipts / "permissions.json").write_text(
                json.dumps(report, indent=2) + "\n"
            )


if __name__ == "__main__":
    main()
