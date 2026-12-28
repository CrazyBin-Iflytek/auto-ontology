# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Real upload/Chat acceptance against the synthetic, isolated local service."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any

import httpx


def client() -> httpx.Client:
    runtime = json.loads(Path(".defa41/runtime.json").read_text())
    session = httpx.Client(base_url="http://127.0.0.1:33041", timeout=1200)
    response = session.post(
        "/api/auth/sign-in/email",
        json={"email": runtime["email"], "password": runtime["password"]},
    )
    response.raise_for_status()
    Path(".defa41/cookies.json").write_text(
        json.dumps({"data": {"cookies": [
            {"name": cookie.name, "value": cookie.value} for cookie in session.cookies.jar
        ]}})
    )
    return session


def documents(c: httpx.Client) -> list[dict[str, Any]]:
    r = c.get("/api/documents", params={"limit": 100})
    r.raise_for_status()
    return r.json()["data"]


def upload(c: httpx.Client, path: Path, name: str | None = None) -> dict[str, Any]:
    with path.open("rb") as stream:
        r = c.post("/api/documents", files={"file": (name or path.name, stream)})
    assert r.status_code == 202, (r.status_code, r.text)
    return r.json()["data"]


def await_terminal(
    c: httpx.Client, ids: set[str], seconds: int = 1800
) -> list[dict[str, Any]]:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        rows = [d for d in documents(c) if d["id"] in ids]
        if len(rows) == len(ids) and all(
            d["status"] in ("ready", "failed") for d in rows
        ):
            return rows
        time.sleep(2)
    raise TimeoutError("Document acceptance deadline exceeded")


def question(
    c: httpx.Client,
    prompt: str,
    expected: list[str],
    identity: dict[str, Any],
    output: Path,
) -> dict[str, Any]:
    r = c.post("/api/conversations", json={"title": prompt})
    r.raise_for_status()
    conversation = r.json()
    conversation_id = conversation["id"]
    r = c.post(
        "/api/chat/completions",
        json={"question": prompt, "conversation_id": conversation_id},
    )
    output.with_suffix(".sse").write_text(r.text)
    r.raise_for_status()
    events = []
    for line in r.text.splitlines():
        if line.startswith("data: ") and line != "data: [DONE]":
            events.append(json.loads(line[6:]))
    output.with_suffix(".json").write_text(
        json.dumps(
            {"question": prompt, "conversation_id": conversation_id, "events": events},
            ensure_ascii=False,
            indent=2,
        )
    )
    result_events = [e for e in events if e.get("type") == "result"]
    if len(result_events) != 1:
        raise AssertionError(f"Expected one terminal result SSE event, received {events!r}")
    answer = result_events[0].get("answer") or {}
    text = str(answer.get("response") or "")
    assert all(value in text for value in expected), answer
    sources = answer.get("sources")
    assert sources and len(sources) == 1, answer
    assert all(sources[0].get(k) == v for k, v in identity.items()), sources
    replay = c.get("/api/conversations/" + conversation_id)
    replay.raise_for_status()
    saved = replay.json()
    output.with_suffix(".replay.json").write_text(
        json.dumps(saved, ensure_ascii=False, indent=2)
    )
    assert sources[0]["chunk_id"] in json.dumps(saved), saved
    return {"conversation_id": conversation_id, "sources": sources}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["upload", "status", "ask"])
    args = parser.parse_args()
    output = Path(".multica/defa41-e2e")
    output.mkdir(exist_ok=True)
    with client() as c:
        if args.action == "upload":
            added = []
            for name in [
                "orion-warranty-handbook.doc",
                "warranty-zh.doc",
                "warranty-zh.docx",
                "orion-warranty-handbook.docx",
                "orion-return-policy.pdf",
                "retention-cross-page-table.pdf",
                "retention-mixed.pdf",
                "bad.doc",
                "bad.pdf",
                "all-blank.pdf",
                "retention-301-scan.pdf",
            ]:
                added.append(upload(c, Path(".defa41/samples") / name))
            (output / "uploads.json").write_text(
                json.dumps(added, ensure_ascii=False, indent=2)
            )
            print(json.dumps(added, ensure_ascii=False), flush=True)
        elif args.action == "status":
            print(json.dumps(documents(c), ensure_ascii=False, indent=2))
        else:
            docs = documents(c)
            cases = [
                (
                    "image-only-retention-memo.pdf",
                    "What retention code and period are specified in {name}?",
                    ["COPPER-829", "83"],
                    {"page": 1},
                ),
                (
                    "retention-zh-scan.pdf",
                    "根据 {name}，留存代码和期限是多少？",
                    ["COPPER-829", "83"],
                    {"page": 1},
                ),
                (
                    "orion-warranty-handbook.doc",
                    "In {name} Table 1, how many months is the industrial scanner warranty?",
                    ["29"],
                    {"table_index": 1},
                ),
                (
                    "warranty-zh.doc",
                    "根据 {name} 第2表，工业扫描仪延长服务保修期限是多少个月？",
                    ["47"],
                    {"table_index": 2},
                ),
                (
                    "warranty-zh.docx",
                    "根据 {name} 第1表，工业扫描仪保修期限是多少个月？",
                    ["29"],
                    {"table_index": 1},
                ),
                (
                    "orion-return-policy.pdf",
                    "In {name}, how many calendar days is the return period and what is the USD fee?",
                    ["37", "19"],
                    {"page": 2},
                ),
                (
                    "retention-cross-page-table.pdf",
                    "In {name} Table 1, how many months are specified for CONTINUATION-003?",
                    ["47"],
                    {"table_index": 1, "page": 2, "pages": [2, 3]},
                ),
            ]
            report = []
            for name, prompt, expected, identity in cases:
                matches = [d for d in docs if d["name"] == name]
                assert len(matches) == 1, (name, matches)
                doc = matches[0]
                assert doc["status"] == "ready", doc
                for n in range(3):
                    result = question(
                        c,
                        prompt.format(name=name),
                        expected,
                        {"document_id": doc["id"], **identity},
                        output / f"{Path(name).stem}-{Path(name).suffix[1:]}-{n + 1}",
                    )
                    report.append(result)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
            (output / "answers.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2)
            )


if __name__ == "__main__":
    main()
