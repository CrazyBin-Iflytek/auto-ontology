# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Actual process interruption and committed-vector recovery in the guarded DB."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from dotenv import load_dotenv


def main() -> None:
    load_dotenv(".env")
    from dev_tools.defa41.run_local import environment, verify

    env = environment()
    os.environ.update(env)
    verify(env)
    from auto_ontology.dal.session import get_engine
    from sqlalchemy import text
    from unstructured_ao import config, dal, ingest, vectorstore

    config.EXTRACTOR = "auto"
    config.EXTRACT_ON_UPLOAD = False
    engine = get_engine()
    if len(sys.argv) > 1:
        _, mode, document_id, path = sys.argv
        if mode == "crash":
            original = vectorstore.get_chunk_store

            class CrashAfterCommit:
                def __init__(self, actual: Any) -> None:
                    self.actual = actual

                def add_embeddings(self, **kwargs: Any) -> Any:
                    self.actual.add_embeddings(**kwargs)
                    os._exit(77)

            vectorstore.get_chunk_store = lambda **kwargs: CrashAfterCommit(
                original(**kwargs)
            )
        ingest.run_document_ingest(document_id, path)
        return
    root = Path(".defa41/recovery") / __import__("uuid").uuid4().hex
    root.mkdir(parents=True, exist_ok=True)

    def seed(name: str) -> tuple[str, str]:
        path = (root / name).resolve()
        path.write_text("Synthetic scanner retention is 83 months. COPPER-829.")
        with engine.begin() as c:
            identity = dal.insert_document(
                c, name=name, path=str(path), file_type="txt", status="processing"
            )
        return identity, str(path)

    def snapshot(document_id: str) -> dict[str, Any]:
        with engine.connect() as c:
            document = dal.get_document(c, document_id)
            chunks = dal.get_document_chunks(c, document_id)
            vectors = [
                dict(r)
                for r in c.execute(
                    text(
                        "SELECT langchain_id,content,embedding::text,document_id FROM vdb.unstructured_chunks WHERE document_id=:id ORDER BY langchain_id"
                    ),
                    {"id": document_id},
                ).mappings()
            ]
        return dict(document=document, chunks=chunks, vectors=vectors)

    other, other_path = seed("recovery-other.txt")
    ingest.run_document_ingest(other, other_path)
    before = snapshot(other)
    assert before["document"]["status"] == "ready"
    crashed, path = seed("recovery-crash.txt")
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "dev_tools.defa41.recovery_probe",
            "crash",
            crashed,
            path,
        ]
    )
    assert r.returncode == 77, r.returncode
    interrupted = snapshot(crashed)
    assert interrupted["document"]["status"] == "processing"
    assert interrupted["chunks"] == [] and len(interrupted["vectors"]) == 1, interrupted
    old = interrupted["vectors"][0]["langchain_id"]
    subprocess.run(
        [
            sys.executable,
            "-m",
            "dev_tools.defa41.recovery_probe",
            "resume",
            crashed,
            path,
        ],
        check=True,
    )
    restored = snapshot(crashed)
    assert restored["document"]["status"] == "ready"
    assert len(restored["chunks"]) == len(restored["vectors"]) == 1
    assert restored["chunks"][0]["id"] == str(restored["vectors"][0]["langchain_id"]), (
        restored
    )
    # The UUID is assigned in the relational transaction before vector upload.
    # A crash after vector-store commit but before relational commit therefore
    # reuses the same id after reconciliation deletes the orphan.
    assert all(
        str(v["langchain_id"]) == restored["chunks"][0]["id"]
        for v in restored["vectors"]
    ), restored
    assert len({v["langchain_id"] for v in restored["vectors"]}) == 1, restored
    assert snapshot(other) == before
    # A storage cleanup failure stops work before parsing or embedding.
    broken, broken_path = seed("recovery-cleanup.txt")
    original = vectorstore.delete_document_vectors

    def fail_cleanup(*args: Any, **kwargs: Any) -> None:
        raise OSError("controlled unavailable storage")

    vectorstore.delete_document_vectors = fail_cleanup
    ingest.run_document_ingest(broken, broken_path)
    vectorstore.delete_document_vectors = original
    failed = snapshot(broken)
    assert failed["document"]["status"] == "failed" and failed["document"][
        "error"
    ].startswith("VECTOR_CLEANUP_FAILED")
    assert failed["chunks"] == failed["vectors"] == []
    assert snapshot(other) == before

    def digest(value: Any) -> str:
        return hashlib.sha256(
            json.dumps(value, sort_keys=True, default=str).encode()
        ).hexdigest()

    report = dict(
        crash_exit=77,
        crashed_document=crashed,
        orphan_before=old,
        recovered_chunk=restored["chunks"][0]["id"],
        status="ready",
        cleanup_failure=failed["document"]["error"],
        other_document=other,
        other_unchanged_sha256=digest(before),
        scope="actual process crash and fresh-process pipeline resume, API/UI restart is separate",
    )
    Path(".multica/defa41-recovery-result.json").write_text(
        json.dumps(report, indent=2, default=str)
    )
    print(json.dumps(report, default=str), flush=True)


if __name__ == "__main__":
    main()
