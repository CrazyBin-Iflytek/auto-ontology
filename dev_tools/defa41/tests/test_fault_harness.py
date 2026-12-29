# SPDX-License-Identifier: Apache-2.0
"""Guard the test-only fault command boundary without invoking a parser."""

import json
from pathlib import Path

import pytest

from dev_tools.defa41.fault_backend import control, parser_command


def test_control_rejects_file_outside_private_task_state(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEFA41_FAULT_FILE", str(tmp_path / "foreign.json"))
    with pytest.raises(RuntimeError, match="private state"):
        control()


@pytest.mark.parametrize(
    "name,changed", [("fault-case.pdf", True), ("regular.pdf", False)]
)
def test_fault_commands_only_apply_to_explicit_synthetic_names(
    tmp_path: Path, name, changed
):
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"source_id": name}))
    original = ["python", "-m", "unstructured_ao.parse_worker", str(request)]
    command, timeout = parser_command(original, 900, {"ocr_fault": {"stage": "output"}})
    assert (command != original) == changed
    assert timeout == 900
    assert ("acceptance_fault" in json.loads(request.read_text())) == changed
    if changed:
        assert command == [
            "python",
            "-m",
            "dev_tools.defa41.fault_parser",
            str(request),
        ]


def test_drawing_hang_uses_bounded_test_timeout(tmp_path: Path):
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"source_id": "fault-graphics.doc"}))
    _, timeout = parser_command(
        ["python", "-m", "parser", str(request)], 900, {"drawing_hang": True}
    )
    assert timeout == 45
    assert json.loads(request.read_text())["acceptance_fault"] == {
        "stage": "drawing_hang"
    }


@pytest.mark.parametrize(
    "port,database", [("5432", "auto_ontology_defa41_test"), ("55441", "production")]
)
def test_factory_refuses_unscoped_database_before_app_import(
    monkeypatch, port, database
):
    from dev_tools.defa41.fault_backend import create_app

    monkeypatch.setenv("POSTGRES_PORT", port)
    monkeypatch.setenv("POSTGRES_DATABASE", database)
    with pytest.raises(RuntimeError, match="isolated DEFA-41 database"):
        create_app()
