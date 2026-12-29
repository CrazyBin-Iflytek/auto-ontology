# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Behavioral checks for bounded, evidence-grounded extraction prompts."""

from __future__ import annotations

from types import SimpleNamespace

from langchain_core.messages import HumanMessage, SystemMessage

from unstructured_ao import extract
from unstructured_ao.windows import Window


def test_attribute_extraction_prompt_keeps_evidence_contract_in_compact_form(
    monkeypatch,
) -> None:
    from auto_ontology.utils import llm_invoke

    monkeypatch.setattr(llm_invoke, "_NON_REASONING_PROVIDER", "ollama")
    captured = []

    def invoke(messages, _schema):
        captured.extend(messages)
        return extract.AttributeExtractionResult(attributes=[])

    monkeypatch.setattr(extract, "safe_invoke_structured_nr", invoke)
    known = [
        SimpleNamespace(
            name="Warranty period", attribute_type="ref", description="Coverage term."
        )
    ]
    extract.extract_window_attributes(
        Window(chunk_ids=["chunk-a"], texts=["The extended warranty lasts 47 months."]),
        "Warranty terms",
        known,
    )

    system, user = captured
    assert isinstance(system, SystemMessage)
    assert isinstance(user, HumanMessage)
    assert len(system.content) <= 1100
    assert "at most 10 words" in system.content
    assert "source_chunks" in system.content and "[1]" in user.content
    assert "verbatim" in system.content.casefold()
    assert "If `evidence` is present" in system.content
    assert "Warranty period" in user.content
    assert "47 months" in user.content


def test_ollama_missing_or_blank_term_fails_semantics(monkeypatch):
    import pytest
    from auto_ontology.utils import llm_invoke

    monkeypatch.setattr(llm_invoke, "_NON_REASONING_PROVIDER", "ollama")
    for result in (
        None,
        extract.TermExtraction(name=" ", description="A description."),
        extract.TermExtraction(name="Policy", description=""),
    ):
        monkeypatch.setattr(extract, "safe_invoke_structured_nr", lambda *args: result)
        with pytest.raises(RuntimeError, match="Term extraction"):
            extract.extract_term("Warranty period is 29 months.")
