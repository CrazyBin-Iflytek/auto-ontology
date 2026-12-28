# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Approved OCR routing and nonfatal configuration contract."""

import pytest

from unstructured_ao import config, ingest


@pytest.mark.parametrize("mode", ["auto", "force"])
def test_ocr_enabled_routes_all_pdfs_to_docling(monkeypatch, mode):
    monkeypatch.setattr(config, "EXTRACTOR", "auto")
    monkeypatch.setattr(config, "PDF_OCR_MODE", mode, raising=False)
    assert ingest._extractor_for_file("REPORT.PDF") == "docling"


def test_real_legacy_doc_extension_is_accepted(monkeypatch):
    monkeypatch.setattr(config, "EXTRACTOR", "auto")
    assert ".doc" in ingest.supported_extensions()
    assert ingest._extractor_for_file("REPORT.DOC") == "docling"


def test_hosted_ocr_conflict_is_a_capability_error(monkeypatch):
    monkeypatch.setattr(config, "EXTRACTOR", "hosted")
    monkeypatch.setattr(config, "PDF_OCR_MODE", "auto")
    assert "OCR requires" in ingest.missing_dependency("report.pdf")


def test_missing_model_manifest_is_reported_without_loading_models(monkeypatch):
    import importlib.util

    monkeypatch.setattr(config, "EXTRACTOR", "auto")
    monkeypatch.setattr(config, "PDF_OCR_MODE", "auto")
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    monkeypatch.delenv("UNSTRUCTURED_MODEL_MANIFEST", raising=False)
    assert "UNSTRUCTURED_MODEL_MANIFEST" in ingest.missing_dependency("report.pdf")


def test_parse_budget_validation_is_deferred(monkeypatch):
    from unstructured_ao.capabilities import document_options

    monkeypatch.setenv("UNSTRUCTURED_PARSE_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValueError, match="UNSTRUCTURED_PARSE_TIMEOUT_SECONDS"):
        document_options()


def test_manifest_cannot_omit_layout_or_table_model_closure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: __import__("pathlib").Path
) -> None:
    import hashlib
    import json
    from unstructured_ao.capabilities import model_manifest

    path = tmp_path / "rec.onnx"
    path.write_bytes(b"fixture")
    manifest = {
        "version": 1,
        "language": "ch",
        "artifacts_path": ".",
        "rapidocr": {
            "det": "rec.onnx",
            "rec": "rec.onnx",
            "cls": "rec.onnx",
            "keys": None,
            "dictionary": "embedded",
        },
        "files": [
            {
                "path": "rec.onnx",
                "sha256": hashlib.sha256(b"fixture").hexdigest(),
                "source": "https://example.org/synthetic",
                "license": "Apache-2.0",
                "version": "test",
            }
        ],
    }
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest))
    monkeypatch.setenv("UNSTRUCTURED_MODEL_MANIFEST", str(target))
    with pytest.raises(ValueError, match="layout/table"):
        model_manifest()
