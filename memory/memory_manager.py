"""Personal memory, preferences, and file access tracking for RecallX."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from memory.database import DatabaseManager

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MemoryManager:
    """Manages persistent user memories, preferences, file notes, tags, and file usage."""

    VALID_CATEGORIES = ("preference", "fact", "file_note", "tag", "instruction")

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Memories CRUD
    # ------------------------------------------------------------------
    def add_memory(
        self,
        content: str,
        category: str = "fact",
        key: str = "",
        related_file_path: str = "",
        tags: str = "",
        importance: int = 1,
    ) -> int:
        """Store a new memory record and return its ID."""
        cleaned_content = content.strip()
        if not cleaned_content:
            raise ValueError("Memory content cannot be empty.")

        norm_category = category if category in self.VALID_CATEGORIES else "fact"
        now = _utc_now()

        with self.db.session() as conn:
            # Avoid exact duplicate memories for the same content and category
            existing = conn.execute(
                """
                SELECT id FROM memories
                WHERE lower(content) = lower(?) AND category = ? AND related_file_path = ?
                """,
                (cleaned_content, norm_category, related_file_path.strip()),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE memories
                    SET key = ?, tags = ?, importance = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        key.strip(),
                        tags.strip(),
                        max(1, min(5, int(importance))),
                        now,
                        existing["id"],
                    ),
                )
                return int(existing["id"])

            cursor = conn.execute(
                """
                INSERT INTO memories (
                    category, key, content, related_file_path, tags, importance, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    norm_category,
                    key.strip(),
                    cleaned_content,
                    related_file_path.strip(),
                    tags.strip(),
                    max(1, min(5, int(importance))),
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def update_memory(
        self,
        memory_id: int,
        content: str | None = None,
        category: str | None = None,
        key: str | None = None,
        related_file_path: str | None = None,
        tags: str | None = None,
        importance: int | None = None,
    ) -> bool:
        """Update an existing memory entry by ID."""
        with self.db.session() as conn:
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ?", (memory_id,)
            ).fetchone()
            if not row:
                return False

            new_content = content.strip() if content is not None else row["content"]
            if not new_content:
                raise ValueError("Memory content cannot be empty.")

            new_category = (
                category
                if category in self.VALID_CATEGORIES
                else row["category"]
            )
            new_key = key.strip() if key is not None else row["key"]
            new_path = (
                related_file_path.strip()
                if related_file_path is not None
                else row["related_file_path"]
            )
            new_tags = tags.strip() if tags is not None else row["tags"]
            new_imp = (
                max(1, min(5, int(importance)))
                if importance is not None
                else row["importance"]
            )

            conn.execute(
                """
                UPDATE memories
                SET category = ?, key = ?, content = ?, related_file_path = ?,
                    tags = ?, importance = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_category,
                    new_key,
                    new_content,
                    new_path,
                    new_tags,
                    new_imp,
                    _utc_now(),
                    memory_id,
                ),
            )
            return True

    def delete_memory(self, memory_id: int) -> bool:
        """Delete a single memory entry by ID."""
        with self.db.session() as conn:
            cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cursor.rowcount > 0

    def clear_memories(self) -> int:
        """Delete all stored memories and return count deleted."""
        with self.db.session() as conn:
            cursor = conn.execute("DELETE FROM memories")
            return cursor.rowcount

    def list_memories(
        self,
        category: str | None = None,
        search_text: str = "",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Retrieve stored memories filtered optionally by category and search text."""
        clauses: list[str] = []
        params: list[Any] = []

        if category and category != "all":
            clauses.append("category = ?")
            params.append(category)

        if search_text.strip():
            like = f"%{search_text.strip()}%"
            clauses.append(
                "(content LIKE ? OR key LIKE ? OR tags LIKE ? OR related_file_path LIKE ?)"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM memories
            {where_sql}
            ORDER BY importance DESC, updated_at DESC, id DESC
            LIMIT ?
        """
        params.append(limit)

        with self.db.session() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def search_relevant_memories(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Find stored memories whose key, content, tags, or path overlap with query tokens."""
        tokens = [t.lower() for t in query.split() if len(t) >= 3]
        all_memories = self.list_memories(limit=300)
        if not tokens:
            return all_memories[:limit]

        scored: list[tuple[int, dict[str, Any]]] = []
        for mem in all_memories:
            haystack = " ".join(
                [
                    mem.get("key", ""),
                    mem.get("content", ""),
                    mem.get("tags", ""),
                    mem.get("related_file_path", ""),
                ]
            ).lower()
            score = sum(1 for tok in tokens if tok in haystack)
            if score > 0 or mem.get("category") == "preference":
                scored.append((score + int(mem.get("importance", 1)), mem))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:limit]]

    # ------------------------------------------------------------------
    # Key-value user preferences
    # ------------------------------------------------------------------
    def set_preference(self, key: str, value: str) -> None:
        """Save or update a persistent user preference."""
        now = _utc_now()
        with self.db.session() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key.strip(), value, now),
            )

    def get_preference(self, key: str, default: str = "") -> str:
        """Retrieve a persistent preference value."""
        with self.db.session() as conn:
            row = conn.execute(
                "SELECT value FROM preferences WHERE key = ?", (key.strip(),)
            ).fetchone()
            return str(row["value"]) if row else default

    def get_all_preferences(self) -> dict[str, str]:
        """Return all stored preferences."""
        with self.db.session() as conn:
            rows = conn.execute("SELECT key, value FROM preferences").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}

    # ------------------------------------------------------------------
    # File access frequency & statistics
    # ------------------------------------------------------------------
    def record_file_access(self, file_path: str) -> None:
        """Increment access count and timestamp for an indexed file."""
        now = _utc_now()
        with self.db.session() as conn:
            conn.execute(
                """
                UPDATE indexed_files
                SET access_count = access_count + 1,
                    last_accessed_at = ?
                WHERE path = ?
                """,
                (now, file_path),
            )

    def get_frequently_accessed_files(self, limit: int = 8) -> list[dict[str, Any]]:
        """Return files ordered by access frequency and recency."""
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT id, path, filename, extension, size_bytes, access_count, last_accessed_at
                FROM indexed_files
                WHERE status = 'indexed' AND access_count > 0
                ORDER BY access_count DESC, last_accessed_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_memory_stats(self) -> dict[str, Any]:
        """Return counts of stored memories grouped by category."""
        with self.db.session() as conn:
            total = conn.execute("SELECT COUNT(*) AS c FROM memories").fetchone()["c"]
            by_cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS c FROM memories GROUP BY category"
            ).fetchall()
            pref_count = conn.execute(
                "SELECT COUNT(*) AS c FROM preferences"
            ).fetchone()["c"]
            return {
                "total_memories": int(total),
                "by_category": {r["category"]: int(r["c"]) for r in by_cat_rows},
                "total_preferences": int(pref_count),
            }
