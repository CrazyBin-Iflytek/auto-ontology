# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Process timeout and legacy-file validation at the file/process boundary."""

import sys
from pathlib import Path

import pytest

from unstructured_ao.parse_worker import run_isolated
from unstructured_ao.legacy_doc import validate_legacy_doc


def test_parse_deadline_reaps_the_exact_worker(tmp_path: Path):
    with pytest.raises(ValueError, match="DOCUMENT_PARSE_TIMEOUT"):
        run_isolated(
            [sys.executable, "-c", "import time; time.sleep(20)"], tmp_path, 0.1
        )
    assert list(tmp_path.iterdir()) == []


def test_renamed_docx_is_not_a_legacy_word_file(tmp_path: Path):
    path = tmp_path / "fake.doc"
    path.write_bytes(b"PK\x03\x04not a Word binary")
    with pytest.raises(ValueError, match="LEGACY_DOC_INVALID"):
        validate_legacy_doc(path)


def test_parser_process_cannot_start_a_second_renderer(tmp_path: Path) -> None:

    marker = tmp_path / "unexpected-renderer"
    command = [
        sys.executable,
        "-c",
        "import sys,subprocess; from unstructured_ao.parse_worker import deny_external_processes; "
        "sys.addaudithook(deny_external_processes); "
        f"subprocess.run([sys.executable,'-c',\"open({str(marker)!r},'w').write('bad')\"])",
    ]
    with pytest.raises(ValueError, match="PARSER_PROCESS_FAILED"):
        run_isolated(command, tmp_path, 5)
    assert not marker.exists()


def test_timeout_does_not_interrupt_another_task(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    other = tmp_path / "other"
    other.mkdir()
    healthy = other / "healthy"
    with ThreadPoolExecutor(max_workers=2) as executor:
        good = executor.submit(
            run_isolated,
            [
                sys.executable,
                "-c",
                f"import time; time.sleep(.3); open({str(healthy)!r},'w').write('done')",
            ],
            other,
            5,
        )
        with pytest.raises(ValueError, match="DOCUMENT_PARSE_TIMEOUT"):
            run_isolated(
                [sys.executable, "-c", "import time; time.sleep(10)"], tmp_path, 0.1
            )
        good.result()
    assert healthy.read_text() == "done"
