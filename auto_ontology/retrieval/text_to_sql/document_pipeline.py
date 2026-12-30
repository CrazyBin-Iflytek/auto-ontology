# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Document retrieval before ReAct, isolated from its SQL state and routing."""

from collections.abc import Generator
from typing import TYPE_CHECKING

from auto_ontology.infra.feature_flags import is_unstructured_flow_enabled
from auto_ontology.retrieval.text_to_sql.state import (
    AgentState,
    get_standalone_question,
)
from auto_ontology.retrieval.text_to_sql.base import agent_wrapper

if TYPE_CHECKING:
    from auto_ontology.retrieval.text_to_sql.pipeline import StepEvent


def route_document_relevance(state: AgentState) -> str:
    """Answer from documents only when the sufficiency node selected evidence."""
    if state.get("path_state", {}).get("use_documents"):
        return "documents"
    return "structured"


def route_unstructured_flow(state: AgentState) -> str:
    """Skip every document node when document-aware chat is disabled.

    A caller that asked for calculation or prediction explicitly skips them too.
    Not ``question_type``: the intent agent sets it on every question, and
    ``calculation`` is its default.
    """
    if (
        not state.get("information", True)
        or state.get("calculation_only")
        or state.get("prediction_override") is True
    ):
        return "structured"
    return "documents" if is_unstructured_flow_enabled() else "structured"


def route_document_candidates(state: AgentState) -> str:
    """Skip the relevance LLM when document retrieval produced no excerpts."""
    if state.get("path_state", {}).get("document_candidates"):
        return "judge"
    return "structured"


def try_documents(state: AgentState) -> Generator["StepEvent", None, bool]:
    """Return an answer if the documents suffice. Leave other turns to ReAct."""
    from auto_ontology.retrieval.text_to_sql.agents.document_answer import (
        AnswerFromDocumentsAgent,
        DecideDocumentRelevanceAgent,
        RetrieveDocumentCandidatesAgent,
    )
    from unstructured_ao.provenance import has_explicit_scope

    # Keep document-specific normalizations, evidence, and routing local.
    working = dict(state)
    working["path_state"] = dict(state.get("path_state") or {})
    working["path_state"].pop("final_response", None)
    nodes = []
    if has_explicit_scope(get_standalone_question(state)):
        from auto_ontology.retrieval.text_to_sql.agents.question_intent import (
            QuestionIntentAgent,
        )
        from auto_ontology.retrieval.entity_coverage.agents.question_extraction import (
            QuestionExtractionAgent,
        )

        nodes.extend([QuestionIntentAgent(), QuestionExtractionAgent()])
    nodes.extend(
        [
            RetrieveDocumentCandidatesAgent(),
            DecideDocumentRelevanceAgent(),
            AnswerFromDocumentsAgent(),
        ]
    )
    for node in nodes:
        name = node.agent_name
        yield "start", name, None
        output = agent_wrapper(node)(working)
        working.update(output)
        yield "end", name, output
        if (
            isinstance(node, RetrieveDocumentCandidatesAgent)
            and route_document_candidates(working) != "judge"
        ):
            return False
        if (
            isinstance(node, DecideDocumentRelevanceAgent)
            and route_document_relevance(working) != "documents"
        ):
            return False
    if not working["path_state"].get("final_response"):
        return False
    state.update(working)
    return True
