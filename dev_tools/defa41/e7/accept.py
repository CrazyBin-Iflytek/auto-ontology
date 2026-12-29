# SPDX-License-Identifier: Apache-2.0
"""Exercise synthetic E7 documents through the actual isolated web application."""

import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

import httpx
from sqlalchemy import text

from dev_tools.defa41.acceptance import documents, question, upload
from dev_tools.defa41.run_local import environment, verify
from dev_tools.defa41.verify_chat import cases

STATE = Path(".multica/e7")
BASE = "http://127.0.0.1:33041"
FIXTURES = Path(".defa41/samples")
API_SAMPLES = (
    "image-only-retention-memo.pdf",
    "warranty-zh.doc",
    "warranty-zh.docx",
    "orion-return-policy.pdf",
    "retention-cross-page-table.pdf",
)
UI_SAMPLES = ("image-only-retention-memo.pdf", "warranty-zh.doc")


def emit(path, value):
    with path.open("a") as file:
        print(json.dumps(value, ensure_ascii=False), file=file, flush=True)
    print(path.name, value.get("sample"), value.get("status"), flush=True)


def browser(*args):
    return subprocess.check_output(
        ["agent-browser", "--session", "defa41-e7", *map(str, args)],
        text=True,
        timeout=55,
    ).strip()


def ready(c, selected, start, timeout=350):
    states = []
    while (elapsed := time.monotonic() - start) < timeout:
        row = selected(documents(c))
        if row:
            if not states or states[-1][0] != row["status"]:
                states.append([row["status"], round(elapsed, 3)])
            if row["status"] in ("ready", "failed"):
                return {**row, "states": states}
        time.sleep(0.4)
    raise TimeoutError(states)


def browser_auth(c):
    from dev_tools.defa41.e7.run import private

    cookies = [
        dict(
            name=x.name,
            value=x.value,
            domain=x.domain,
            path=x.path,
            httpOnly=True,
            secure=x.secure,
            sameSite="Lax",
            expires=-1,
        )
        for x in c.cookies.jar
    ]
    path = STATE / "browser.auth"
    private(path, json.dumps(dict(cookies=cookies, origins=[])))
    try:
        browser("--state", path, "open", BASE + "/settings/documents")
    finally:
        path.unlink()


def storage(engine, row):
    from unstructured_ao import dal
    from collections import Counter

    with engine.connect() as conn:
        identity = row["id"]
        stored = dal.get_document(conn, identity)
        assert stored["status"] == "ready"
        assert stored["path"].startswith("/data/documents/")
        chunks = dal.get_document_chunks(conn, identity)
        attrs = dal.get_document_attributes(conn, identity)
        term = dal.get_document_term(conn, identity)
        assert term and term["name"].strip() and term["description"].strip()
        assert chunks
        if row["sample"] == API_SAMPLES[0]:
            assert attrs
        for kind, values in (("chunks", chunks), ("attributes", attrs)):
            ids = (
                conn.execute(
                    text(
                        f"SELECT langchain_id FROM vdb.unstructured_{kind} "
                        "WHERE document_id=:id AND embedding IS NOT NULL"
                    ),
                    {"id": identity},
                )
                .scalars()
                .all()
            )
            assert Counter(map(str, ids)) == Counter(str(x["id"]) for x in values)
            assert len(set(ids)) == len(ids)
        return {
            "chunks": chunks,
            "counts": {"chunks": len(chunks), "attributes": len(attrs)},
            "term_present": True,
            "normalized_vectors_matched": True,
        }


def screenshot(path, selector=None):
    target = path.resolve()
    browser("screenshot", *([selector] if selector else []), target)
    assert target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), target.name


def document_row(name):
    return f"tr:has-text({json.dumps(name, ensure_ascii=False)})"


def replay(result, path):
    source = result["sources"][0]
    label = source["document"]
    if pages := source.get("pages"):
        label += " · pages " + ", ".join(map(str, pages))
    elif page := source.get("page"):
        label += f" · page {page}"
    if section := source.get("section_heading"):
        label += f" · {section}"
    if table := source.get("table_index"):
        label += f" · 表 {table}"
    browser("open", BASE + "/chat?focus=" + result["conversation_id"])
    for index in range(2):
        if index:
            browser("reload")
        browser("wait", "--text", "Sources")
        labels, answer = json.loads(
            browser(
                "eval",
                """(() => {
          const el = Array.from(document.querySelectorAll("main div")).find(
            x => !x.children.length && x.innerText === "Sources");
          return [Array.from(el.parentElement.querySelectorAll("li"), x => x.innerText),
            document.querySelector("main").innerText.split("Sources")[0]];
        })()""",
            )
        )
        assert labels == [label], (label, labels)
        assert result["answer"].rstrip("。.") in answer
    screenshot(path, "main")
    return label


