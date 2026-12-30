# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Real offline OCR with controlled loss at retained-cell/output boundaries."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any


def main() -> None:
    request = json.loads(Path(sys.argv[1]).read_text())
    fault = request["acceptance_fault"]
    if fault["stage"] in {"no_layout", "empty_engine", "partial_engine"}:
        from docling.models.stages.ocr.rapid_ocr_model import RapidOcrModel
        from unstructured_ao import parse_worker

        stage = fault["stage"]
        original_call = RapidOcrModel.__call__
        original_rects = RapidOcrModel.get_ocr_rects
        lock = threading.Lock()

        def rects(self: Any, page: Any) -> Any:
            if stage == "no_layout" and page.page_no == 4:
                if page.predictions.layout:
                    page.predictions.layout.clusters.clear()
                return []
            return original_rects(self, page)

        def call(self: Any, result: Any, pages: Any) -> Any:
            for page in pages:
                with lock:
                    reader = self.reader

                    def read(*args: Any, **kwargs: Any) -> Any:
                        if stage == "empty_engine":
                            return None
                        output = reader(*args, **kwargs)
                        if output is not None and output.boxes is not None:
                            boxes = output.boxes.copy()
                            boxes[:, :, 0] = (
                                boxes[:, :1, 0]
                                + (boxes[:, :, 0] - boxes[:, :1, 0]) * 0.4
                            )
                            output.boxes = boxes
                        return output

                    if page.page_no == 4 and stage != "no_layout":
                        self.reader = read
                    try:
                        processed = list(original_call(self, result, [page]))
                    finally:
                        self.reader = reader
                yield from processed

        RapidOcrModel.__call__ = call
        RapidOcrModel.get_ocr_rects = rects
        parse_worker.main()
        return
    if fault["stage"] == "drawing_hang":
        from docling.backend.msword_backend import MsWordDocumentBackend
        from unstructured_ao import parse_worker

        def hang(self: Any, element: Any) -> bool:
            # Reached only after the real converted DOCX's DrawingML is read.
            marker = Path(request["directory"]) / "drawing-entered.json"
            marker.write_text(json.dumps({"pid": os.getpid(), "drawingml": True}))
            time.sleep(600)
            return False

        MsWordDocumentBackend._is_chart_drawing = hang
        parse_worker.main()
        return
    page, token, stage = fault["page"], fault["token"], fault["stage"]
    if (
        page not in (1, 4)
        or token not in ("NATIVE-BODY-001", "NATIVE-TITLE-004", "SCAN-BODY-004")
        or stage not in ("retained", "output")
    ):
        raise ValueError("Unsupported synthetic OCR fault")
    from unstructured_ao import docling_extract as parser, parse_worker

    original_converter = parser._converter
    original_rows = parser._page_rows

    def converter(**kwargs: Any) -> Any:
        actual = original_converter(**kwargs)

        class Fault:
            def convert(self, *args: Any, **options: Any) -> Any:
                result = actual.convert(*args, **options)
                if stage == "retained":
                    for p in result.pages:
                        if p.page_no == page:
                            p.cells[:] = [
                                cell for cell in p.cells if token not in cell.text
                            ]
                return result

        return Fault()

    def rows(document: Any, source: str) -> list[dict[str, Any]]:
        result = original_rows(document, source)
        if stage == "output":
            for row in result:
                if row["page_number"] == page:
                    row["text"] = row["text"].replace(token, "")
        return result

    parser._converter = converter
    parser._page_rows = rows
    parse_worker.main()


if __name__ == "__main__":
    main()
