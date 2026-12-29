# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Real upload/Chat acceptance against the synthetic, isolated local service."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from collections.abc import Iterator
import json
from pathlib import Path
import time
from typing import Any

import httpx


@contextmanager
def client() -> Iterator[httpx.Client]:
    runtime = json.loads(Path(".defa41/runtime.json").read_text())
    with httpx.Client(base_url="http://127.0.0.1:33041", timeout=1200) as session:
        response = session.post(
            "/api/auth/sign-in/email",
            json={"email": runtime["email"], "password": runtime["password"]},
        )
        response.raise_for_status()
        yield session


def documents(c: httpx.Client) -> list[dict[str, Any]]:
    r = c.get("/api/documents", params={"limit": 100})
    r.raise_for_status()
    return r.json()["data"]


def upload(c: httpx.Client, path: Path, name: str | None = None) -> dict[str, Any]:
    with path.open("rb") as stream:
        r = c.post("/api/documents", files={"file": (name or path.name, stream)})
    assert r.status_code == 202, (r.status_code, r.text)
    return r.json()["data"]


UPLOAD_NAMES = [
    "image-only-retention-memo.pdf",
    "retention-zh-scan.pdf",
    "orion-warranty-handbook.doc",
    "warranty-zh.doc",
    "warranty-zh.docx",
    "orion-warranty-handbook.docx",
    "orion-return-policy.pdf",
    "retention-cross-page-table.pdf",
    "retention-mixed.pdf",
]

NEGATIVE_SAMPLES = ["bad.doc", "bad.pdf", "all-blank.pdf", "retention-301-scan.pdf"]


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
        raise AssertionError(
            f"Expected one terminal result SSE event, received {events!r}"
        )
    answer = result_events[0].get("answer") or {}
    text = str(answer.get("response") or "")
    answer_folded = text.casefold()
    assert all(value.casefold() in answer_folded for value in expected), answer
    sources = answer.get("sources")
    assert sources and len(sources) == 1, answer
    assert all(sources[0].get(k) == v for k, v in identity.items()), sources
    replay = c.get("/api/conversations/" + conversation_id)
    replay.raise_for_status()
    saved = replay.json()
    output.with_suffix(".replay.json").write_text(
        json.dumps(saved, ensure_ascii=False, indent=2)
    )
    messages = [m for m in saved["messages"] if m["role"] == "assistant"]
    assert len(messages) == 1 and messages[0]["content"] == text
    assert messages[0]["metadata"]["sources"] == sources
    assert sources[0]["chunk_id"]
    return {"conversation_id": conversation_id, "answer": text, "sources": sources}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["upload", "wait", "status", "ask"])
    parser.add_argument(
        "--negative", action="store_true", help="Use the malformed/over-limit fixtures"
    )
    args = parser.parse_args()
    output = Path(".multica/defa41-e2e")
    if args.negative:
        output = output / "negative"
    output.mkdir(exist_ok=True, parents=True)
    with client() as c:
        if args.action == "upload":
            added = []
            for name in NEGATIVE_SAMPLES if args.negative else UPLOAD_NAMES:
                document = upload(c, Path(".defa41/samples") / name)
                document["source_name"] = name
                added.append(document)
            (output / "uploads.json").write_text(
                json.dumps(added, ensure_ascii=False, indent=2)
            )
            print(json.dumps(added, ensure_ascii=False), flush=True)
        elif args.action == "status":
            print(json.dumps(documents(c), ensure_ascii=False, indent=2))
        elif args.action == "wait":
            uploaded = json.loads((output / "uploads.json").read_text())
            ids = {item["id"] for item in uploaded}
            rows = await_terminal(c, ids)
            summary = [
                {"id": row["id"], "name": row["name"], "status": row["status"]}
                for row in rows
            ]
            (output / "terminal.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2)
            )
            print(json.dumps(summary, ensure_ascii=False), flush=True)
            assert all(
                row["status"] == ("failed" if args.negative else "ready")
                for row in rows
            )
        else:
            docs = documents(c)
            uploaded = json.loads((output / "uploads.json").read_text())
            by_source = {row["source_name"]: row for row in uploaded}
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
                    "根据 {name} 第1表，工业扫描仪保修期限是多少个月？",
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
                upload_row = by_source[name]
                matches = [d for d in docs if d["id"] == upload_row["id"]]
                assert len(matches) == 1, (name, matches)
                doc = matches[0]
                assert doc["status"] == "ready", doc
                for n in range(3):
                    result = question(
                        c,
                        prompt.format(name=doc["name"]),
                        expected,
                        {"document_id": doc["id"], "document": doc["name"], **identity},
                        output
                        / f"{Path(name).stem}-{Path(name).suffix[1:]}-{len(report) + 1}",
                    )
                    report.append(result)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
            (output / "answers.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2)
            )


if __name__ == "__main__":
    main()
