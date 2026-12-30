# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Docling extraction for the unstructured ingest pipeline.

A drop-in alternative to the retriever's extract stage for
:func:`unstructured_ao.ingest.ingest_file`: same dict shape out (``text``,
``source_id``, ``element_type``, ``page_number``), so everything downstream —
``content_type`` mapping, chunk rows, vector upload — is untouched.

PDF body rows preserve original pages. Tables are independent rows carrying
original page sets and table order. Office text uses heading-delimited sections.
OCR coverage is checked against retained cells linked to these final rows.

Charts need a second pass
-------------------------
Docling finds every chart and reads nothing inside it. Measured against the
retriever on a 20-chart document: identical detection, 26,463 characters of
chart text for the retriever against zero for Docling. The interiors are vector
graphics it leaves as pixels, and the numbers are absent from the page's text
stream entirely.

Docling ships a chart-understanding stage for exactly this, but it only parses
Granite-Vision's output contract (both ``ChartExtractionOutputFormat`` members
are ``granite_vision_*``), so pointing it at any other model yields empty
annotations. Rather than ship an 8GB local model for it, the crop goes to the
same gateway the embeddings already use. On three sample charts that recovered
6/6, 2/3 and the full series of the retriever's values.
"""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Docling item labels that get their own row, and the ``element_type`` to
#: report for each.  Names match the retriever's vocabulary so
#: ``_CONTENT_TYPE_MAP`` in ``ingest`` resolves both extractors' output.
_FIGURE_LABELS: dict[str, str] = {
    "picture": "chart",
    "chart": "chart",
}

#: Asks for the chart's content as flat text.  Deliberately not JSON or CSV:
#: this is embedded and searched, never parsed, and a model that cannot read an
#: axis should drop that series rather than fail a schema.
_CHART_PROMPT = (
    "Transcribe this chart as text for a search index. Include the title, axis "
    "labels, legend entries, every category name, and every data value you can "
    "read. Output plain text only, no commentary and no markdown fences."
)

#: Below this many characters a figure row is treated as not worth embedding.
#: A caption alone ("Figure 1: Classification of care work", 37 characters) adds
#: nothing the page text does not already say.
_MIN_FIGURE_CHARS = 40


def _pipeline_options() -> Any:
    """Docling PDF options tuned for this corpus.

    OCR defaults off. Enabled modes use verified offline RapidOCR ONNX models
    and retain parsed cells for the final-output coverage gate.

    Picture images are on because the chart pass needs the crop; page images are
    off because rows are embedded as text — measured better than ``text_image``
    on this corpus, see ``_embed_params`` in :mod:`unstructured_ao.ingest`.

    The accelerator is pinned to CPU.  Left on ``auto`` it picks MPS on Apple
    silicon, where the layout model dies with "Cannot convert a MPS Tensor to
    float64 dtype" on every page.  CUDA hosts should set
    ``DOCLING_DEVICE=cuda``; this only needs to not be MPS.
    """
    import os

    from docling.datamodel.pipeline_options import (
        AcceleratorDevice,
        AcceleratorOptions,
        PdfPipelineOptions,
    )

    options = PdfPipelineOptions()
    options.accelerator_options = AcceleratorOptions(
        device=AcceleratorDevice(os.environ.get("DOCLING_DEVICE", "cpu"))
    )
    from unstructured_ao.capabilities import document_options, model_manifest
    from docling.datamodel.pipeline_options import OcrMode, RapidOcrOptions

    settings = document_options()
    options.do_ocr = settings.ocr_mode != "off"
    options.generate_parsed_pages = options.do_ocr
    options.document_timeout = settings.parse_timeout
    if options.do_ocr:
        manifest = model_manifest()
        options.artifacts_path = Path(manifest["artifacts_path"])
        models = manifest["rapidocr"]
        options.ocr_options = RapidOcrOptions(
            backend="onnxruntime",
            lang=[settings.language],
            mode=OcrMode.FULL_PAGE
            if settings.ocr_mode == "force"
            else OcrMode.PDF_AWARE_LAYOUT_REGIONS,
            det_model_path=models["det"],
            cls_model_path=models["cls"],
            rec_model_path=models["rec"],
            rec_keys_path=models["keys"],
        )
    options.generate_page_images = False
    options.generate_picture_images = True
    options.images_scale = 2.0
    return options


def _converter(use_pdf: bool = True) -> Any:
    from docling.backend.msword_backend import MsWordDocumentBackend
    from docling.datamodel.backend_options import MsWordBackendOptions
    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import (
        DocumentConverter,
        PdfFormatOption,
        WordFormatOption,
    )

    class RestrictedWordBackend(MsWordDocumentBackend):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            # Locked Docling has DrawingML paths that discover another converter.
            # Mark discovery complete as well as disabling optional chart rendering.
            self.docx_to_pdf_converter = None
            self.docx_to_pdf_converter_init = True

    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=_pipeline_options() if use_pdf else None
            ),
            InputFormat.DOCX: WordFormatOption(
                backend=RestrictedWordBackend,
                backend_options=MsWordBackendOptions(render_chart_images=False),
            ),
        }
    )


def _pixel_box(box: Any, height: float) -> tuple[float, float, float, float]:
    box = box.to_top_left_origin(page_height=height)
    return (box.l * 2, box.t * 2, box.r * 2, box.b * 2)


def _regions(item: Any, document: Any) -> list[tuple[int, tuple[float, ...], str]]:
    text = getattr(item, "text", "") or ""
    provs = getattr(item, "prov", []) or []
    result = []
    for prov in provs:
        if not hasattr(prov, "bbox"):
            continue
        page = document.pages[prov.page_no]
        if len(provs) > 1:
            span = getattr(prov, "charspan", None)
            if not span or not 0 <= span[0] < span[1] <= len(text):
                raise ValueError(
                    "PDF_PROVENANCE_INVALID. Cannot split multi-page body into original spans."
                )
            part = text[span[0] : span[1]]
        else:
            part = text
        result.append((prov.page_no, _pixel_box(prov.bbox, page.size.height), part))
    return result


def _page_of(item: Any) -> int | None:
    """The 1-based page an item sits on, or ``None`` if Docling did not say.

    Page numbers are 1-based in both Docling and the retriever, which is also
    what page-level relevance judgements use, so no adjustment is needed.
    """
    prov = getattr(item, "prov", None)
    return prov[0].page_no if prov else None


def _crop_b64(image: Any) -> str:
    """One figure crop as base64 PNG, ready for the vision call."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def _page_rows(document: Any, source_id: str) -> list[dict[str, Any]]:
    """Text grouped by page or section, depending on available provenance."""
    texts: dict[int, list[str]] = {}
    regions: dict[int, list[Any]] = {}
    unpaged: list[tuple[Any, int]] = []
    seen: set[tuple[Any, ...]] = set()
    items = list(document.iterate_items())
    visited = {id(item) for item, _ in items}
    # Captions and visible furniture may be referenced outside the body tree.
    # Preserve their original page provenance without duplicating body items.
    items.extend(
        (item, 0)
        for item in getattr(document, "texts", [])
        if id(item) not in visited and getattr(item, "prov", None)
    )
    for item, level in items:
        label = getattr(getattr(item, "label", None), "value", None)
        if label in _FIGURE_LABELS or label == "table":
            continue
        text = (getattr(item, "text", "") or "").strip()
        if not text:
            continue
        parts = _regions(item, document)
        if parts:
            for page, box, part in parts:
                key = (page, box, part)
                if key not in seen:
                    seen.add(key)
                    texts.setdefault(page, []).append(part)
                    regions.setdefault(page, []).append((page, box, part))
        else:
            page = _page_of(item)
            if page is None:
                unpaged.append((item, level))
            else:
                texts.setdefault(page, []).append(text)
    rows = []
    for page, lines in sorted(texts.items()):
        row = {
            "text": "\n".join(lines),
            "source_id": source_id,
            "element_type": "text",
            "page_number": page,
        }
        if page in regions:
            row["_regions"] = regions[page]
        rows.append(row)
    if unpaged:
        rows.extend(_section_rows(unpaged, source_id))
    return rows


