# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Opt-in local acceptance faults, installed only by the isolated test server.

No API can enable this factory. A local control file selects faults for new
synthetic uploads. Production app construction never imports this module.
"""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
from typing import Any
import threading
from unittest.mock import patch


def control() -> dict[str, Any]:
    file = Path(os.environ["DEFA41_FAULT_FILE"]).resolve()
    if file.parent != (Path.cwd() / ".defa41").resolve():
        raise RuntimeError("Fault control must be inside the task's private state")
    return json.loads(file.read_text())


def parser_command(
    command: list[str], timeout: float, setting: dict[str, Any]
) -> tuple[list[str], float]:
    """Inject only into explicit synthetic filenames in this test factory."""
    request_file = Path(command[-1])
    request = json.loads(request_file.read_text())
    if not Path(request["source_id"]).name.startswith("fault-"):
        return command, timeout
    fault = setting.get("ocr_fault")
    if setting.get("drawing_hang"):
        fault = {"stage": "drawing_hang"}
        timeout = 45
    if fault:
        request["acceptance_fault"] = fault
        request_file.write_text(json.dumps(request))
        command = [*command[:2], "dev_tools.defa41.fault_parser", str(request_file)]
    return command, timeout


def create_app() -> Any:
    from dev_tools.defa41.run_local import environment, verify

    if (
        os.environ.get("POSTGRES_PORT") != "55441"
        or os.environ.get("POSTGRES_DATABASE") != "auto_ontology_defa41_test"
    ):
        raise RuntimeError(
            "Fault server is restricted to the isolated DEFA-41 database"
        )
    verify(environment())
    from auto_ontology.server.__main__ import create_app as actual_app
    from unstructured_ao import dal, ingest, legacy_doc, parse_worker, vectorstore

    dependency = ingest.missing_dependency
    dependency_lock = threading.Lock()

    def missing(path: str | Path) -> str | None:
        import importlib.util
        import shutil

        setting = control()
        original_spec = importlib.util.find_spec
        original_which = shutil.which
        with dependency_lock:
            with (
                patch(
                    "importlib.util.find_spec",
                    lambda name: (
                        None
                        if name == setting.get("missing_module")
                        else original_spec(name)
                    ),
                ),
                patch(
                    "shutil.which",
                    lambda name: (
                        None
                        if name == "soffice" and setting.get("missing_soffice")
                        else original_which(name)
                    ),
                ),
            ):
                return dependency(path)

    ingest.missing_dependency = missing

    original_options = parse_worker.document_options
    original_run = parse_worker.run_isolated

    def options() -> Any:
        setting = control()
        return replace(
            original_options(),
            ocr_mode=setting.get("ocr_mode", "auto"),
            concurrency=2 if setting.get("drawing_hang") else 1,
        )

    def run(command: list[str], directory: Path, timeout: float) -> None:
        command, timeout = parser_command(command, timeout, control())
        original_run(command, directory, timeout)

    parse_worker.document_options = options
    parse_worker.run_isolated = run
    original_convert = legacy_doc.convert_legacy_doc

    def convert(path: Path, target: Path, timeout: int) -> None:
        limited = control().get("conversion_timeout") and path.name.startswith(
            "fault-convert-"
        )
        original_convert(path, target, 0.05 if limited else timeout)

    legacy_doc.convert_legacy_doc = convert
    original_store = ingest._store_chunks

    def store(conn: Any, document_id: str, name: str, chunks: Any) -> None:
        original_store(conn, document_id, name, chunks)
        if control().get("crash_after_vectors") and name.startswith("fault-crash-"):
            os._exit(77)

    ingest._store_chunks = store
    original_delete = vectorstore.delete_document_vectors

    def delete(conn: Any, document_id: str) -> None:
        if document_id in control().get("cleanup_fail_ids", []):
            raise OSError("Controlled acceptance storage cleanup failure")
        original_delete(conn, document_id)

    vectorstore.delete_document_vectors = delete
    original_semantics = ingest.extract_document_semantics

    def semantics(document_id: str, conn: Any) -> None:
        original_semantics(document_id, conn)
        document = dal.get_document(conn, document_id)
        if (
            control().get("semantic_fail")
            and document
            and document["name"].startswith("fault-semantic-")
        ):
            # The real attribute store has committed before the relational
            # semantic transaction is rolled back by this controlled failure.
            raise RuntimeError("Controlled acceptance failure after semantic vectors")

    ingest.extract_document_semantics = semantics
    return actual_app()
