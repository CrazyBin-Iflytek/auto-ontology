# SPDX-License-Identifier: Apache-2.0
"""Nonfatal document capability checks and offline model manifests."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from unstructured_ao import config


@dataclass(frozen=True)
class DocumentOptions:
    ocr_mode: str
    language: str
    max_pages: int
    parse_timeout: int
    convert_timeout: int
    concurrency: int


def document_options() -> DocumentOptions:
    """Validate on use, keeping optional configuration failures out of lifespan."""

    def positive(name: str, default: int) -> int:
        try:
            value = int(os.environ.get(name, str(default)))
            if value > 0:
                return value
        except ValueError:
            pass
        raise ValueError(f"{name} must be a positive integer.")

    if config.PDF_OCR_MODE not in {"off", "auto", "force"}:
        raise ValueError("UNSTRUCTURED_PDF_OCR_MODE must be off/auto/force.")
    language = os.environ.get("UNSTRUCTURED_OCR_LANG", "ch")
    if language != "ch":
        raise ValueError(
            "UNSTRUCTURED_OCR_LANG currently supports only ch (Chinese/English)."
        )
    return DocumentOptions(
        config.PDF_OCR_MODE,
        language,
        positive("UNSTRUCTURED_PDF_MAX_PAGES", 300),
        positive("UNSTRUCTURED_PARSE_TIMEOUT_SECONDS", 900),
        positive("UNSTRUCTURED_DOC_CONVERT_TIMEOUT_SECONDS", 120),
        positive("UNSTRUCTURED_PARSE_CONCURRENCY", 1),
    )


def model_manifest() -> dict[str, Any]:
    """Read and verify local artifacts without constructing a model or downloading."""
    name = os.environ.get("UNSTRUCTURED_MODEL_MANIFEST")
    if not name:
        raise ValueError(
            "Set UNSTRUCTURED_MODEL_MANIFEST to a verified local model manifest."
        )
    try:
        path = Path(name).resolve()
        manifest = json.loads(path.read_text())
        if manifest.get("version") != 1 or manifest.get("language") != "ch":
            raise ValueError("Unsupported model manifest version or language.")
        files = manifest["files"]
        if not files:
            raise ValueError("Empty model manifest.")
        for entry in files:
            if not all(
                entry.get(key)
                for key in ("path", "sha256", "source", "license", "version")
            ):
                raise ValueError(
                    "Model manifest requires provenance, license and SHA-256."
                )
            local = (path.parent / entry["path"]).resolve()
            with local.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != entry["sha256"]:
                raise ValueError("Model artifact checksum mismatch.")
        paths = {str((path.parent / entry["path"]).resolve()) for entry in files}
        manifest["artifacts_path"] = str(
            (path.parent / manifest["artifacts_path"]).resolve()
        )
        if not Path(manifest["artifacts_path"]).is_dir():
            raise ValueError("Missing layout/table artifacts directory.")
        required = (
            "docling-project--docling-layout-heron/config.json",
            "docling-project--docling-layout-heron/preprocessor_config.json",
            "docling-project--docling-layout-heron/model.safetensors",
            "docling-project--docling-models/model_artifacts/tableformer/accurate/tm_config.json",
            "docling-project--docling-models/model_artifacts/tableformer/accurate/tableformer_accurate.safetensors",
        )
        for relative in required:
            if (
                str((Path(manifest["artifacts_path"]) / relative).resolve())
                not in paths
            ):
                raise ValueError("Missing checksummed layout/table model closure.")
        for key in ("det", "rec", "cls", "keys"):
            if key == "keys" and manifest["rapidocr"].get(key) is None:
                if manifest["rapidocr"].get("dictionary") != "embedded":
                    raise ValueError(
                        "An embedded recognition dictionary must be declared."
                    )
                continue
            local = str((path.parent / manifest["rapidocr"][key]).resolve())
            if local not in paths:
                raise ValueError("RapidOCR files must be listed with checksums.")
            manifest["rapidocr"][key] = local
        return manifest
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(
            "Invalid or unreadable UNSTRUCTURED_MODEL_MANIFEST or model files."
        ) from exc
