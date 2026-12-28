# SPDX-License-Identifier: Apache-2.0
"""Bounded parser process with a minimal environment and task-owned scratch space."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

from unstructured_ao.capabilities import document_options

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_limits: dict[int, threading.BoundedSemaphore] = {}


def run_isolated(command: list[str], directory: Path, timeout: float) -> None:
    """Wait to completion, killing and reaping only the worker this task created."""
    allowed = {"PATH", "LANG", "LC_ALL", "SYSTEMROOT", "LD_LIBRARY_PATH"}
    env = {key: value for key, value in os.environ.items() if key in allowed}
    env.update(
        {
            "HOME": str(directory),
            "TMPDIR": str(directory),
            "OMP_NUM_THREADS": "4",
            "MKL_NUM_THREADS": "4",
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "TOKENIZERS_PARALLELISM": "false",
        }
    )
    proc = subprocess.Popen(
        command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        code = proc.wait(timeout=timeout)
    except BaseException as exc:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if isinstance(exc, subprocess.TimeoutExpired):
            raise ValueError(
                "DOCUMENT_PARSE_TIMEOUT. Parser stopped. Increase the parse budget or split the document and retry."
            ) from exc
        raise
    if code != 0:
        raise ValueError(
            "PARSER_PROCESS_FAILED. Parser exited unexpectedly. Check resources and dependency compatibility."
        )


def deny_external_processes(event: str, args: tuple[Any, ...]) -> None:
    """Trusted Python parser dependencies may not start secondary renderers."""
    if event in {
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
        "os.fork",
        "os.forkpty",
        "os.exec",
    }:
        raise ValueError(
            "PARSER_EXTERNAL_PROCESS_DENIED. External rendering is disabled during parsing."
        )


def extract_isolated(file_path: str, client: Any | None = None) -> list[dict[str, Any]]:
    """Convert DOC if needed, parse without secrets, then return validated blocks."""
    options = document_options()
    with _lock:
        limiter = _limits.setdefault(
            options.concurrency, threading.BoundedSemaphore(options.concurrency)
        )
    queued = time.monotonic()
    with limiter, tempfile.TemporaryDirectory(prefix="ao-document-") as name:
        directory = Path(name)
        logger.info("Document parser queue_seconds=%.3f", time.monotonic() - queued)
        path = Path(file_path).resolve()
        parsed = path
        started = time.monotonic()
        if path.suffix.lower() == ".doc":
            from unstructured_ao.legacy_doc import convert_legacy_doc

            parsed = directory / "input.docx"
            convert_legacy_doc(path, parsed, options.convert_timeout)
        logger.info("Document conversion_seconds=%.3f", time.monotonic() - started)
        request = {
            "file": str(parsed),
            "source_id": str(path),
            "directory": str(directory),
            "options": options.__dict__,
            "manifest": os.environ.get("UNSTRUCTURED_MODEL_MANIFEST"),
        }
        request_path = directory / "request.json"
        request_path.write_text(json.dumps(request))
        started = time.monotonic()
        run_isolated(
            [sys.executable, "-m", "unstructured_ao.parse_worker", str(request_path)],
            directory,
            options.parse_timeout,
        )
        payload = json.loads((directory / "result.json").read_text())
        logger.info(
            "Document parse_seconds=%.3f peak_rss_kib=%s",
            time.monotonic() - started,
            payload.get("peak_rss_kib"),
        )
        if "error" in payload:
            raise ValueError(payload["error"])
        rows = payload["rows"]
        # Recheck after deserialization. Temporary regions never enter JSONB.
        if parsed.suffix.lower() == ".pdf" and options.ocr_mode != "off":
            from unstructured_ao.docling_extract import validate_pdf_output

            validate_pdf_output(
                str(parsed), rows, payload["evidence"], options.ocr_mode
            )
        import base64
        from unstructured_ao.docling_extract import _CHART_PROMPT, _MIN_FIGURE_CHARS
        from unstructured_ao.embed_client import get_embed_client

        figures = [row for row in rows if "_figure_crop" in row]
        if figures:
            images = []
            for row in figures:
                crop = directory / row["_figure_crop"]
                if crop.parent != directory or not crop.is_file():
                    raise ValueError("PARSER_PROCESS_FAILED. Invalid figure path.")
                images.append(base64.b64encode(crop.read_bytes()).decode())
            transcripts = (client or get_embed_client()).describe_images(
                _CHART_PROMPT, images
            )
            for row, transcript in zip(figures, transcripts):
                row["text"] = "\n".join(filter(None, (row["text"], transcript.strip())))
        output = []
        for row in rows:
            row.pop("_regions", None)
            if row.pop("_figure_crop", None) is not None:
                if len(row["text"]) < _MIN_FIGURE_CHARS:
                    continue
                if any(
                    other is not row
                    and other["page_number"] == row["page_number"]
                    and row["text"] in other["text"]
                    for other in rows
                ):
                    continue
            output.append(row)
        return output


def main() -> None:
    """Private subprocess protocol. The API never accepts arbitrary commands."""
    import resource
    from unstructured_ao import config

    request = json.loads(Path(sys.argv[1]).read_text())
    settings = request["options"]
    config.PDF_OCR_MODE = settings["ocr_mode"]
    os.environ["UNSTRUCTURED_PDF_MAX_PAGES"] = str(settings["max_pages"])
    os.environ["UNSTRUCTURED_PARSE_TIMEOUT_SECONDS"] = str(settings["parse_timeout"])
    if request.get("manifest"):
        os.environ["UNSTRUCTURED_MODEL_MANIFEST"] = request["manifest"]
    # Import before the audit hook, since scientific libraries may probe CPU
    # capabilities during import. All document reading occurs after the hook.
    from unstructured_ao.docling_extract import extract_local
    import docling.document_converter  # noqa: F401

    sys.addaudithook(deny_external_processes)
    try:
        rows, evidence = extract_local(
            request["file"], request["source_id"], request["directory"]
        )
        payload = {"rows": rows, "evidence": evidence}
    except Exception as exc:
        message = str(exc)
        prefixes = (
            "OCR_FAILED",
            "PDF_PAGE_LIMIT",
            "PDF_PROVENANCE_INVALID",
            "TABLE_EXPORT_FAILED",
            "NO_EXTRACTABLE_CONTENT",
            "PARSER_EXTERNAL_PROCESS_DENIED",
        )
        payload = {
            "error": message
            if message.startswith(prefixes)
            else "PARSER_PROCESS_FAILED. Cannot parse this original with the configured models."
        }
    payload["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (Path(request["directory"]) / "result.json").write_text(json.dumps(payload))


if __name__ == "__main__":
    main()
