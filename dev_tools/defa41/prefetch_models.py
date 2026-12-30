# SPDX-License-Identifier: Apache-2.0
"""Prefetch locked Docling/RapidOCR artifacts and write an offline checksum manifest.

Run explicitly during image preparation. Upload and parsing never invoke this tool.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
from typing import Any


def prefetch(root: Path) -> None:
    from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions
    from docling.models.stages.ocr.rapid_ocr_model import (
        RapidOcrModel,
        _backend_to_engine_type,
        _rapidocr_artifacts,
        _resolve_rapidocr,
    )
    from docling.models.stages.table_structure.table_structure_model import (
        TableStructureModel,
    )
    from docling.models.utils.hf_model_download import download_hf_model

    root.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []

    def record(path: Path, source: str, license_name: str, version: str) -> None:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        files.append(
            dict(
                path=str(path.relative_to(root)),
                sha256=digest,
                source=source,
                license=license_name,
                version=version,
            )
        )

    spec = LayoutObjectDetectionOptions().model_spec
    layout = root / spec.repo_id.replace("/", "--")
    download_hf_model(
        repo_id=spec.repo_id, revision=spec.revision, local_dir=layout, progress=True
    )
    table = root / TableStructureModel._model_repo_folder
    TableStructureModel.download_models(local_dir=table, progress=True)
    for directory, source, version, license_name in (
        (
            layout,
            f"https://huggingface.co/{spec.repo_id}",
            str(spec.revision),
            "Apache-2.0",
        ),
        (
            table,
            "https://huggingface.co/docling-project/docling-models",
            "v2.3.0",
            "CDLA-Permissive-2.0",
        ),
    ):
        for path in sorted(directory.rglob("*")):
            if path.is_file() and ".cache" not in path.relative_to(directory).parts:
                record(path, source, license_name, version)

    rapid = root / "rapidocr"
    RapidOcrModel.download_models(
        "onnxruntime", local_dir=rapid, lang="ch", progress=True
    )
    resolved = _resolve_rapidocr("ch", "onnxruntime")
    artifacts = _rapidocr_artifacts(
        rapid,
        _backend_to_engine_type("onnxruntime"),
        resolved.ppocr_version,
        resolved.rapidocr_code,
    )
    models: dict[str, Any] = {}
    for task, artifact in artifacts.items():
        models[task] = str(artifact.model_path.relative_to(root))
        for path, url in artifact.files.items():
            record(path, url, "Apache-2.0", importlib.metadata.version("rapidocr"))
    keys = artifacts["rec"].dict_path
    models["keys"] = str(keys.relative_to(root)) if keys else None
    if keys is None:
        # Locked v6 ONNX stores its character dictionary in model metadata.
        import onnxruntime

        session = onnxruntime.InferenceSession(
            str(artifacts["rec"].model_path), providers=["CPUExecutionProvider"]
        )
        if not session.get_modelmeta().custom_metadata_map.get("character"):
            raise ValueError(
                "The recognition model has no embedded character dictionary."
            )
        models["dictionary"] = "embedded"
    manifest = dict(
        version=1, language="ch", artifacts_path=".", rapidocr=models, files=files
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Verified manifest contains {len(files)} artifacts.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".defa41/models"))
    prefetch(parser.parse_args().output.resolve())


if __name__ == "__main__":
    main()
