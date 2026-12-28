# SPDX-License-Identifier: Apache-2.0
"""Validate Word 97 input and reuse Docling's isolated LibreOffice helper."""

from __future__ import annotations

from pathlib import Path
import subprocess


def validate_legacy_doc(path: Path) -> None:
    """Require CFB magic and the WordDocument stream, never execute a macro."""
    with path.open("rb") as stream:
        magic = stream.read(8)
    if magic != bytes.fromhex("d0cf11e0a1b11ae1"):
        raise ValueError("LEGACY_DOC_INVALID. Save as a genuine Word 97–2003 document.")
    import olefile

    try:
        with olefile.OleFileIO(str(path)) as document:
            if not document.exists("WordDocument"):
                raise ValueError("Missing WordDocument stream.")
    except (OSError, ValueError, IOError) as exc:
        raise ValueError(
            "LEGACY_DOC_INVALID. The binary Word file is corrupt or unsupported."
        ) from exc


def convert_legacy_doc(path: Path, target: Path, timeout: int) -> None:
    """Only this pre-parse step is allowed to create a LibreOffice process."""
    validate_legacy_doc(path)
    from docling.backend.docx.drawingml.utils import convert_to_modern_format

    try:
        output = convert_to_modern_format(path, "doc", "docx", timeout_s=timeout)
        content = output.getvalue()
        if not content.startswith(b"PK"):
            raise ValueError("Invalid converted DOCX.")
        target.write_bytes(content)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(
            "DOC_CONVERSION_TIMEOUT. Check the original or increase the conversion budget and retry."
        ) from exc
    except Exception as exc:
        raise ValueError(
            "DOC_CONVERSION_FAILED. Save a repaired Word document and upload it again."
        ) from exc
