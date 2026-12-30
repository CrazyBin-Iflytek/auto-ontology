# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Built-in model defaults, chosen by the API key prefix."""

from __future__ import annotations

import pytest

from auto_ontology.utils import model_config

_PREFIXES = ("DEFAULT_MODELS", "REASONING", "NON_REASONING", "EMBED", "RERANK")
_FIELDS = ("ENDPOINT", "API_KEY", "MODEL")
_LEGACY = ("NVIDIA_API_KEY", "BASE_URL", "MODEL_NAME")


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for prefix in _PREFIXES:
        for field in _FIELDS:
            monkeypatch.delenv(f"{prefix}_{field}", raising=False)
    for name in _LEGACY:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


NVAPI_DEFAULTS = {
    ("REASONING", "MODEL"): "nvidia/nemotron-3.5-lightning-30b-a3b",
    ("REASONING", "ENDPOINT"): "https://integrate.api.nvidia.com/v1",
    ("NON_REASONING", "MODEL"): "nvidia/nemotron-3.5-lightning-30b-a3b",
    ("NON_REASONING", "ENDPOINT"): "https://integrate.api.nvidia.com/v1",
    ("EMBED", "MODEL"): "nvidia/nemotron-3.5-embed-1b",
    ("EMBED", "ENDPOINT"): "https://integrate.api.nvidia.com/v1",
    ("RERANK", "MODEL"): "nvidia/nemotron-3.5-rerank-8b",
    ("RERANK", "ENDPOINT"): (
        "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking"
    ),
}


@pytest.mark.parametrize(("role", "field"), sorted(NVAPI_DEFAULTS))
def test_an_nvapi_key_selects_the_nemotron_3_5_defaults(
    clean_env: pytest.MonkeyPatch, role: str, field: str
) -> None:
    clean_env.setenv("DEFAULT_MODELS_API_KEY", "nvapi-test")

    assert model_config.resolve(role, field) == NVAPI_DEFAULTS[(role, field)]


def test_an_sk_key_keeps_the_inference_api_defaults(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("DEFAULT_MODELS_API_KEY", "sk-test")

    assert model_config.resolve("REASONING", "MODEL") == (
        "azure/anthropic/claude-opus-5-5"
    )
    assert model_config.resolve("NON_REASONING", "MODEL") == (
        "azure/anthropic/claude-opus-5-5"
    )
    assert model_config.resolve("EMBED", "MODEL") == (
        "nvidia/nvidia/nemotron-3.5-embed-1b-nvfp4"
    )


def test_an_explicit_setting_wins_over_the_default(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("DEFAULT_MODELS_API_KEY", "nvapi-test")
    clean_env.setenv("REASONING_MODEL", "nvidia/some-other-model")

    assert model_config.resolve("REASONING", "MODEL") == "nvidia/some-other-model"


@pytest.mark.parametrize(
    ("api_key", "endpoint", "model"),
    [
        (
            "sk-test",
            "https://inference-api.nvidia.com/v1/ocr",
            "nvidia/nvidia/nemotron-page-elements-v3",
        ),
        (
            "nvapi-test",
            "https://ai.api.nvidia.com/v1/cv/nvidia",
            "nemotron-page-elements-v3",
        ),
    ],
)
def test_page_elements_uses_key_specific_defaults(
    monkeypatch: pytest.MonkeyPatch,
    api_key: str,
    endpoint: str,
    model: str,
) -> None:
    prefix = "UNSTRUCTURED_PAGE_ELEMENTS"
    monkeypatch.setenv(f"{prefix}_API_KEY", api_key)
    monkeypatch.delenv(f"{prefix}_ENDPOINT", raising=False)
    monkeypatch.delenv(f"{prefix}_MODEL", raising=False)

    assert (
        model_config.resolve(prefix, "ENDPOINT", use_shared_default=False) == endpoint
    )
    assert model_config.resolve(prefix, "MODEL", use_shared_default=False) == model


@pytest.mark.parametrize(
    ("api_key", "endpoint", "model"),
    [
        (
            "sk-test",
            "https://inference-api.nvidia.com/v1",
            "nvidia/nvidia/nemotron-3-super-120b-long-ctx",
        ),
        (
            "nvapi-test",
            "https://integrate.api.nvidia.com/v1",
            "nvidia/nemotron-3.5-lightning-30b-a3b",
        ),
    ],
)
def test_unstructured_answer_uses_key_specific_defaults(
    monkeypatch: pytest.MonkeyPatch,
    api_key: str,
    endpoint: str,
    model: str,
) -> None:
    prefix = "UNSTRUCTURED"
    for name in (
        f"{prefix}_API_KEY",
        f"{prefix}_ENDPOINT",
        f"{prefix}_MODEL",
        "DEFAULT_MODELS_API_KEY",
        "DEFAULT_MODELS_ENDPOINT",
        "DEFAULT_MODELS_MODEL",
        "BASE_URL",
        "MODEL_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", api_key)

    assert model_config.resolve(prefix, "API_KEY") == api_key
    assert model_config.resolve(prefix, "ENDPOINT") == endpoint
    assert model_config.resolve(prefix, "MODEL") == model


@pytest.mark.parametrize(
    ("api_key", "endpoint", "model"),
    [
        (
            "sk-test",
            "https://inference-api.nvidia.com/v1",
            "aws/anthropic/bedrock-claude-sonnet-5-5",
        ),
        (
            "nvapi-test",
            "https://integrate.api.nvidia.com/v1",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ),
    ],
)
def test_vision_model_ignores_the_shared_text_model(
    monkeypatch: pytest.MonkeyPatch,
    api_key: str,
    endpoint: str,
    model: str,
) -> None:
    prefix = "UNSTRUCTURED_VISION"
    for name in (
        f"{prefix}_API_KEY",
        f"{prefix}_ENDPOINT",
        f"{prefix}_MODEL",
        "DEFAULT_MODELS_API_KEY",
        "DEFAULT_MODELS_ENDPOINT",
        "BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", api_key)
    monkeypatch.setenv("MODEL_NAME", "some/text-only-model")
    monkeypatch.setenv("DEFAULT_MODELS_MODEL", "another/text-only-model")

    assert model_config.resolve(prefix, "ENDPOINT") == endpoint
    assert model_config.resolve(prefix, "MODEL", use_shared_default=False) == model


def test_shared_default_remains_the_normal_precedence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMBED_API_KEY", "sk-test")
    monkeypatch.delenv("EMBED_MODEL", raising=False)
    monkeypatch.setenv("DEFAULT_MODELS_MODEL", "custom/shared-model")

    assert model_config.resolve("EMBED", "MODEL") == "custom/shared-model"
