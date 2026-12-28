# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Row building from a converted document, without Docling or an endpoint.

The functions under test take the converted document as an argument and read it
through duck typing, so a handful of stand-ins exercise them without the
``unstructured`` extra installed, without torch, and without a model download.
What is left untested here is Docling's own conversion, which no unit test can
stand in for.
"""

from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

from unstructured_ao.docling_extract import (
    _MIN_FIGURE_CHARS,
    _figure_rows,
    _page_rows,
    _table_rows,
)


@dataclass
class FakeLabel:
    value: str


@dataclass
class FakeProv:
    page_no: int


@dataclass
class FakeItem:
    text: str = ""
    label_value: str = "text"
    page: int | None = 1
    level: int = 1

    @property
    def label(self) -> FakeLabel:
        return FakeLabel(self.label_value)

    @property
    def prov(self) -> list[FakeProv]:
        return [FakeProv(self.page)] if self.page is not None else []


@dataclass
class FakePicture(FakeItem):
    caption: str = ""
    image: Any = object()

    def caption_text(self, _doc: Any) -> str:
        return self.caption

    def get_image(self, _doc: Any) -> Any:
        return self.image


@dataclass
class FakeTable(FakeItem):
    markdown: str = ""

    def export_to_markdown(self, _doc: Any) -> str:
        return self.markdown


@dataclass
class FakeDoc:
    items: list[Any] = field(default_factory=list)
    tables: list[Any] = field(default_factory=list)
    pictures: list[Any] = field(default_factory=list)

    def iterate_items(self):
        return ((item, item.level) for item in self.items)


class FakeClient:
    """Stands in for the gateway; records what it was asked to read.

    ``fail`` returns empty strings rather than raising, which is what the real
    ``describe_images`` does — it swallows a per-crop failure so one unreadable
    figure cannot cost the document its other rows.
    """

    def __init__(self, reply: str = "", fail: bool = False) -> None:
        self.reply = reply
        self.fail = fail
        self.calls = 0

    def describe_images(self, _prompt: str, images_b64: list[str]) -> list[str]:
        self.calls += len(images_b64)
        return ["" if self.fail else self.reply for _ in images_b64]


class FakeImage:
    def save(self, buffer: Any, format: str) -> None:  # noqa: A002 - PIL's name
        buffer.write(b"png-bytes")


def test_page_rows_group_text_by_page_in_order() -> None:
    doc = FakeDoc(
        items=[
            FakeItem("Heading", "section_header", 1),
            FakeItem("Body of page one.", "text", 1),
            FakeItem("Page two.", "text", 2),
        ]
    )
    rows = _page_rows(doc, "/corpus/a.pdf")
    assert [row["page_number"] for row in rows] == [1, 2]
    assert rows[0]["text"] == "Heading\nBody of page one."
    assert rows[0]["element_type"] == "text"
    assert rows[0]["source_id"] == "/corpus/a.pdf"


def test_page_rows_exclude_figures_and_tables() -> None:
    """They get their own rows; counting them twice would double the text."""
    doc = FakeDoc(
        items=[
            FakeItem("Prose.", "text", 1),
            FakeItem("A table leaked through", "table", 1),
            FakeItem("A picture leaked through", "picture", 1),
        ]
    )
    assert _page_rows(doc, "x")[0]["text"] == "Prose."


def test_page_rows_keep_unpaged_document_text() -> None:
    doc = FakeDoc(
        items=[
            FakeItem("Heading", "section_header", None),
            FakeItem("Floating.", "text", None),
        ]
    )
    assert _page_rows(doc, "x") == [
        {
            "text": "Heading\nFloating.",
            "source_id": "x",
            "element_type": "text",
            "page_number": None,
        }
    ]


def test_page_rows_split_unpaged_text_by_section_with_heading_context() -> None:
    doc = FakeDoc(
        items=[
            FakeItem("Handbook", "title", None, 1),
            FakeItem("Overview", "section_header", None, 2),
            FakeItem("Overview body.", "text", None, 3),
            FakeItem("Returns", "section_header", None, 2),
            FakeItem("Return policy", "section_header", None, 3),
            FakeItem("Thirty days.", "text", None, 4),
        ]
    )

    rows = _page_rows(doc, "x")

    assert [row["text"] for row in rows] == [
        "Handbook\nOverview\nOverview body.",
        "Handbook\nReturns\nReturn policy\nThirty days.",
    ]


def test_a_long_section_is_split_and_each_piece_keeps_its_headings() -> None:
    from unstructured_ao.text_extract import MAX_CHUNK_CHARS

    paragraph = "word " * (MAX_CHUNK_CHARS // 10)
    doc = FakeDoc(
        items=[
            FakeItem("Handbook", "title", None, 1),
            *[FakeItem(paragraph, "text", None, 2) for _ in range(5)],
        ]
    )

    rows = _page_rows(doc, "x")

    assert len(rows) > 1
    assert all(len(row["text"]) <= MAX_CHUNK_CHARS for row in rows)
    assert all(row["text"].startswith("Handbook\n") for row in rows)


def test_an_oversized_heading_prefix_still_fits_the_row_limit() -> None:
    from unstructured_ao.text_extract import MAX_CHUNK_CHARS

    doc = FakeDoc(
        items=[
            FakeItem("H" * MAX_CHUNK_CHARS, "title", None, 1),
            FakeItem("Deepest heading", "section_header", None, 2),
            FakeItem("word " * (MAX_CHUNK_CHARS // 4), "text", None, 3),
        ]
    )

    rows = _page_rows(doc, "x")

    assert rows
    assert all(len(row["text"]) <= MAX_CHUNK_CHARS for row in rows)
    assert all("Deepest heading\n" in row["text"] for row in rows)


def test_table_rows_use_markdown() -> None:
    doc = FakeDoc(tables=[FakeTable(markdown="| a | b |\n| - | - |", page=4)])
    rows = _table_rows(doc, "x")
    assert rows == [
        {
            "text": "| a | b |\n| - | - |",
            "source_id": "x",
            "element_type": "table",
            "page_number": 4,
            "page_numbers": [4],
            "table_index": 1,
            "section_heading": "",
        }
    ]


def test_table_rows_reject_a_failed_export() -> None:
    class Broken(FakeTable):
        def export_to_markdown(self, _doc: Any) -> str:
            raise RuntimeError("malformed grid")

    doc = FakeDoc(tables=[Broken(page=1), FakeTable(markdown="| ok |", page=2)])
    import pytest

    with pytest.raises(ValueError, match="TABLE_EXPORT_FAILED"):
        _table_rows(doc, "x")


def test_figure_rows_join_caption_and_transcript() -> None:
    doc = FakeDoc(
        pictures=[FakePicture(caption="Figure 3: wages", image=FakeImage(), page=7)]
    )
    client = FakeClient(reply="Bar chart. DE 41. FR 38. IT 29.")
    rows = _figure_rows(doc, "x", client)
    assert rows[0]["text"] == "Figure 3: wages\nBar chart. DE 41. FR 38. IT 29."
    assert rows[0]["element_type"] == "chart"
    assert client.calls == 1


def test_figure_rows_drop_caption_only_figures() -> None:
    """A bare caption adds nothing the page text does not already carry."""
    doc = FakeDoc(pictures=[FakePicture(caption="Figure 1", image=FakeImage())])
    assert _figure_rows(doc, "x", FakeClient(reply="")) == []


def test_figure_rows_survive_a_gateway_failure() -> None:
    """One unreadable figure must not cost the document its other rows."""
    long_caption = "Figure 2: employment by sector, by country, 2019-2024"
    assert len(long_caption) >= _MIN_FIGURE_CHARS
    doc = FakeDoc(pictures=[FakePicture(caption=long_caption, image=FakeImage())])
    rows = _figure_rows(doc, "x", FakeClient(fail=True))
    assert rows[0]["text"] == long_caption


def test_figure_rows_skip_pictures_with_no_crop() -> None:
    doc = FakeDoc(pictures=[FakePicture(caption="Figure 4: a chart", image=None)])
    client = FakeClient(reply="never asked")
    assert _figure_rows(doc, "x", client) == []
    assert client.calls == 0


def test_table_carries_order_heading_and_original_pages() -> None:
    doc = FakeDoc(items=[FakeItem("Coverage", "section_header", None)])
    doc.tables = [
        FakeTable(
            label_value="table",
            page=2,
            markdown="| Device | Months |\n| Industrial | 29 |",
        )
    ]
    doc.items += doc.tables
    row = _table_rows(doc, "/corpus/warranty.pdf")[0]
    assert row["table_index"] == 1
    assert row["page_numbers"] == [2]
    assert row["section_heading"] == "Coverage"


def test_table_export_failure_rejects_the_document() -> None:
    import pytest

    class BrokenTable(FakeTable):
        def export_to_markdown(self, _doc: Any) -> str:
            raise RuntimeError("invalid table")

    with pytest.raises(ValueError, match="TABLE_EXPORT_FAILED"):
        _table_rows(FakeDoc(tables=[BrokenTable()]), "x")


def test_pdfium_handles_are_closed_with_locked_version(tmp_path: Path) -> None:
    from reportlab.pdfgen import canvas
    from unstructured_ao.docling_extract import _pdf_page_count, validate_pdf_output

    path = tmp_path / "blank.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.showPage()
    pdf.save()
    assert _pdf_page_count(str(path)) == 1
    validate_pdf_output(str(path), [], {"1": {"cells": []}}, "force")


def test_explicit_continuation_combines_one_table_and_original_regions() -> None:
    from unstructured_ao.docling_extract import _merge_continued_tables

    def body(page: int, text: str) -> dict[str, Any]:
        return dict(element_type="text", page_number=page, text=text)

    def table(page: int, value: str, index: int) -> dict[str, Any]:
        return dict(
            element_type="table",
            page_number=page,
            page_numbers=[page],
            table_index=index,
            text="| Device | Months |\n|---|---|\n" + value,
            _regions=[(page, (10, 10, 50, 50), value)],
        )

    rows = [
        body(2, "Table 1: Retention"),
        table(2, "| FIRST | 29 |", 1),
        body(3, "Table 1 (continued)"),
        table(3, "| LAST | 47 |", 2),
    ]
    merged = _merge_continued_tables(rows)
    tables = [r for r in merged if r["element_type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["page_number"] == 2 and tables[0]["page_numbers"] == [2, 3]
    assert tables[0]["table_index"] == 1
    assert "| LAST | 47 |" in tables[0]["text"]
    assert len(tables[0]["_regions"]) == 2
    # Similar headers alone never imply continuation.
    rows[2]["text"] = "An unrelated table"
    assert (
        len([r for r in _merge_continued_tables(rows) if r["element_type"] == "table"])
        == 2
    )


def test_caption_outside_body_tree_is_retained_once() -> None:
    doc = FakeDoc(items=[FakeItem("Body", page=2)])
    doc.texts = [doc.items[0], FakeItem("Table 1: Retention", "caption", page=2)]
    rows = _page_rows(doc, "captions.pdf")
    assert rows[0]["text"] == "Body\nTable 1: Retention"


def test_continuation_header_ignores_markdown_padding() -> None:
    from unstructured_ao.docling_extract import _merge_continued_tables

    rows = [
        dict(element_type="text", page_number=2, text="Table 1: Retention"),
        dict(element_type="text", page_number=3, text="Table 1 (continued)"),
        dict(
            element_type="table",
            page_number=2,
            page_numbers=[2],
            text="| Device   | Months |\n|---------|-------|\n| FIRST | 29 |",
        ),
        dict(
            element_type="table",
            page_number=3,
            page_numbers=[3],
            text="| Device |   Months |\n|------|------:|\n| LAST | 47 |",
        ),
    ]
    tables = [r for r in _merge_continued_tables(rows) if r["element_type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["page_numbers"] == [2, 3]


def test_long_pdf_conversion_is_bounded_and_keeps_original_ranges(
    monkeypatch: Any, tmp_path: Path
) -> None:
    from unstructured_ao import docling_extract as parser
    from types import SimpleNamespace

    requested = []

    class Converter:
        def convert(self, path: str, *, page_range: tuple[int, int]) -> Any:
            requested.append(page_range)
            return SimpleNamespace(first=page_range[0])

    monkeypatch.setattr(parser, "_pdf_page_count", lambda _: 130)
    monkeypatch.setattr(parser, "_converter", lambda **_: Converter())
    monkeypatch.setattr(
        parser,
        "_converted_rows",
        lambda result, *args: (
            [dict(text="body", page_number=result.first, element_type="text")],
            {},
        ),
    )
    monkeypatch.setattr(parser, "validate_pdf_output", lambda *args: None)
    rows, _ = parser.extract_local("large.pdf", "large.pdf", str(tmp_path))
    assert requested == [(1, 64), (65, 128), (129, 130)]
    assert [r["page_number"] for r in rows] == [1, 65, 129]
