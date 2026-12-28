# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Recovery against an isolated database, using independent vector commits."""

import os
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text

from unstructured_ao import config, dal
from unstructured_ao.ingest import prepare_document_state


@pytest.fixture
def connection(monkeypatch: pytest.MonkeyPatch) -> Iterator[Connection]:
    if os.environ.get("POSTGRES_DATABASE") != "auto_ontology_defa41_test":
        pytest.skip("Requires the guarded DEFA-41 database")
    from auto_ontology.infra.postgres import get_postgres_connection_string

    engine = create_engine(
        get_postgres_connection_string().replace(
            "postgresql://", "postgresql+psycopg://"
        )
    )
    with engine.connect() as conn:
        transaction = conn.begin()
        monkeypatch.setattr(config, "CHUNK_TABLE", "defa41_recovery_chunks")
        monkeypatch.setattr(config, "ATTRIBUTE_TABLE", "defa41_recovery_attributes")
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS vdb"))
        for table in (config.CHUNK_TABLE, config.ATTRIBUTE_TABLE):
            conn.execute(
                text(
                    f"CREATE TABLE IF NOT EXISTS vdb.{table} (langchain_id text, document_id text)"
                )
            )
        try:
            yield conn
        finally:
            if transaction.is_active:
                transaction.rollback()
    engine.dispose()


def test_processing_without_committed_chunks_removes_only_its_orphans(connection):
    document_id = dal.insert_document(
        connection,
        name="crash.pdf",
        path="/synthetic/" + uuid.uuid4().hex,
        file_type="pdf",
        status="processing",
    )
    connection.execute(
        text(
            "INSERT INTO vdb.defa41_recovery_chunks VALUES (:id,:doc), ('other-vector','other-doc')"
        ),
        {"id": str(uuid.uuid4()), "doc": document_id},
    )
    prepare_document_state(connection, document_id, "processing")
    assert connection.execute(
        text("SELECT langchain_id FROM vdb.defa41_recovery_chunks")
    ).scalars().all() == ["other-vector"]


def test_extracting_preserves_valid_chunks_and_clears_only_attribute_orphans(
    connection,
):
    document_id = dal.insert_document(
        connection,
        name="semantic.pdf",
        path="/synthetic/" + uuid.uuid4().hex,
        file_type="pdf",
        status="extracting",
    )
    chunk = str(uuid.uuid4())
    dal.insert_chunk(
        connection,
        document_id=document_id,
        content="valid",
        content_type="text",
        page_number=1,
        chunk_index=0,
        chunk_id=chunk,
    )
    connection.execute(
        text("INSERT INTO vdb.defa41_recovery_chunks VALUES (:id,:doc)"),
        {"id": chunk, "doc": document_id},
    )
    connection.execute(
        text("INSERT INTO vdb.defa41_recovery_attributes VALUES ('orphan',:doc)"),
        {"doc": document_id},
    )
    prepare_document_state(connection, document_id, "extracting")
    assert connection.execute(
        text("SELECT langchain_id FROM vdb.defa41_recovery_chunks")
    ).scalars().all() == [chunk]
    assert (
        connection.execute(
            text("SELECT count(*) FROM vdb.defa41_recovery_attributes")
        ).scalar()
        == 0
    )


def test_extracting_with_missing_chunk_vector_fails_without_deleting_chunks(connection):
    document_id = dal.insert_document(
        connection,
        name="invalid.pdf",
        path="/synthetic/" + uuid.uuid4().hex,
        file_type="pdf",
        status="extracting",
    )
    dal.insert_chunk(
        connection,
        document_id=document_id,
        content="valid",
        content_type="text",
        page_number=1,
        chunk_index=0,
    )
    with pytest.raises(ValueError, match="INGEST_STATE_INCONSISTENT"):
        prepare_document_state(connection, document_id, "extracting")
    assert len(dal.get_document_chunks(connection, document_id)) == 1
