"""Tests for RecallXAgent intent recognition, planning, tool selection, execution, and evaluation."""

from __future__ import annotations

from pathlib import Path

from agent.brain import RecallXAgent
from ai.gemini_client import GeminiClient
from config.settings import Settings
from indexing.index_manager import IndexManager
from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager


def _setup_agent(tmp_path: Path):
    data_dir = tmp_path / "data"
    vec_dir = data_dir / "vector_index"
    settings = Settings(
        base_dir=tmp_path,
        data_dir=data_dir,
        db_path=data_dir / "recallx.db",
        vector_index_dir=vec_dir,
        faiss_index_path=vec_dir / "recallx.faiss",
        gemini_api_key="",
    )
    settings.ensure_directories()

    docs_dir = tmp_path / "workspace"
    docs_dir.mkdir()
    (docs_dir / "ML_Project_Report.txt").write_text(
        "Machine Learning Project Report.\n"
        "We trained a neural classifier on tabular student performance metrics. "
        "Cross-validation achieved 92.4% accuracy using gradient boosting and feature scaling. "
        "Conclusion: ensemble models outperformed single decision trees significantly.",
        encoding="utf-8",
    )
    (docs_dir / "College_Project_Proposal.md").write_text(
        "# BTAM531 College Project Proposal\n"
        "Building RecallX, an intelligent desktop AI agent using FAISS, SQLite, and Gemini.",
        encoding="utf-8",
    )

    db = DatabaseManager(settings.db_path)
    mem = MemoryManager(db)
    hist = SearchHistoryManager(db)
    idx = IndexManager(settings=settings, db=db)
    idx.scanner.add_approved_folder(docs_dir)
    idx.index_all_approved()

    gemini = GeminiClient(settings)
    agent = RecallXAgent(
        db=db,
        index_manager=idx,
        memory_manager=mem,
        search_history=hist,
        gemini_client=gemini,
    )
    return db, agent, docs_dir


def test_agent_multi_step_find_and_summarize(tmp_path: Path) -> None:
    db, agent, _docs_dir = _setup_agent(tmp_path)

    trace_stages: list[str] = []
    res = agent.process_query(
        "Find my machine learning project report and summarise it.",
        use_gemini=False,
        trace_callback=lambda evt: trace_stages.append(evt.stage),
    )

    assert res.intent == "find_and_summarize"
    assert len(res.matched_files) >= 1
    assert res.matched_files[0]["filename"] == "ML_Project_Report.txt"
    assert res.summary_result.get("success") is True
    assert "ML_Project_Report.txt" in res.final_answer
    assert "INTENT RECOGNITION" in trace_stages
    assert "AGENT PLANNER" in trace_stages
    assert "TOOL SELECTION" in trace_stages
    assert "TOOL EXECUTION" in trace_stages
    assert "RESULT EVALUATION" in trace_stages
    assert "MEMORY UPDATE" in trace_stages
    db.close()


def test_agent_memory_store_recall_and_history(tmp_path: Path) -> None:
    db, agent, _docs_dir = _setup_agent(tmp_path)

    store_res = agent.process_query(
        "Remember that my AI viva presentation is on Monday morning.",
        use_gemini=False,
    )
    assert store_res.intent == "memory_store"
    assert "Monday morning" in store_res.final_answer

    recall_res = agent.process_query(
        "What do you remember about my viva?",
        use_gemini=False,
    )
    assert recall_res.intent == "memory_recall"
    assert "Monday morning" in recall_res.final_answer

    hist_res = agent.process_query(
        "Analyze my recent search history",
        use_gemini=False,
    )
    assert hist_res.intent == "history_analysis"
    assert "Total searches" in hist_res.final_answer

    status_res = agent.process_query(
        "How many files are indexed?",
        use_gemini=False,
    )
    assert status_res.intent == "index_status"
    assert "Indexed files: **2**" in status_res.final_answer
    db.close()


def test_document_reader_and_gemini_graceful_fallback(tmp_path: Path) -> None:
    db, agent, docs_dir = _setup_agent(tmp_path)
    report_path = str(docs_dir / "ML_Project_Report.txt")

    in_doc = agent.document_reader_tool.search_inside_document(
        report_path, "gradient boosting"
    )
    assert in_doc["success"] is True
    assert in_doc["match_count"] >= 1

    related = agent.document_reader_tool.find_related_documents(report_path, top_k=3)
    assert related["success"] is True

    # Verify GeminiClient reports unavailable cleanly without crashing or exposing secrets
    conn_res = agent.gemini.test_connection()
    assert conn_res.success is False
    assert conn_res.offline is True

    # Verify safety: reading outside approved folder is rejected
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")
    denied = agent.document_reader_tool.read_document(str(outside))
    assert denied["success"] is False
    assert "outside user-approved folders" in denied["error"]
    db.close()