def _section_rows(items: list[tuple[Any, int]], source_id: str) -> list[dict[str, Any]]:
    """One row per heading-delimited section, with ancestor headings included.

    A section longer than :data:`MAX_CHUNK_CHARS` becomes several rows, each
    carrying the same headings so it still says where it came from.
    """
    from unstructured_ao.text_extract import MAX_CHUNK_CHARS, split_text

    rows: list[dict[str, Any]] = []
    headings: dict[int, str] = {}
    body: list[str] = []

    def flush() -> None:
        if not body:
            return
        prefix = "\n".join(headings[level] for level in sorted(headings))
        # At most half a row, keeping the end: the deepest heading names the
        # section, and the body keeps room to say something.
        prefix = prefix[-(MAX_CHUNK_CHARS // 2) :].lstrip()
        budget = MAX_CHUNK_CHARS - len(prefix) - 1
        for piece in split_text("\n".join(body), budget):
            rows.append(
                {
                    "text": f"{prefix}\n{piece}" if prefix else piece,
                    "source_id": source_id,
                    "element_type": "text",
                    "page_number": None,
                }
            )
        body.clear()

    for item, level in items:
        text = (getattr(item, "text", "") or "").strip()
        label = getattr(getattr(item, "label", None), "value", None)
        if label in {"title", "section_header"}:
            flush()
            headings = {
                heading_level: heading
                for heading_level, heading in headings.items()
                if heading_level < level
            }
            headings[level] = text
        else:
            body.append(text)

    flush()
    if not rows and headings:
        prefix = "\n".join(headings[k] for k in sorted(headings))
        rows.append(
            {
                "text": prefix,
                "source_id": source_id,
                "element_type": "text",
                "page_number": None,
            }
        )
    return rows


def _table_rows(document: Any, source_id: str) -> list[dict[str, Any]]:
    """One markdown row per table, never split.

    Markdown rather than the cell grid because that is what the retriever
    emitted and what the embedder was measured on.  A long table stays one row;
    the embedder's length limit decides any truncation.
    """
    rows = []
    headings: dict[int, str] = {}
    sections: dict[int, str] = {}
    for item, level in document.iterate_items():
        label = getattr(getattr(item, "label", None), "value", None)
        if label in {"title", "section_header"}:
            headings = {
                depth: name for depth, name in headings.items() if depth < level
            }
            headings[level] = item.text
        if label == "table":
            sections[id(item)] = " / ".join(headings[k] for k in sorted(headings))
    for index, table in enumerate(getattr(document, "tables", []), 1):
        try:
            text = table.export_to_markdown(document).strip()
            if not text:
                raise ValueError("Empty table export.")
        except Exception as exc:
            raise ValueError(
                "TABLE_EXPORT_FAILED. Could not export a required table."
            ) from exc
        pages = sorted({p.page_no for p in getattr(table, "prov", [])})
        row = {
            "text": text,
            "source_id": source_id,
            "element_type": "table",
            "page_number": pages[0] if pages else None,
            "page_numbers": pages,
            "table_index": index,
            "section_heading": sections.get(id(table), ""),
        }
        regions = []
        for prov in getattr(table, "prov", []):
            if hasattr(prov, "bbox"):
                box = _pixel_box(prov.bbox, document.pages[prov.page_no].size.height)
                # Refined to exported cell text below for OCR PDFs.
                regions.append((prov.page_no, box, text))
        if regions:
            row["_regions"] = regions
        rows.append(row)
    return rows


def _figure_rows(document: Any, source_id: str, client: Any) -> list[dict[str, Any]]:
    """One row per figure: its caption plus whatever the VLM reads in it.

    Every crop is collected before any is sent, so the vision calls go out
    together: they are latency-bound, and eight in flight measured 5.4x faster
    than one at a time on identical output.
    """
    pending: list[tuple[Any, str, str]] = []
    for picture in getattr(document, "pictures", []):
        label = getattr(getattr(picture, "label", None), "value", None)
        element_type = _FIGURE_LABELS.get(label or "picture", "chart")
        try:
            caption = (picture.caption_text(document) or "").strip()
        except Exception:
            caption = ""
        image = picture.get_image(document)
        if image is None:
            continue
        pending.append((picture, element_type, caption))

    crops = [_crop_b64(picture.get_image(document)) for picture, _, _ in pending]
    transcripts = client.describe_images(_CHART_PROMPT, crops)

    rows = []
    for (picture, element_type, caption), transcript in zip(pending, transcripts):
        text = "\n".join(part for part in (caption, transcript.strip()) if part).strip()
        if len(text) < _MIN_FIGURE_CHARS:
            continue
        rows.append(
            {
                "text": text,
                "source_id": source_id,
                "element_type": element_type,
                "page_number": _page_of(picture),
            }
        )
    return rows


def _merge_continued_tables(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join explicitly numbered continuations with identical exported headers.

    Adjacent pages and a repeated header alone cannot establish table identity.
    Require explicit Table N / Table N (continued) input text on the two pages,
    and exactly one candidate table on each page. Ambiguity preserves the rows.
    """
    import copy
    import re

    output = copy.deepcopy(rows)
    tables = [r for r in output if r["element_type"] == "table"]
    body = {
        page: "\n".join(
            r["text"]
            for r in output
            if r["element_type"] == "text" and r["page_number"] == page
        )
        for page in {r["page_number"] for r in output}
    }
    removed: set[int] = set()
    for current in tables:
        page = current["page_number"]
        if not isinstance(page, int):
            continue
        continuation = re.findall(
            r"\bTable\s+(\d+)\s*\(continued\)", body.get(page, ""), re.I
        )
        if len(continuation) != 1:
            continue
        previous = [
            r
            for r in tables
            if id(r) not in removed and max(r.get("page_numbers") or [0]) == page - 1
        ]
        on_page = [r for r in tables if page in r.get("page_numbers", [])]
        if len(previous) != 1 or len(on_page) != 1:
            continue
        target = previous[0]
        origin = target["page_number"]
        marker = re.findall(r"\bTable\s+(\d+)(?!\d)", body.get(origin, ""), re.I)
        first, second = target["text"].splitlines(), current["text"].splitlines()

        def header(lines: list[str]) -> list[str]:
            return (
                [cell.strip() for cell in lines[0].strip("|").split("|")]
                if len(lines) >= 2
                else []
            )

        if (
            marker != continuation
            or not header(first)
            or header(first) != header(second)
        ):
            continue
        target["text"] += "\n" + "\n".join(second[2:])
        target["page_numbers"] = sorted(
            set(target["page_numbers"] + current["page_numbers"])
        )
        target.setdefault("_regions", []).extend(current.get("_regions", []))
        removed.add(id(current))
    output = [r for r in output if id(r) not in removed]
    for index, row in enumerate((r for r in output if r["element_type"] == "table"), 1):
        row["table_index"] = index
    return output


def _pdf_page_count(file_path: str) -> int:
    from contextlib import closing
    import pypdfium2 as pdfium
    from unstructured_ao.capabilities import document_options
    from unstructured_ao.hosted_extract import _PDFIUM_LOCK

    with _PDFIUM_LOCK, closing(pdfium.PdfDocument(file_path)) as pdf:
        count = len(pdf)
    if count > document_options().max_pages:
        raise ValueError(
            "PDF_PAGE_LIMIT. Split the document or increase UNSTRUCTURED_PDF_MAX_PAGES."
        )
    return count


def validate_pdf_output(
    file_path: str, rows: list[dict[str, Any]], evidence: dict[str, Any], mode: str
) -> None:
    from contextlib import closing
    import numpy as np
    import pypdfium2 as pdfium
    from unstructured_ao.ocr_coverage import Evidence, validate_page
    from unstructured_ao.hosted_extract import _PDFIUM_LOCK

    with _PDFIUM_LOCK, closing(pdfium.PdfDocument(file_path)) as pdf:
        for number in range(1, len(pdf) + 1):
            with closing(pdf[number - 1]) as page:
                bitmap = page.render(scale=2)
                try:
                    pixels = np.array(bitmap.to_pil().convert("L"))
                finally:
                    bitmap.close()
            data = evidence.get(str(number))
            if data is None:
                raise ValueError(
                    f"OCR_FAILED page {number} region unknown, missing retained cells."
                )
            cells = [Evidence(**cell) for cell in data["cells"]]
            validate_page(number, pixels, cells, rows, mode, data.get("exceptions"))


def extract_local(
    file_path: str, source_id: str, directory: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Worker-only parse. No hosted calls and no credentials cross this boundary."""
    import gc
    from unstructured_ao.capabilities import document_options

    settings = document_options()
    pdf = Path(file_path).suffix.lower() == ".pdf"
    count = _pdf_page_count(file_path) if pdf else None
    converter = _converter(use_pdf=pdf)
    rows: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {}
    # Docling retains rendered pages and OCR cells in each ConversionResult.
    # Bound that lifetime for long PDFs while preserving original page numbers.
    ranges = (
        [(start, min(start + 63, count)) for start in range(1, count + 1, 64)]
        if count
        else [None]
    )
    for page_range in ranges:
        converted = converter.convert(
            file_path, **({"page_range": page_range} if page_range else {})
        )
        batch_rows, batch_evidence = _converted_rows(
            converted, source_id, directory, pdf, count
        )
        rows.extend(batch_rows)
        evidence.update(batch_evidence)
        del converted
        gc.collect()
    rows = _merge_continued_tables(rows)
    rows.sort(key=lambda row: row["page_number"] or 0)
    if pdf and settings.ocr_mode != "off":
        validate_pdf_output(file_path, rows, evidence, settings.ocr_mode)
    if not any(row["text"].strip() for row in rows):
        raise ValueError(
            "NO_EXTRACTABLE_CONTENT. This document contains no readable content."
        )
    return rows, evidence


def _converted_rows(
    converted: Any, source_id: str, directory: str, pdf: bool, count: int | None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from dataclasses import asdict
    from unstructured_ao.capabilities import document_options
    from unstructured_ao.ocr_coverage import Evidence, overlaps, normalized

    settings = document_options()
    status = str(getattr(converted.status, "value", converted.status))
    if status != "success":
        raise ValueError("PARSER_PROCESS_FAILED. Incomplete document conversion.")
    document = converted.document
    rows = _page_rows(document, source_id) + _table_rows(document, source_id)
    evidence: dict[str, Any] = {}
    for page in converted.pages if pdf and settings.ocr_mode != "off" else []:
        cells = []
        for cell in page.cells:
            box = _pixel_box(cell.to_bounding_box(), page.size.height)
            visible = getattr(cell, "rendering_mode", 0) not in {3, 7}
            cells.append(Evidence(cell.text, box, cell.from_ocr, visible))
        evidence[str(page.page_no)] = {
            "cells": [asdict(c) for c in cells],
            "exceptions": [],
        }
        # Associate table cells with the original page and retained parser cell.
        for row, table in zip(
            [r for r in rows if r["element_type"] == "table"], document.tables
        ):
            if page.page_no not in row["page_numbers"]:
                continue
            table_boxes = [
                box
                for original, box, _ in row.get("_regions", [])
                if original == page.page_no
            ]
            entries = []
            for cell in cells:
                if not any(overlaps(cell.box, box) for box in table_boxes):
                    continue
                matches = [
                    tc
                    for tc in table.data.table_cells
                    if normalized(cell.text)
                    and normalized(cell.text) in normalized(tc.text)
                ]
                if len(matches) == 1:
                    entries.append((page.page_no, cell.box, matches[0].text))
            row["_regions"] = [
                r for r in row.get("_regions", []) if r[0] != page.page_no
            ] + entries
    for number, picture in enumerate(getattr(document, "pictures", [])):
        provs = getattr(picture, "prov", [])
        if pdf and any(
            p.bbox.area()
            >= document.pages[p.page_no].size.width
            * document.pages[p.page_no].size.height
            * 0.8
            for p in provs
        ):
            continue
        image = picture.get_image(document)
        if image is None:
            continue
        crop = f"figure-{_page_of(picture)}-{number}.png"
        image.save(Path(directory) / crop, format="PNG")
        rows.append(
            {
                "text": picture.caption_text(document) or "",
                "source_id": source_id,
                "element_type": "chart",
                "page_number": _page_of(picture),
                "_figure_crop": crop,
            }
        )
        for prov in provs:
            if str(prov.page_no) in evidence:
                evidence[str(prov.page_no)]["exceptions"].append(
                    _pixel_box(prov.bbox, document.pages[prov.page_no].size.height)
                )
    rows = _merge_continued_tables(rows)
    rows.sort(key=lambda row: row["page_number"] or 0)
    if pdf:
        for row in rows:
            page = row["page_number"]
            if not isinstance(page, int) or not 1 <= page <= count:
                raise ValueError(
                    "PDF_PROVENANCE_INVALID. Original PDF page unavailable."
                )
    for row in rows:
        row.update(
            provenance_version=1,
            extractor="docling",
            original_filename=Path(source_id).name,
        )
        if pdf:
            row["ocr_mode"] = settings.ocr_mode
        else:
            row["page_number"] = None
            row.pop("page_numbers", None)
    return rows, evidence


def extract_chunks(file_path: str, client: Any | None = None) -> list[dict[str, Any]]:
    """Parse in a bounded child. Figure requests stay in the credentialed parent."""
    from unstructured_ao.parse_worker import extract_isolated

    # The worker owns crop lifetime, so figure enhancement is completed there by
    # the parent callback before its temporary directory is released.
    return extract_isolated(file_path, client=client)
