# SPDX-License-Identifier: Apache-2.0
"""Conservative page coverage using retained cells linked to final output regions.

Coordinates are top-left pixel coordinates on the 144 DPI validation render.
This verifies completeness only. Recognition accuracy is tested independently.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from typing import Any

import numpy as np

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Evidence:
    text: str
    box: Box
    from_ocr: bool
    visible: bool = True


def normalized(text: str) -> str:
    """Normalize layout whitespace and Markdown delimiters, keeping word order."""
    return re.sub(r"[\s|*_`]+", "", unicodedata.normalize("NFKC", text))


def overlaps(a: Box, b: Box) -> bool:
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def exported(page: int, cell: Evidence, rows: list[dict[str, Any]]) -> bool:
    text = normalized(cell.text)
    if not text:
        return False
    for row in rows:
        if row.get("element_type") == "table":
            pages = row.get("page_numbers", [])
        else:
            pages = [row.get("page_number")]
        if page not in pages or text not in normalized(row["text"]):
            continue
        for original, box, content in row.get("_regions", []):
            if (
                original == page
                and overlaps(cell.box, box)
                and text in normalized(content)
            ):
                return True
    return False


def validate_page(
    page: int,
    pixels: np.ndarray,
    cells: list[Evidence],
    rows: list[dict[str, Any]],
    mode: str,
    exceptions: list[Box] | None = None,
) -> None:
    """Reject any required band lacking retained, exported evidence on this page."""
    from scipy import ndimage

    if mode not in {"auto", "force"}:
        raise ValueError("Coverage requires auto or force.")
    mask = pixels < 245
    if mask.ndim != 2:
        raise ValueError(f"OCR_FAILED page {page} region unknown, invalid render.")
    labels, count = ndimage.label(mask)
    sizes = np.bincount(labels.ravel())
    keep = sizes >= 4
    keep[0] = False
    mask = keep[labels]
    height, width = mask.shape
    # Remove long straight rules even when they intersect at table corners.
    # Morphological opening cannot erase a whole table rectangle or paragraph.
    horizontal = ndimage.binary_opening(
        mask, structure=np.ones((1, max(20, int(width * 0.05))), dtype=bool)
    )
    vertical = ndimage.binary_opening(
        mask, structure=np.ones((max(20, int(height * 0.05)), 1), dtype=bool)
    )
    horizontal &= ~ndimage.binary_opening(
        horizontal, structure=np.ones((3, 1), dtype=bool)
    )
    vertical &= ~ndimage.binary_opening(vertical, structure=np.ones((1, 3), dtype=bool))
    mask &= ~(horizontal | vertical)
    covered = np.zeros_like(mask)
    for cell in cells:
        if not cell.visible or (mode == "force" and not cell.from_ocr):
            continue
        if not exported(page, cell, rows):
            continue
        x0, y0, x1, y1 = cell.box
        pad = 2 if not cell.from_ocr else 0
        covered[
            max(0, int(y0) - pad) : min(height, int(np.ceil(y1)) + pad),
            max(0, int(x0) - pad) : min(width, int(np.ceil(x1)) + pad),
        ] = True
    # A layout picture box alone cannot prove that it contains no required
    # text. In particular, a small scanned paragraph can receive this label.
    # Retain ambiguous foreground in the denominator until independent input
    # evidence can establish the SDD's no-required-content-overlap condition.
    # Such graphics may be conservatively rejected, never silently skipped.
    # Horizontal foreground bands keep a surviving title from satisfying body.
    active = np.any(mask, axis=1)
    bands, _ = ndimage.label(active)
    for region, slices in enumerate(ndimage.find_objects(bands), 1):
        if slices is None:
            continue
        y = slices[0]
        required = mask[y]
        ratio = float(np.count_nonzero(required & covered[y])) / np.count_nonzero(
            required
        )
        if ratio < 0.95:
            raise ValueError(
                f"OCR_FAILED page {page} region {region}, coverage {ratio:.1%}. Check the original or OCR configuration."
            )
