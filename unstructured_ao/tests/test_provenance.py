# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Document/table identity and compatibility at the evidence boundary."""

import pytest
from unstructured_ao.provenance import evidence_context, resolve_scope, source_fields


def test_two_steps_share_document_table_and_chapter_identity():
    candidate = {
        "text": "| 工业扫描仪 | 47 个月 |",
        "document": "warranty-zh.doc",
        "document_id": "doc-1",
        "chunk_id": "table-2",
        "content_type": "table",
        "table_index": 2,
        "section_heading": "延长服务",
        "page": None,
    }
    context = evidence_context(candidate)
    for value in ["doc-1", "table-2", "延长服务", "warranty-zh.doc", "47 个月"]:
        assert value in context
    docs = [
        {"id": "doc-1", "name": "warranty-zh.doc"},
        {"id": "duplicate", "name": "warranty-zh (1).doc"},
    ]
    scope = resolve_scope(
        "根据 warranty-zh.doc 的“延长服务”章节第 2 表，期限是多少？", docs
    )
    assert scope.accepts(candidate)
    assert not scope.accepts({**candidate, "table_index": 1})
    assert not scope.accepts({**candidate, "document_id": "duplicate"})


def test_cross_page_source_preserves_complete_pages():
    assert source_fields(
        {
            "document_id": "d",
            "chunk_id": "c",
            "document": "table.pdf",
            "page": 2,
            "pages": [2, 3],
            "table_index": 1,
            "content_type": "table",
        }
    ) == {
        "document_id": "d",
        "chunk_id": "c",
        "document": "table.pdf",
        "page": 2,
        "pages": [2, 3],
        "table_index": 1,
        "content_type": "table",
    }


def test_duplicate_exact_filename_is_not_guessed():
    with pytest.raises(ValueError, match="evidence"):
        resolve_scope(
            "根据 a.doc 第1表",
            [{"id": "1", "name": "a.doc"}, {"id": "2", "name": "a.doc"}],
        )


def test_filename_suffix_collision_does_not_select_shorter_document() -> None:
    docs = [{"id": "short", "name": "a.doc"}, {"id": "long", "name": "data.doc"}]
    assert resolve_scope("根据 data.doc 第 1 表", docs).document_id == "long"


def test_chinese_table_prefix_is_an_explicit_scope() -> None:
    from unstructured_ao.provenance import has_explicit_scope

    assert has_explicit_scope("表2 的期限？")
    assert (
        resolve_scope("a.doc 表2 的期限？", [{"id": "a", "name": "a.doc"}]).table_index
        == 2
    )
