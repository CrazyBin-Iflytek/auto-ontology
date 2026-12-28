# SPDX-License-Identifier: Apache-2.0
"""Shared, server-owned evidence identity for retrieval, selection and answering."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

OPTIONAL_FIELDS = ("content_type", "table_index", "section_heading", "pages")
BASE_FIELDS = ("document_id", "chunk_id", "document", "page")


def source_fields(candidate: dict[str, Any]) -> dict[str, Any]:
    """Keep old source fields stable and propagate optional location metadata."""
    return {
        **{key: candidate.get(key) for key in BASE_FIELDS},
        **{
            key: candidate[key]
            for key in OPTIONAL_FIELDS
            if candidate.get(key) is not None
        },
    }


def evidence_context(candidate: dict[str, Any], limit: int | None = None) -> str:
    """Identical location fields in the relevance and answer prompts."""
    return json.dumps(
        {
            **source_fields(candidate),
            "label": candidate.get("label", ""),
            "text": str(candidate.get("text") or "")[:limit],
        },
        ensure_ascii=False,
    )


def passage_metadata(row: dict[str, Any]) -> dict[str, Any]:
    """Only registered, correctly typed metadata may become public provenance."""
    metadata = row.get("source_metadata") or {}
    result = {}
    if row.get("content_type"):
        result["content_type"] = row["content_type"]
    for key in ("table_index", "section_heading"):
        value = metadata.get(key)
        if (key == "table_index" and type(value) is int and value > 0) or (
            key == "section_heading" and isinstance(value, str)
        ):
            result[key] = value
    pages = metadata.get("page_numbers")
    if (
        isinstance(pages, list)
        and pages
        and all(type(p) is int and p > 0 for p in pages)
    ):
        result["pages"] = sorted(set(pages))
    return result


def has_explicit_scope(question: str) -> bool:
    return bool(
        re.search(
            r"\.(?:pdf|docx?|pptx|html|txt)\b|\b[0-9a-f]{8}-[0-9a-f-]{27,}\b|第\s*\d+\s*表|表\s*\d+|\btable\s+\d+",
            question,
            re.I,
        )
    )


@dataclass(frozen=True)
class QuestionScope:
    document_id: str
    table_index: int | None = None
    section_heading: str | None = None

    def accepts(self, candidate: dict[str, Any]) -> bool:
        return (
            candidate.get("document_id") == self.document_id
            and (
                self.table_index is None
                or candidate.get("table_index") == self.table_index
            )
            and (
                self.section_heading is None
                or self.section_heading
                in str(candidate.get("section_heading", "")).split(" / ")
            )
        )


def resolve_scope(question: str, documents: list[dict[str, Any]]) -> QuestionScope:
    """Resolve exact current filename/ID. Ambiguity is an evidence error."""
    # Prefer the longest literal filename at a given location, so a.doc cannot
    # also match the suffix of data.doc. Keep separate occurrences ambiguous.
    spans = [
        (m.start(), m.end(), d)
        for d in documents
        for m in re.finditer(re.escape(d["name"]), question)
    ]
    matched = [
        d
        for start, end, d in spans
        if not any(
            s <= start and e >= end and (s, e) != (start, end) for s, e, _ in spans
        )
    ]
    matched += [
        d
        for d in documents
        if re.search(r"(?<![\w-])" + re.escape(str(d["id"])) + r"(?![\w-])", question)
        and d not in matched
    ]
    matched = list({str(d["id"]): d for d in matched}.values())
    if len(matched) != 1:
        raise ValueError(
            "Document evidence is insufficient. Specify one exact document filename or ID."
        )
    table_matches = re.findall(
        r"第\s*(\d+)\s*表|(?:表|\btable)\s*(\d+)", question, re.I
    )
    indexes = {int(a or b) for a, b in table_matches}
    if len(indexes) > 1:
        raise ValueError(
            "Document evidence is insufficient. Conflicting table numbers."
        )
    sections = re.findall(r"[“‘\"\x27]([^”’\"\x27]+)[”’\"\x27]\s*章节", question)
    sections += re.findall(
        r"\bsection\s+[“‘\"\x27]([^”’\"\x27]+)[”’\"\x27]", question, re.I
    )
    if len(set(sections)) > 1:
        raise ValueError("Document evidence is insufficient. Conflicting sections.")
    return QuestionScope(
        str(matched[0]["id"]),
        next(iter(indexes), None),
        sections[0] if sections else None,
    )
