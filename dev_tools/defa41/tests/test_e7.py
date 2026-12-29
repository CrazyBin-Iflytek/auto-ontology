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
