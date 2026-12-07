"""Tool execution engine with live step tracing for RecallX."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from agent.planner import PlanStep
from agent.tool_selector import SelectedToolCall
from indexing.index_manager import IndexManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager
from tools.document_reader import DocumentReaderTool
from tools.document_summarizer import DocumentSummarizerTool
from tools.file_search import FileSearchTool
from tools.semantic_search import SemanticSearchTool


@dataclass
class ToolExecutionRecord:
    """Outcome of executing one tool call."""

    step_number: int
    action: str
    tool_name: str
    success: bool
    output: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    error: str = ""


class ToolExecutor:
    """Executes selected tools safely and merges hybrid search results."""

    def __init__(
        self,
        file_search: FileSearchTool,
        semantic_search: SemanticSearchTool,
        document_reader: DocumentReaderTool,
        document_summarizer: DocumentSummarizerTool,
        memory_manager: MemoryManager,
        search_history: SearchHistoryManager,
        index_manager: IndexManager,
    ) -> None:
        self.file_search = file_search
        self.semantic_search = semantic_search
        self.document_reader = document_reader
        self.document_summarizer = document_summarizer
        self.memory_manager = memory_manager
        self.search_history = search_history
        self.index_manager = index_manager

    @staticmethod
    def merge_search_results(
        semantic_matches: list[dict[str, Any]],
        metadata_matches: list[dict[str, Any]],
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        """Fuse semantic and metadata search results into a ranked, deduplicated list."""
        merged: dict[str, dict[str, Any]] = {}

        for item in semantic_matches:
            path = item["path"]
            merged[path] = dict(item)
            merged[path]["semantic_score"] = item["score"]
            merged[path]["metadata_score"] = 0.0

        for item in metadata_matches:
            path = item["path"]
            if path in merged:
                existing = merged[path]
                existing["metadata_score"] = item["score"]
                blended = min(
                    1.0,
                    round(0.62 * existing["semantic_score"] + 0.45 * item["score"], 4),
                )
                existing["score"] = max(existing["score"], blended)
                existing["relevance_pct"] = round(existing["score"] * 100, 1)
                existing["explanation"] = (
                    f"{existing['explanation']} + {item['explanation']}"
                )
                existing["source"] = "hybrid (semantic + metadata)"
            else:
                entry = dict(item)
                entry["semantic_score"] = 0.0
                entry["metadata_score"] = item["score"]
                merged[path] = entry

        ranked = sorted(merged.values(), key=lambda m: m["score"], reverse=True)
        return ranked[:top_k]

    def execute_step(
        self,
        step: PlanStep,
        selected: SelectedToolCall,
        context_state: dict[str, Any],
        trace_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> ToolExecutionRecord:
        """Execute a single planned tool call and update shared execution context."""
        started = time.perf_counter()
        if trace_callback:
            trace_callback(
                {
                    "stage": "TOOL EXECUTION",
                    "step_number": step.step_number,
                    "tool_name": selected.tool_name,
                    "status": "running",
                    "detail": step.description,
                }
            )

        args = selected.arguments
        try:
            output: dict[str, Any] = {}
            action = step.action

            if action == "hybrid_search":
                sem_res = self.semantic_search.search(
                    query=args.get("query", ""),
                    top_k=args.get("top_k", 8),
                    extension=args.get("extension"),
                )
                meta_res = self.file_search.search(
                    query=args.get("query", ""),
                    extension=args.get("extension"),
                    limit=args.get("top_k", 8),
                )
                combined = self.merge_search_results(
                    sem_res.get("matches", []),
                    meta_res.get("matches", []),
                    top_k=args.get("top_k", 8),
                )
                context_state["matches"] = combined
                output = {
                    "success": True,
                    "matches": combined,
                    "semantic_count": len(sem_res.get("matches", [])),
                    "metadata_count": len(meta_res.get("matches", [])),
                }

            elif action == "metadata_file_search":
                output = self.file_search.search(
                    query=args.get("query", ""),
                    extension=args.get("extension"),
                    limit=args.get("limit", 10),
                )
                context_state["matches"] = output.get("matches", [])

            elif action == "semantic_search":
                output = self.semantic_search.search(
                    query=args.get("query", ""),
                    top_k=args.get("top_k", 8),
                    extension=args.get("extension"),
                )
                existing = context_state.get("matches", [])
                merged = self.merge_search_results(
                    output.get("matches", []),
                    existing,
                    top_k=args.get("top_k", 8),
                )
                context_state["matches"] = merged
                output["merged_count"] = len(merged)

            elif action in ("summarize_top_match", "summarize_specific_file"):
                file_path = args.get("file_path")
                if not file_path:
                    matches = context_state.get("matches", [])
                    if not matches:
                        output = {
                            "success": False,
                            "error": "No matching document was found to summarise.",
                        }
                    else:
                        file_path = matches[0]["path"]
                if file_path:
                    output = self.document_summarizer.summarize(
                        file_path=file_path,
                        focus_query=args.get("focus_query"),
                    )
                    if output.get("success"):
                        context_state["summary_result"] = output

            elif action in ("answer_document_question", "answer_top_match_question"):
                file_path = args.get("file_path")
                if not file_path:
                    matches = context_state.get("matches", [])
                    if matches:
                        file_path = matches[0]["path"]
                if not file_path:
                    output = {
                        "success": False,
                        "error": "No document found to answer the question from.",
                    }
                else:
                    output = self.document_summarizer.answer_question(
                        file_path=file_path,
                        question=args.get("question", ""),
                    )
                    if output.get("success"):
                        context_state["qa_result"] = output

            elif action in ("find_related_documents", "find_related_top_match"):
                file_path = args.get("file_path")
                if not file_path:
                    matches = context_state.get("matches", [])
                    if matches:
                        file_path = matches[0]["path"]
                if not file_path:
                    output = {
                        "success": False,
                        "error": "No reference document available to find related files.",
                    }
                else:
                    output = self.document_reader.find_related_documents(
                        file_path=file_path,
                        top_k=args.get("top_k", 5),
                    )
                    if output.get("success"):
                        context_state["related_docs"] = output.get("related", [])

            elif action == "store_memory":
                mem_content = args.get("content", "").strip()
                if not mem_content:
                    output = {"success": False, "error": "Nothing specified to remember."}
                else:
                    mem_id = self.memory_manager.add_memory(
                        content=mem_content,
                        category="file_note" if args.get("related_file_path") else "fact",
                        related_file_path=args.get("related_file_path", ""),
                        importance=3,
                    )
                    output = {
                        "success": True,
                        "memory_id": mem_id,
                        "content": mem_content,
                    }
                    context_state["stored_memory"] = output

            elif action == "recall_memories":
                query = args.get("query", "")
                mems = self.memory_manager.search_relevant_memories(query, limit=10)
                if not mems:
                    mems = self.memory_manager.list_memories(limit=10)
                output = {"success": True, "memories": mems, "count": len(mems)}
                context_state["recalled_memories"] = mems

            elif action == "analyze_search_history":
                analysis = self.search_history.analyze_history()
                recent = self.search_history.get_recent_history(limit=8)
                output = {"success": True, "analysis": analysis, "recent": recent}
                context_state["history_analysis"] = output

            elif action == "get_index_status":
                stats = self.index_manager.get_index_stats()
                folders = self.index_manager.scanner.list_approved_folders()
                output = {"success": True, "stats": stats, "approved_folders": folders}
                context_state["index_status"] = output

            else:
                output = {"success": False, "error": f"Unknown action: {action}"}

            elapsed = round((time.perf_counter() - started) * 1000, 2)
            ok = bool(output.get("success", True))
            err = output.get("error", "")

            if trace_callback:
                trace_callback(
                    {
                        "stage": "TOOL EXECUTION",
                        "step_number": step.step_number,
                        "tool_name": selected.tool_name,
                        "status": "completed" if ok else "warning",
                        "detail": err or f"Completed in {elapsed} ms",
                        "duration_ms": elapsed,
                    }
                )

            return ToolExecutionRecord(
                step_number=step.step_number,
                action=action,
                tool_name=selected.tool_name,
                success=ok,
                output=output,
                duration_ms=elapsed,
                error=err,
            )

        except Exception as exc:
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            err_msg = f"Tool {selected.tool_name} failed: {exc}"
            if trace_callback:
                trace_callback(
                    {
                        "stage": "TOOL EXECUTION",
                        "step_number": step.step_number,
                        "tool_name": selected.tool_name,
                        "status": "error",
                        "detail": err_msg,
                        "duration_ms": elapsed,
                    }
                )
            return ToolExecutionRecord(
                step_number=step.step_number,
                action=step.action,
                tool_name=selected.tool_name,
                success=False,
                duration_ms=elapsed,
                error=err_msg,
            )
