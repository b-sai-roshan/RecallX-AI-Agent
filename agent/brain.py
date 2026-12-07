"""RecallX Agent Brain orchestrating the full perception-plan-act-evaluate-remember loop."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from agent.evaluator import EvaluationResult, ResultEvaluator
from agent.executor import ToolExecutionRecord, ToolExecutor
from agent.intent import IntentRecognizer, IntentResult
from agent.planner import PlanStep, TaskPlanner
from agent.tool_selector import ToolSelector
from ai.gemini_client import GeminiClient
from indexing.index_manager import IndexManager
from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager
from tools.document_reader import DocumentReaderTool
from tools.document_summarizer import DocumentSummarizerTool
from tools.file_search import FileSearchTool
from tools.semantic_search import SemanticSearchTool


@dataclass
class AgentTraceEvent:
    """Single observable step in the Live Agent Activity Panel."""

    stage: str
    status: str
    detail: str
    tool_name: str = ""
    step_number: int = 0
    duration_ms: float = 0.0


@dataclass
class AgentResponse:
    """Complete output returned by RecallXAgent for UI rendering and verification."""

    query: str
    intent: str
    final_answer: str
    matched_files: list[dict[str, Any]] = field(default_factory=list)
    summary_result: dict[str, Any] = field(default_factory=dict)
    qa_result: dict[str, Any] = field(default_factory=dict)
    related_docs: list[dict[str, Any]] = field(default_factory=list)
    memories_used: list[dict[str, Any]] = field(default_factory=list)
    recalled_memories: list[dict[str, Any]] = field(default_factory=list)
    history_analysis: dict[str, Any] = field(default_factory=dict)
    index_status: dict[str, Any] = field(default_factory=dict)
    plan_steps: list[PlanStep] = field(default_factory=list)
    execution_records: list[ToolExecutionRecord] = field(default_factory=list)
    trace_events: list[AgentTraceEvent] = field(default_factory=list)
    evaluation: EvaluationResult | None = None
    used_gemini: bool = False
    execution_time_ms: float = 0.0
    error: str = ""


class RecallXAgent:
    """Main autonomous agent controller coordinating all RecallX subsystems."""

    def __init__(
        self,
        db: DatabaseManager,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
        search_history: SearchHistoryManager,
        gemini_client: GeminiClient,
    ) -> None:
        self.db = db
        self.index_manager = index_manager
        self.memory_manager = memory_manager
        self.search_history = search_history
        self.gemini = gemini_client

        # Tools
        self.file_search_tool = FileSearchTool(db)
        self.semantic_search_tool = SemanticSearchTool(index_manager)
        self.document_reader_tool = DocumentReaderTool(
            db, index_manager, memory_manager
        )
        self.document_summarizer_tool = DocumentSummarizerTool(
            db, self.document_reader_tool, gemini_client
        )

        # Agent pipeline components
        self.intent_recognizer = IntentRecognizer(gemini_client)
        self.planner = TaskPlanner()
        self.tool_selector = ToolSelector()
        self.executor = ToolExecutor(
            file_search=self.file_search_tool,
            semantic_search=self.semantic_search_tool,
            document_reader=self.document_reader_tool,
            document_summarizer=self.document_summarizer_tool,
            memory_manager=memory_manager,
            search_history=search_history,
            index_manager=index_manager,
        )
        self.evaluator = ResultEvaluator()

    def process_query(
        self,
        user_input: str,
        selected_file: str | None = None,
        use_gemini: bool = True,
        trace_callback: Callable[[AgentTraceEvent], None] | None = None,
    ) -> AgentResponse:
        """Run the full 9-stage RecallX agent pipeline for a user request."""
        started = time.perf_counter()
        trace_events: list[AgentTraceEvent] = []

        def emit(
            stage: str,
            status: str,
            detail: str,
            tool_name: str = "",
            step_number: int = 0,
            duration_ms: float = 0.0,
        ) -> None:
            evt = AgentTraceEvent(
                stage=stage,
                status=status,
                detail=detail,
                tool_name=tool_name,
                step_number=step_number,
                duration_ms=duration_ms,
            )
            trace_events.append(evt)
            if trace_callback:
                trace_callback(evt)

        cleaned_query = (user_input or "").strip()
        if not cleaned_query:
            return AgentResponse(
                query="",
                intent="invalid_input",
                final_answer="Please enter a question, search query, or command.",
                error="Empty input.",
            )

        # 1. INPUT PROCESSING
        emit("INPUT PROCESSING", "completed", f"Normalized query: '{cleaned_query}'")
        relevant_memories = self.memory_manager.search_relevant_memories(
            cleaned_query, limit=4
        )

        # 2. INTENT RECOGNITION
        emit("INTENT RECOGNITION", "running", "Analyzing user objective and constraints...")
        intent_res: IntentResult = self.intent_recognizer.recognize(
            cleaned_query, selected_file=selected_file, use_gemini=use_gemini
        )
        emit(
            "INTENT RECOGNITION",
            "completed",
            f"Intent: {intent_res.intent} (confidence {intent_res.confidence:.0%}) — {intent_res.reasoning}",
        )

        # 3. AGENT PLANNER
        plan_steps = self.planner.create_plan(intent_res, selected_file=selected_file)
        emit(
            "AGENT PLANNER",
            "completed",
            f"Planned {len(plan_steps)} step(s): "
            + " -> ".join(s.action for s in plan_steps),
        )

        # 4 & 5. TOOL SELECTION & EXECUTION
        context_state: dict[str, Any] = {}
        records: list[ToolExecutionRecord] = []

        def on_exec_trace(payload: dict[str, Any]) -> None:
            emit(
                stage=payload.get("stage", "TOOL EXECUTION"),
                status=payload.get("status", "running"),
                detail=payload.get("detail", ""),
                tool_name=payload.get("tool_name", ""),
                step_number=int(payload.get("step_number", 0)),
                duration_ms=float(payload.get("duration_ms", 0.0)),
            )

        for step in plan_steps:
            selected_call = self.tool_selector.select_tool(step)
            emit(
                "TOOL SELECTION",
                "completed",
                f"Step {step.step_number}: Selected '{selected_call.tool_name}' ({selected_call.rationale})",
                tool_name=selected_call.tool_name,
                step_number=step.step_number,
            )
            record = self.executor.execute_step(
                step, selected_call, context_state, trace_callback=on_exec_trace
            )
            records.append(record)

        # 6. RESULT EVALUATION (+ adaptive fallback if needed)
        evaluation = self.evaluator.evaluate(intent_res, records, context_state)
        if evaluation.needs_fallback_search:
            emit(
                "RESULT EVALUATION",
                "warning",
                evaluation.fallback_reason,
            )
            # Relax extension/date constraints and run broad semantic search
            fallback_step = PlanStep(
                step_number=len(plan_steps) + 1,
                action="semantic_search",
                description="Broad semantic fallback without strict file/date filters",
                parameters={"query": cleaned_query, "extension": None, "top_k": 8},
            )
            fallback_call = self.tool_selector.select_tool(fallback_step)
            fallback_rec = self.executor.execute_step(
                fallback_step,
                fallback_call,
                context_state,
                trace_callback=on_exec_trace,
            )
            records.append(fallback_rec)
            evaluation = self.evaluator.evaluate(intent_res, records, context_state)

        emit(
            "RESULT EVALUATION",
            "completed" if evaluation.goal_satisfied else "warning",
            " | ".join(evaluation.notes) or "Evaluation complete.",
        )

        # 7. RESPONSE GENERATION
        emit("RESPONSE GENERATION", "running", "Formatting grounded response...")
        final_answer, used_gemini_synthesis = self._build_final_response(
            cleaned_query=cleaned_query,
            intent_res=intent_res,
            context_state=context_state,
            relevant_memories=relevant_memories,
            records=records,
            use_gemini=use_gemini,
        )
        emit(
            "RESPONSE GENERATION",
            "completed",
            "Generated response using Gemini AI."
            if used_gemini_synthesis
            else "Generated deterministic local response.",
        )

        # 8. MEMORY UPDATE
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        matches = context_state.get("matches", [])
        top_path = matches[0]["path"] if matches else (
            context_state.get("summary_result", {}).get("path", "")
        )
        tools_used = list(dict.fromkeys(r.tool_name for r in records))
        self.search_history.record_search(
            query=cleaned_query,
            intent=intent_res.intent,
            tools_used=tools_used,
            result_count=len(matches),
            top_result_path=top_path,
            execution_time_ms=elapsed_ms,
            success=evaluation.goal_satisfied,
        )
        if matches and intent_res.intent in ("find_and_summarize", "semantic_search", "metadata_search"):
            self.memory_manager.record_file_access(matches[0]["path"])

        emit(
            "MEMORY UPDATE",
            "completed",
            f"Recorded search in SQLite history ({elapsed_ms} ms).",
        )

        return AgentResponse(
            query=cleaned_query,
            intent=intent_res.intent,
            final_answer=final_answer,
            matched_files=matches,
            summary_result=context_state.get("summary_result", {}),
            qa_result=context_state.get("qa_result", {}),
            related_docs=context_state.get("related_docs", []),
            memories_used=relevant_memories,
            recalled_memories=context_state.get("recalled_memories", []),
            history_analysis=context_state.get("history_analysis", {}),
            index_status=context_state.get("index_status", {}),
            plan_steps=plan_steps,
            execution_records=records,
            trace_events=trace_events,
            evaluation=evaluation,
            used_gemini=used_gemini_synthesis or intent_res.used_gemini,
            execution_time_ms=elapsed_ms,
        )

    def _build_final_response(
        self,
        cleaned_query: str,
        intent_res: IntentResult,
        context_state: dict[str, Any],
        relevant_memories: list[dict[str, Any]],
        records: list[ToolExecutionRecord],
        use_gemini: bool,
    ) -> tuple[str, bool]:
        intent = intent_res.intent

        # Direct rich outputs that are already complete
        if intent == "memory_store":
            stored = context_state.get("stored_memory", {})
            if stored.get("success"):
                return (
                    f"Saved to personal memory: **\"{stored['content']}\"** (ID #{stored['memory_id']}).",
                    False,
                )
            return ("Could not save memory because no content was provided.", False)

        if intent == "memory_recall":
            mems = context_state.get("recalled_memories", [])
            if not mems:
                return ("No matching entries were found in your personal memory yet.", False)
            lines = [f"Found **{len(mems)}** personal memory record(s):"]
            for m in mems:
                tag_str = f" [Tags: {m['tags']}]" if m.get("tags") else ""
                file_str = f" (File: `{m['related_file_path']}`)" if m.get("related_file_path") else ""
                lines.append(f"- **[{m['category']}]** {m['content']}{tag_str}{file_str}")
            return ("\n".join(lines), False)

        if intent == "history_analysis":
            hist = context_state.get("history_analysis", {})
            analysis = hist.get("analysis", {})
            total = analysis.get("total_searches", 0)
            if total == 0:
                return ("Your search history is currently empty.", False)
            top_kw = ", ".join(f"{k} ({v})" for k, v in analysis.get("top_keywords", [])) or "None"
            top_intents = ", ".join(f"{k} ({v})" for k, v in analysis.get("top_intents", [])) or "None"
            return (
                f"**Search History Summary**\n"
                f"- Total searches: **{total}** (Successful: {analysis.get('successful_searches', 0)})\n"
                f"- Average execution time: **{analysis.get('avg_execution_ms', 0)} ms**\n"
                f"- Top intents: {top_intents}\n"
                f"- Frequent topics/keywords: {top_kw}",
                False,
            )

        if intent == "index_status":
            st = context_state.get("index_status", {})
            stats = st.get("stats", {})
            folders = st.get("approved_folders", [])
            folder_list = "\n".join(f"- `{f['path']}`" for f in folders) or "- No approved folders added yet."
            return (
                f"**RecallX Workspace Index Status**\n"
                f"- Approved folders: **{len(folders)}**\n"
                f"- Indexed files: **{stats.get('total_files', 0)}** "
                f"(Chunks: {stats.get('total_chunks', 0)}, Vectors: {stats.get('total_vectors', 0)})\n"
                f"- Watchdog live monitor: **{'Active' if stats.get('watcher_active') else 'Inactive'}**\n\n"
                f"**Approved Folders:**\n{folder_list}",
                False,
            )

        if intent in ("summarize_document", "find_and_summarize") and context_state.get("summary_result", {}).get("success"):
            sres = context_state["summary_result"]
            return (
                f"**Document Found & Summarised:** `{sres['filename']}`\n"
                f"**Location:** `{sres['path']}`\n\n"
                f"{sres['summary']}",
                sres.get("mode") == "gemini",
            )

        if intent == "qa_document" and context_state.get("qa_result", {}).get("success"):
            qres = context_state["qa_result"]
            return (
                f"**Answer from `{qres['filename']}`** (`{qres['path']}`):\n\n{qres['answer']}",
                qres.get("mode") == "gemini",
            )

        if intent == "find_related":
            related = context_state.get("related_docs", [])
            if not related:
                return ("No strongly related documents were found in the current index.", False)
            lines = [f"Found **{len(related)}** related document(s):"]
            for doc in related:
                lines.append(
                    f"- **{doc['filename']}** ({doc['relevance_pct']}% match) — `{doc['path']}`"
                )
            return ("\n".join(lines), False)

        # Search results formatting (optionally enhanced by Gemini synthesis)
        matches = context_state.get("matches", [])
        if not matches:
            stats = self.index_manager.get_index_stats()
            if stats["total_files"] == 0:
                return (
                    "No documents are currently indexed. Add an approved folder in **My Files** "
                    "or **Home Dashboard** and run indexing first.",
                    False,
                )
            return (
                f"I searched {stats['total_files']} indexed document(s) for \"{cleaned_query}\", "
                "but found no strong matches. Try broader keywords or check that the target folder is indexed.",
                False,
            )

        if use_gemini and self.gemini.is_available():
            summary_lines = [
                f"{idx}. {m['filename']} | Score: {m['relevance_pct']}% | Path: {m['path']} | Snippet: {m['snippet'][:180]}"
                for idx, m in enumerate(matches[:5], start=1)
            ]
            mem_lines = [f"- [{m['category']}] {m['content']}" for m in relevant_memories]
            gem_res = self.gemini.synthesize_response(
                user_query=cleaned_query,
                intent=intent,
                tool_results_summary="\n".join(summary_lines),
                memories_summary="\n".join(mem_lines),
            )
            if gem_res.success:
                return (gem_res.text, True)

        # Deterministic offline fallback grounded strictly in observed search results
        lines = [f"Found **{len(matches)}** matching document(s) for \"{cleaned_query}\":"]
        for idx, m in enumerate(matches[:6], start=1):
            lines.append(
                f"{idx}. **{m['filename']}** ({m['relevance_pct']}% relevance) — `{m['path']}`\n"
                f"   _{m['explanation']}_"
            )
        return ("\n".join(lines), False)
