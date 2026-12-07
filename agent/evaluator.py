"""Result evaluation layer for RecallX's autonomous agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent.executor import ToolExecutionRecord
from agent.intent import IntentResult


@dataclass
class EvaluationResult:
    """Outcome of evaluating tool execution records against the user's goal."""

    goal_satisfied: bool
    needs_fallback_search: bool = False
    fallback_reason: str = ""
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)


class ResultEvaluator:
    """Evaluates whether executed steps satisfied the user's goal or need fallback."""

    SEARCH_INTENTS = {
        "semantic_search",
        "metadata_search",
        "find_and_summarize",
    }

    def evaluate(
        self,
        intent_result: IntentResult,
        records: list[ToolExecutionRecord],
        context_state: dict[str, Any],
    ) -> EvaluationResult:
        """Inspect tool outputs and determine if goal is met or fallback is warranted."""
        notes: list[str] = []
        matches = context_state.get("matches", [])
        intent = intent_result.intent

        # Check tool failures
        failed_records = [r for r in records if not r.success]
        for fr in failed_records:
            notes.append(f"Step {fr.step_number} ({fr.tool_name}) reported: {fr.error}")

        if intent in self.SEARCH_INTENTS:
            if not matches:
                # If filters (extension/date) or strict keywords returned empty, trigger relaxed semantic fallback
                return EvaluationResult(
                    goal_satisfied=False,
                    needs_fallback_search=True,
                    fallback_reason=(
                        "Initial search found 0 documents; broadening to relaxed semantic search."
                    ),
                    confidence=0.2,
                    notes=notes,
                )

            top_score = float(matches[0].get("score", 0.0))
            if intent == "find_and_summarize":
                summary_ok = bool(context_state.get("summary_result", {}).get("success"))
                if not summary_ok:
                    notes.append("Found document(s), but summary generation failed.")
                    return EvaluationResult(
                        goal_satisfied=False,
                        confidence=round(top_score * 0.6, 2),
                        notes=notes,
                    )
                notes.append(
                    f"Located '{matches[0]['filename']}' ({matches[0]['relevance_pct']}%) and generated summary."
                )
                return EvaluationResult(
                    goal_satisfied=True,
                    confidence=round(top_score, 2),
                    notes=notes,
                )

            notes.append(
                f"Retrieved {len(matches)} matching document(s); top score {matches[0]['relevance_pct']}%."
            )
            return EvaluationResult(
                goal_satisfied=True,
                confidence=round(top_score, 2),
                notes=notes,
            )

        if intent == "summarize_document":
            ok = bool(context_state.get("summary_result", {}).get("success"))
            return EvaluationResult(
                goal_satisfied=ok,
                confidence=0.9 if ok else 0.2,
                notes=notes or (["Document summary generated."] if ok else ["Summary failed."]),
            )

        if intent == "qa_document":
            ok = bool(context_state.get("qa_result", {}).get("success"))
            return EvaluationResult(
                goal_satisfied=ok,
                confidence=0.88 if ok else 0.25,
                notes=notes or (["Answered question from document."] if ok else ["Q&A failed."]),
            )

        if intent == "find_related":
            related = context_state.get("related_docs", [])
            ok = any(r.success for r in records)
            return EvaluationResult(
                goal_satisfied=ok,
                confidence=0.85 if related else 0.5,
                notes=notes or [f"Found {len(related)} related document(s)."],
            )

        # Memory, history, or status intents
        all_ok = all(r.success for r in records) and len(records) > 0
        return EvaluationResult(
            goal_satisfied=all_ok,
            confidence=0.95 if all_ok else 0.3,
            notes=notes or (["Operation completed successfully."] if all_ok else ["Operation incomplete."]),
        )
