# SPDX-License-Identifier: Apache-2.0
import pytest

from dev_tools.defa41.e7.audit import check_client, check_history


def test_isolated_client():
    env = dict(
        POSTGRES_HOST="postgres",
        POSTGRES_PORT="5432",
        POSTGRES_DATABASE="auto_ontology_defa41_test",
    )
    check_client(env)
    for key, bad in zip(
        env, ("host.docker.internal", "55441", "auto_ontology"), strict=True
    ):
        with pytest.raises(ValueError):
            check_client({**env, key: bad})


def test_refuse_unsafe_analytics():
    check_history(True, 107)
    check_history(False, 0)
    for count in (None, 1, 107):
        with pytest.raises(ValueError):
            check_history(False, count)


@pytest.mark.parametrize("arguments", (("--help",), ("inspect", "--help")))
def test_runner_help_without_runtime_configuration(tmp_path, arguments):
    """Help must work in an independent checkout before credentials exist."""
    import os
    from pathlib import Path
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if not k.startswith("DEFA41_")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[3])
    result = subprocess.run(
        [sys.executable, "-m", "dev_tools.defa41.e7.run", *arguments],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
    assert "Traceback" not in result.stderr
