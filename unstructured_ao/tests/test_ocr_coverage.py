# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Final-output coverage, using synthetic page pixels and parser boundary data."""

import numpy as np
import pytest

from unstructured_ao.ocr_coverage import Evidence, validate_page


def test_force_does_not_exempt_native_body_when_other_pages_succeeded():
    pixels = np.full((100, 100), 255, dtype=np.uint8)
    pixels[20:30, 10:60] = 0
    rows = [{"text": "other page", "page_number": 3, "element_type": "text"}]
    with pytest.raises(ValueError, match=r"OCR_FAILED.*page 1.*region"):
        validate_page(
            1, pixels, [Evidence("body", (10, 20, 60, 30), False)], rows, "force"
        )


def test_force_mixed_page_body_cannot_cover_lost_native_title():
    pixels = np.full((100, 100), 255, dtype=np.uint8)
    pixels[10:20, 10:40] = 0
    pixels[50:60, 10:80] = 0
    rows = [{"text": "body", "page_number": 4, "element_type": "text"}]
    cells = [
        Evidence("title", (10, 10, 40, 20), False),
        Evidence("body", (10, 50, 80, 60), True),
    ]
    with pytest.raises(ValueError, match=r"OCR_FAILED.*page 4.*region"):
        validate_page(4, pixels, cells, rows, "force")


@pytest.mark.parametrize("mode", ["auto", "force"])
def test_recognized_text_removed_from_final_blocks_does_not_count(mode):
    pixels = np.full((100, 100), 255, dtype=np.uint8)
    pixels[20:30, 10:60] = 0
    with pytest.raises(ValueError, match="OCR_FAILED"):
        validate_page(4, pixels, [Evidence("lost", (10, 20, 60, 30), True)], [], mode)


@pytest.mark.parametrize("mode,ocr", [("auto", False), ("auto", True), ("force", True)])
def test_exported_same_page_text_covers_required_content(mode, ocr):
    pixels = np.full((100, 100), 255, dtype=np.uint8)
    pixels[20:30, 10:60] = 0
    rows = [
        {
            "text": "body",
            "page_number": 1,
            "element_type": "text",
            "_regions": [(1, (10, 20, 60, 30), "body")],
        }
    ]
    validate_page(1, pixels, [Evidence("body", (10, 20, 60, 30), ocr)], rows, mode)
    validate_page(2, np.full((100, 100), 255, dtype=np.uint8), [], rows, mode)


def test_picture_box_cannot_exempt_missing_required_body_band() -> None:
    pixels = np.full((100, 100), 255, dtype=np.uint8)
    pixels[20:30, 10:60] = 0
    with pytest.raises(ValueError, match="OCR_FAILED"):
        validate_page(1, pixels, [], [], "force", [(5, 15, 70, 35)])


def test_connected_table_rules_do_not_count_as_required_text() -> None:
    pixels = np.full((200, 300), 255, dtype=np.uint8)
    pixels[30, 20:280] = 0
    pixels[150, 20:280] = 0
    pixels[30:151, 20] = 0
    pixels[30:151, 279] = 0
    pixels[60:70, 50:80] = 0
    cell = Evidence("table text", (48, 58, 82, 72), True)
    rows = [
        dict(
            element_type="table",
            text="table text",
            page_numbers=[2],
            _regions=[(2, (48, 58, 82, 72), "table text")],
        )
    ]
    validate_page(2, pixels, [cell], rows, "force")
    import pytest

    with pytest.raises(ValueError, match="OCR_FAILED page 2"):
        validate_page(2, pixels, [], [], "force")
