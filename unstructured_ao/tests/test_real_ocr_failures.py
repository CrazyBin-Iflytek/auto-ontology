# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Real-model counterexamples at the converter/final-output boundaries."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("DEFA41_REAL_MODELS"),
    reason="Opt-in generated samples and verified offline model manifest required",
)


@pytest.mark.parametrize(
    "mode,page,token,stage",
    [
        ("force", 1, "NATIVE-BODY-001", "retained"),
        ("force", 4, "NATIVE-TITLE-004", "retained"),
        ("auto", 4, "SCAN-BODY-004", "retained"),
        ("auto", 4, "SCAN-BODY-004", "output"),
        ("force", 4, "SCAN-BODY-004", "output"),
    ],
)
def test_other_successful_pages_cannot_hide_missing_region(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mode: str,
    page: int,
    token: str,
    stage: str,
) -> None:
    from unstructured_ao import config, docling_extract as parser

    monkeypatch.setattr(config, "PDF_OCR_MODE", mode)
    original = parser._converter

    def converter(**kwargs: Any) -> Any:
        actual = original(**kwargs)

        class Fault:
            def convert(self, *args: Any, **options: Any) -> Any:
                result = actual.convert(*args, **options)
                if stage == "retained":
                    for p in result.pages:
                        if p.page_no == page:
                            p.cells[:] = [c for c in p.cells if token not in c.text]
                return result

        return Fault()

    monkeypatch.setattr(parser, "_converter", converter)
    original_rows = parser._page_rows

    def rows(document: Any, source: str) -> list[dict[str, Any]]:
        output = original_rows(document, source)
        if stage == "output":
            for row in output:
                if row["page_number"] == page:
                    row["text"] = row["text"].replace(token, "")
        return output

    monkeypatch.setattr(parser, "_page_rows", rows)
    with pytest.raises(ValueError, match=rf"OCR_FAILED page {page} region"):
        parser.extract_local(
            ".defa41/samples/retention-mixed.pdf", "retention-mixed.pdf", str(tmp_path)
        )
