"""Task planning component for RecallX's multi-step AI agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent.intent import IntentResult


@dataclass
class PlanStep:
    """Single planned operation in the RecallX agent execution plan."""

    step_number: int
    action: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)


class TaskPlanner:
    """Builds a structured multi-step execution plan from the recognized intent."""

    def create_plan(
        self,
        intent_result: IntentResult,
        selected_file: str | None = None,
    ) -> list[PlanStep]:
        """Generate ordered PlanSteps tailored to the user's objective."""
        intent = intent_result.intent
        query = intent_result.search_query
        entities = intent_result.entities

        if intent == "find_and_summarize":
            return [
                PlanStep(
                    step_number=1,
                    action="hybrid_search",
                    description="Search indexed documents using semantic & metadata matching",
                    parameters={
                        "query": query,
                        "extension": entities.get("extension"),
                        "top_k": 6,
                    },
                ),
                PlanStep(
                    step_number=2,
                    action="summarize_top_match",
                    description="Extract content from top matching document and summarise with AI",
                    parameters={"focus_query": query},
                ),
            ]

        if intent == "summarize_document":
            target = selected_file or entities.get("selected_file", "")
            if target:
                return [
                    PlanStep(
                        step_number=1,
                        action="summarize_specific_file",
                        description="Read selected document and generate AI summary",
                        parameters={"file_path": target, "focus_query": query},
                    )
                ]
            return [
                PlanStep(
                    step_number=1,
                    action="hybrid_search",
                    description="Locate target document before summarising",
                    parameters={"query": query, "top_k": 5},
                ),
                PlanStep(
                    step_number=2,
                    action="summarize_top_match",
                    description="Summarise the best matching document",
                    parameters={"focus_query": query},
                ),
            ]

        if intent == "qa_document":
            target = selected_file or entities.get("selected_file", "")
            if target:
                return [
                    PlanStep(
                        step_number=1,
                        action="answer_document_question",
                        description="Inspect document content and answer user's question",
                        parameters={"file_path": target, "question": query},
                    )
                ]
            return [
                PlanStep(
                    step_number=1,
                    action="hybrid_search",
                    description="Locate relevant document for the question",
                    parameters={"query": query, "top_k": 5},
                ),
                PlanStep(
                    step_number=2,
                    action="answer_top_match_question",
                    description="Answer question using the top matching document",
                    parameters={"question": query},
                ),
            ]

        if intent == "find_related":
            target = selected_file or entities.get("selected_file", "")
            if target:
                return [
                    PlanStep(
                        step_number=1,
                        action="find_related_documents",
                        description="Discover semantically related documents",
                        parameters={"file_path": target, "top_k": 5},
                    )
                ]
            return [
                PlanStep(
                    step_number=1,
                    action="hybrid_search",
                    description="Locate reference document first",
                    parameters={"query": query, "top_k": 5},
                ),
                PlanStep(
                    step_number=2,
                    action="find_related_top_match",
                    description="Find documents semantically related to the top match",
                    parameters={"top_k": 5},
                ),
            ]

        if intent == "metadata_search":
            return [
                PlanStep(
                    step_number=1,
                    action="metadata_file_search",
                    description="Filter indexed files by filename, type, date, and keywords",
                    parameters={
                        "query": query,
                        "extension": entities.get("extension"),
                        "limit": 10,
                    },
                ),
                PlanStep(
                    step_number=2,
                    action="semantic_search",
                    description="Augment results with local semantic similarity ranking",
                    parameters={
                        "query": query,
                        "extension": entities.get("extension"),
                        "top_k": 8,
                    },
                ),
            ]

        if intent == "memory_store":
            return [
                PlanStep(
                    step_number=1,
                    action="store_memory",
                    description="Save user-provided information to persistent SQLite memory",
                    parameters={
                        "content": entities.get("memory_content", query),
                        "related_file_path": selected_file or "",
                    },
                )
            ]

        if intent == "memory_recall":
            return [
                PlanStep(
                    step_number=1,
                    action="recall_memories",
                    description="Retrieve matching personal memories and preferences",
                    parameters={"query": query},
                )
            ]

        if intent == "history_analysis":
            return [
                PlanStep(
                    step_number=1,
                    action="analyze_search_history",
                    description="Inspect and summarize recent search history trends",
                    parameters={},
                )
            ]

        if intent == "index_status":
            return [
                PlanStep(
                    step_number=1,
                    action="get_index_status",
                    description="Gather workspace indexing and approved folder statistics",
                    parameters={},
                )
            ]

        # Default: semantic_search + metadata hybrid
        return [
            PlanStep(
                step_number=1,
                action="hybrid_search",
                description="Run local semantic vector search and keyword matching",
                parameters={
                    "query": query,
                    "extension": entities.get("extension"),
                    "top_k": 8,
                },
            )
        ]
