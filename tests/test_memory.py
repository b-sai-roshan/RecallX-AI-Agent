"""Tests for SQLite DatabaseManager, MemoryManager, and SearchHistoryManager."""

from __future__ import annotations

from pathlib import Path

from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager


def test_memory_crud_and_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "recallx_test.db"
    db = DatabaseManager(db_file)
    mem = MemoryManager(db)

    mem_id = mem.add_memory(
        content="BTAM531 AI project report is due on 7 December 2026.",
        category="fact",
        key="Deadline",
        tags="btam531, ai, deadline",
        importance=5,
    )
    assert mem_id > 0

    mem.set_preference("theme", "dark")
    assert mem.get_preference("theme") == "dark"

    updated = mem.update_memory(mem_id, tags="btam531, ai, cia3")
    assert updated is True
    db.close()

    # Re-open database to verify persistence across restarts
    db2 = DatabaseManager(db_file)
    mem2 = MemoryManager(db2)
    records = mem2.list_memories(search_text="BTAM531")
    assert len(records) == 1
    assert "cia3" in records[0]["tags"]
    assert mem2.get_preference("theme") == "dark"

    assert mem2.delete_memory(mem_id) is True
    assert mem2.list_memories() == []
    db2.close()


def test_search_history_logging_and_analytics(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "history_test.db")
    history = SearchHistoryManager(db)

    history.record_search(
        query="Find my notes about artificial intelligence",
        intent="semantic_search",
        tools_used=["hybrid_search_tool"],
        result_count=3,
        top_result_path="/docs/ai_notes.pdf",
        execution_time_ms=42.5,
        success=True,
    )
    history.record_search(
        query="Find the PDF about machine learning",
        intent="metadata_search",
        tools_used=["file_search", "semantic_search"],
        result_count=2,
        top_result_path="/docs/ml_paper.pdf",
        execution_time_ms=35.0,
        success=True,
    )

    recent = history.get_recent_history(limit=5)
    assert len(recent) == 2

    analysis = history.analyze_history()
    assert analysis["total_searches"] == 2
    assert analysis["successful_searches"] == 2
    assert analysis["avg_execution_ms"] > 0

    cleared = history.clear_history()
    assert cleared == 2
    assert history.get_recent_history() == []
    db.close()
