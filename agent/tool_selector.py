"""Tool selection layer mapping planned steps to safe registered tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent.planner import PlanStep


@dataclass
class SelectedToolCall:
    """Validated tool invocation selected for a PlanStep."""

    step_number: int
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    rationale: str = ""


class ToolSelector:
    """Maps PlanSteps to concrete tools in RecallX's tool registry."""

    ACTION_TO_TOOL = {
        "hybrid_search": (
            "hybrid_search_tool",
            "Combines FAISS semantic search with SQLite metadata/keyword search.",
        ),
        "metadata_file_search": (
            "file_search",
            "Searches file metadata, extensions, dates, and exact text keywords.",
        ),
        "semantic_search": (
            "semantic_search",
            "Queries local SentenceTransformer + FAISS embeddings for meaning-based matches.",
        ),
        "summarize_top_match": (
            "document_summarizer",
            "Reads the highest-ranked match and generates a summary via Gemini.",
        ),
        "summarize_specific_file": (
            "document_summarizer",
            "Reads the selected document and generates a summary via Gemini.",
        ),
        "answer_document_question": (
            "document_qa",
            "Answers the user's question grounded in the selected document.",
        ),
        "answer_top_match_question": (
            "document_qa",
            "Answers the user's question using the top matched document.",
        ),
        "find_related_documents": (
            "related_docs_tool",
            "Finds documents semantically related to the selected file.",
        ),
        "find_related_top_match": (
            "related_docs_tool",
            "Finds documents semantically related to the top search match.",
        ),
        "store_memory": (
            "memory_store_tool",
            "Persists user note or preference in SQLite personal memory.",
        ),
        "recall_memories": (
            "memory_recall_tool",
            "Retrieves stored memories matching the user's query.",
        ),
        "analyze_search_history": (
            "history_analysis_tool",
            "Analyzes recent search history patterns and top queries.",
        ),
        "get_index_status": (
            "index_status_tool",
            "Collects live statistics from SQLite and FAISS index.",
        ),
    }

    def select_tool(self, step: PlanStep) -> SelectedToolCall:
        """Select the appropriate tool and validate parameters for a step."""
        if step.action not in self.ACTION_TO_TOOL:
            raise ValueError(f"Unsupported planned action: {step.action}")

        tool_name, rationale = self.ACTION_TO_TOOL[step.action]
        return SelectedToolCall(
            step_number=step.step_number,
            tool_name=tool_name,
            arguments=dict(step.parameters),
            rationale=rationale,
        )
