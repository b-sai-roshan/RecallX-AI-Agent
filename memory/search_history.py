"""Search history logging and analytics for RecallX."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from memory.database import DatabaseManager


class SearchHistoryManager:
    """Stores, retrieves, analyzes, and clears user search history."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def record_search(
        self,
        query: str,
        intent: str = "",
        tools_used: list[str] | None = None,
        result_count: int = 0,
        top_result_path: str = "",
        execution_time_ms: float = 0.0,
        success: bool = True,
    ) -> int:
        """Persist a completed search or agent query."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tools_str = ", ".join(tools_used or [])
        with self.db.session() as conn:
            cursor = conn.execute(
                """
                INSERT INTO search_history (
                    query, intent, tools_used, result_count, top_result_path,
                    execution_time_ms, success, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    query.strip(),
                    intent,
                    tools_str,
                    int(result_count),
                    top_result_path,
                    round(float(execution_time_ms), 2),
                    1 if success else 0,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def get_recent_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return most recent search history entries."""
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT * FROM search_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def search_history(self, keyword: str, limit: int = 50) -> list[dict[str, Any]]:
        """Filter search history by keyword."""
        like = f"%{keyword.strip()}%"
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT * FROM search_history
                WHERE query LIKE ? OR intent LIKE ? OR top_result_path LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (like, like, like, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_history(self) -> int:
        """Clear all search history rows and return deleted count."""
        with self.db.session() as conn:
            cursor = conn.execute("DELETE FROM search_history")
            return cursor.rowcount

    def analyze_history(self) -> dict[str, Any]:
        """Analyze past queries for trends, top intents, and frequent terms."""
        with self.db.session() as conn:
            rows = conn.execute(
                "SELECT query, intent, result_count, execution_time_ms, success FROM search_history"
            ).fetchall()

        total = len(rows)
        if total == 0:
            return {
                "total_searches": 0,
                "successful_searches": 0,
                "avg_execution_ms": 0.0,
                "top_intents": [],
                "top_queries": [],
                "top_keywords": [],
            }

        intent_counter: Counter[str] = Counter()
        query_counter: Counter[str] = Counter()
        word_counter: Counter[str] = Counter()
        stop_words = {
            "the",
            "and",
            "for",
            "had",
            "has",
            "have",
            "was",
            "were",
            "are",
            "find",
            "show",
            "about",
            "where",
            "what",
            "which",
            "with",
            "from",
            "that",
            "this",
            "file",
            "files",
            "document",
            "documents",
            "notes",
            "related",
            "saved",
            "remember",
            "please",
            "word",
            "summarise",
            "summarize",
        }

        total_ms = 0.0
        success_count = 0
        for row in rows:
            if row["intent"]:
                intent_counter[row["intent"]] += 1
            q_norm = row["query"].strip()
            if q_norm:
                query_counter[q_norm] += 1
                for word in q_norm.lower().split():
                    cleaned = word.strip(".,?!\"'()[]{}")
                    if len(cleaned) >= 3 and cleaned not in stop_words:
                        word_counter[cleaned] += 1
            total_ms += float(row["execution_time_ms"] or 0.0)
            if row["success"]:
                success_count += 1

        return {
            "total_searches": total,
            "successful_searches": success_count,
            "avg_execution_ms": round(total_ms / total, 1),
            "top_intents": intent_counter.most_common(5),
            "top_queries": query_counter.most_common(5),
            "top_keywords": word_counter.most_common(8),
        }