def run(out):
    env = environment()
    verify(env)
    os.environ.update(env)
    from auto_ontology.dal.session import get_engine

    engine = get_engine()
    runtime = json.loads((STATE / "runtime.json").read_text())
    with httpx.Client(base_url=BASE, timeout=210, trust_env=False) as c:
        for _ in range(30):
            try:
                if c.get("/login").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        c.post("/api/auth/sign-in/email", json=runtime).raise_for_status()
        assert c.get("/api/configurations/unstructured-flow").json()["enabled"]
        browser_auth(c)
        all_rows = []
        for channel, samples in (("api", API_SAMPLES), ("ui", UI_SAMPLES)):
            for name in samples:
                path = FIXTURES / name
                start = time.monotonic()
                if channel == "api":
                    ident = upload(c, path)["id"]

                    def selected(rows):
                        return next((r for r in rows if r["id"] == ident), None)
                else:
                    before = {r["id"] for r in documents(c)}
                    browser("open", BASE + "/settings/documents")
                    browser("wait", "--text", "Upload Files")
                    browser(
                        "find",
                        "role",
                        "button",
                        "click",
                        "--name",
                        "Upload Files",
                        "--exact",
                    )
                    browser("upload", "input[type=file]", path.resolve())
                    browser(
                        "find", "role", "button", "click", "--name", "Upload", "--exact"
                    )

                    def selected(rows):
                        return next((r for r in rows if r["id"] not in before), None)

                row = ready(c, selected, start)
                row = {k: row[k] for k in ("id", "name", "status", "error", "states")}
                row.update(
                    sample=name,
                    channel=channel,
                    retry_posts=0,
                    sample_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                )
                emit(out / "uploads.jsonl", row)
                if row["status"] != "ready":
                    continue
                if channel == "ui":
                    browser("reload")
                    browser("wait", "--text", row["name"])
                    visible = json.loads(
                        browser(
                            "eval",
                            "Array.from(document.querySelectorAll('tr')).map(x=>x.innerText)",
                        )
                    )
                    assert any(
                        x.startswith(row["name"]) and "Ready" in x for x in visible
                    )
                    screenshot(out / f"upload-{name}.png", document_row(row["name"]))
                state = storage(engine, row)
                chunks = state.pop("chunks")
                emit(out / "storage.jsonl", {**row, **state})
                all_rows.append((row, chunks))
        if not all_rows:
            return 1
        failures = len(API_SAMPLES) + len(UI_SAMPLES) - len(all_rows)
        for row, chunks in all_rows:
            for pattern, facts, page, table, section, excluded in cases(row["sample"]):
                prompt = pattern.format(name=row["name"])
                candidates = [
                    ch
                    for ch in chunks
                    if ch["page_number"] == page
                    and ch["source_metadata"].get("table_index") == table
                    and all(fact in ch["content"] for fact in facts)
                ]
                assert len(candidates) == 1, (row["sample"], table)
                ch = candidates[0]
                identity = dict(
                    document_id=row["id"],
                    document=row["name"],
                    chunk_id=str(ch["id"]),
                    page=page,
                    table_index=table,
                )
                if section:
                    assert ch["source_metadata"]["section_heading"] == section
                    identity["section_heading"] = section
                if row["sample"] == "retention-cross-page-table.pdf":
                    assert ch["source_metadata"]["page_numbers"] == [2, 3]
                    identity["pages"] = [2, 3]
                for attempt in range(1, 4):
                    start = time.monotonic()
                    record = dict(
                        sample=row["sample"],
                        channel=row["channel"],
                        repetition=attempt,
                        expected=facts,
                        identity=identity,
                        question=prompt,
                    )
                    dest = out / f"{row['channel']}-{row['sample']}-t{table}-{attempt}"
                    # Path.with_suffix() in question() replaces the final dot component.
                    dest = dest.with_name(dest.name.replace(".", "_"))
                    try:
                        record.update(question(c, prompt, facts, identity, dest))
                        if excluded:
                            assert excluded not in record["answer"].replace(
                                row["name"], ""
                            )
                        with engine.connect() as conn:
                            stored = conn.execute(
                                text(
                                    "SELECT content, metadata FROM frontend.messages "
                                    "WHERE role='assistant' AND conversation_id=:id"
                                ),
                                {"id": record["conversation_id"]},
                            ).one()
                        assert stored[0] == record["answer"]
                        assert stored[1]["sources"] == record["sources"]
                        record["ui_source"] = replay(record, dest.with_suffix(".png"))
                        record["status"] = "pass"
                    except Exception as exc:
                        failures += 1
                        record.update(status="failed", error=type(exc).__name__)
                    record["seconds"] = round(time.monotonic() - start, 3)
                    emit(out / "chat.jsonl", record)
        return int(bool(failures))


if __name__ == "__main__":
    root = STATE / "receipts" / time.strftime("live-%Y%m%d-%H%M%S")
    root.mkdir()
    try:
        raise SystemExit(run(root))
    finally:
        with contextlib.suppress(Exception):
            browser("close")
