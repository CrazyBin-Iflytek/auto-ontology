# SPDX-License-Identifier: Apache-2.0
"""Check browser-originated Chat, legacy replay and a missing fact in E7."""

import contextlib
import json
import time

import httpx
import psycopg
from psycopg.types.json import Jsonb

from dev_tools.defa41.e7.accept import (
    BASE,
    STATE,
    browser,
    browser_auth,
    document_row,
    emit,
    replay,
    screenshot,
)
from dev_tools.defa41.run_local import environment, verify


def latest(rows, channel, name):
    matches = [r for r in rows if r["channel"] == channel and r["sample"] == name]
    assert len(matches) == 1 and matches[0]["status"] == "ready"
    return matches[0]


def browser_chat(c, row, expected, out):
    name = row["name"]
    prompt = f"What retention code and period does {name} specify in months?"
    before = {x["id"] for x in c.get("/api/conversations").json()}
    browser("open", BASE + "/chat")
    browser("wait", "textarea")
    browser("fill", "textarea", prompt)
    browser("click", 'button[aria-label="Send message"]')
    start = time.monotonic()
    for _ in range(160):
        body = json.loads(browser("eval", "document.querySelector('main').innerText"))
        if "Sources" in body:
            break
        time.sleep(1)
    else:
        raise TimeoutError("The browser received no sources")
    assert "COPPER-829" in body and "83" in body and name + " · page 1" in body
    convs = c.get("/api/conversations").json()
    for conv in convs:
        if conv["id"] in before:
            continue
        messages = c.get("/api/conversations/" + conv["id"]).json()["messages"]
        if len(messages) == 2 and messages[0]["content"] == prompt:
            saved = messages[1]
            break
    else:
        raise AssertionError("The browser question was not saved")
    sources = saved["metadata"]["sources"]
    assert len(sources) == 1
    assert sources[0]["page"] == 1 and sources[0]["document_id"] == row["id"]
    assert sources[0]["chunk_id"] == expected["identity"]["chunk_id"]
    result = dict(
        conversation_id=conv["id"],
        sample=row["sample"],
        question=prompt,
        answer=saved["content"],
        sources=sources,
        elapsed_seconds=round(time.monotonic() - start, 3),
    )
    assert result["answer"].rstrip("。.") in body
    result["ui_source"] = replay(result, out / "browser-answer.png")
    emit(out / "checks.jsonl", dict(check="browser_send", status="pass", **result))


def refuse(c, row, out):
    prompt = f"根据 {row['name']} 的‘基础保修’章节第 1 表，月球探测器保修期是多少个月？"
    conv = c.post("/api/conversations", json={"title": prompt})
    conv.raise_for_status()
    sid = conv.json()["id"]
    start = time.monotonic()
    response = c.post(
        "/api/chat/completions", json={"question": prompt, "conversation_id": sid}
    )
    response.raise_for_status()
    (out / "missing-fact.sse").write_text(response.text)
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and line != "data: [DONE]"
    ]
    answers = [e["answer"] for e in events if e.get("type") == "result"]
    rejects = [e for e in events if e.get("type") == "error"]
    report = dict(
        sample=row["sample"],
        question=prompt,
        conversation_id=sid,
        seconds=round(time.monotonic() - start, 3),
        answers=answers,
        errors=rejects,
    )
    passed = len(answers) == 1
    if passed:
        answer = answers[0]["response"]
        passed = any(token in answer for token in ("无法", "未", "没有")) and not any(
            x in answer for x in ("29", "47")
        )
    emit(
        out / "checks.jsonl",
        dict(check="missing_fact", status="pass" if passed else "failed", **report),
    )
    assert passed, "Expected an explicit refusal and no fabricated duration"


def legacy(c, conn, identity, out):
    """Seed an old source shape only in a new synthetic test conversation."""
    answer = "Stored answer with a legacy document source."
    source = {"document": "synthetic-legacy.pdf", "page": 2}
    result = c.post("/api/conversations", json={"title": "E7 legacy sources check"})
    result.raise_for_status()
    sid = result.json()["id"]
    inserted = conn.execute(
        """insert into frontend.messages (id,conversation_id,role,content,metadata)
        select gen_random_uuid(),id,'assistant',%s,%s from frontend.conversations
        where id=%s and user_id=%s""",
        (answer, Jsonb({"sources": [source]}), sid, identity),
    )
    assert inserted.rowcount == 1
    saved = c.get("/api/conversations/" + sid)
    saved.raise_for_status()
    assert saved.json()["messages"][0]["metadata"]["sources"] == [source]
    label = replay(
        dict(conversation_id=sid, answer=answer, sources=[source]), out / "legacy.png"
    )
    emit(
        out / "checks.jsonl",
        dict(
            check="legacy_readback", status="pass", conversation_id=sid, ui_source=label
        ),
    )


def recapture(out, rows, chats):
    """Repeat the UI check without new inference and save targeted screenshots."""
    for row in rows:
        if row["channel"] != "ui":
            continue
        browser("open", BASE + "/settings/documents")
        browser("wait", "--text", row["name"])
        label = json.loads(
            browser(
                "eval", "Array.from(document.querySelectorAll('tr'), x => x.innerText)"
            )
        )
        assert sum(x.startswith(row["name"]) and "Ready" in x for x in label) == 1
        screenshot(out / f"upload-{row['sample']}.png", document_row(row["name"]))
    for record in chats:
        if record["status"] != "pass":
            continue
        label = replay(record, out / f"replay-{record['conversation_id']}.png")
        assert label == record["ui_source"]
    emit(
        out / "checks.jsonl",
        dict(
            check="ui_recapture",
            status="pass",
            ready_rows=2,
            replays=sum(x["status"] == "pass" for x in chats),
        ),
    )


def main():
    env = environment()
    verify(env)
    root = sorted((STATE / "receipts").glob("live-*/uploads.jsonl"))[-1].parent
    rows = [json.loads(x) for x in (root / "uploads.jsonl").read_text().splitlines()]
    chats = [json.loads(x) for x in (root / "chat.jsonl").read_text().splitlines()]
    out = STATE / "receipts" / time.strftime("supplement-%Y%m%d-%H%M%S")
    out.mkdir()
    auth = json.loads((STATE / "runtime.json").read_text())
    failed = False
    with (
        httpx.Client(base_url=BASE, timeout=180, trust_env=False) as c,
        psycopg.connect(
            host="127.0.0.1",
            port=55441,
            dbname="auto_ontology_defa41_test",
            user=env["DEFA41_USER"],
            password=env["DEFA41_PASSWORD"],
            autocommit=True,
        ) as conn,
    ):
        c.post("/api/auth/sign-in/email", json=auth).raise_for_status()
        identity = c.get("/api/auth/get-session").json()["user"]["id"]
        browser_auth(c)
        scan = latest(rows, "ui", "image-only-retention-memo.pdf")
        expected = next(x for x in chats if x["identity"]["document_id"] == scan["id"])
        doc = latest(rows, "ui", "warranty-zh.doc")
        for name, fn, args in (
            ("browser_send", browser_chat, (c, scan, expected, out)),
            ("missing_fact", refuse, (c, doc, out)),
            ("legacy_readback", legacy, (c, conn, identity, out)),
            ("ui_recapture", recapture, (out, rows, chats)),
        ):
            try:
                fn(*args)
            except Exception as exc:
                emit(
                    out / "checks.jsonl",
                    dict(check=name, status="error", error=type(exc).__name__),
                )
                failed = True
    return int(failed)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        with contextlib.suppress(Exception):
            browser("close")
