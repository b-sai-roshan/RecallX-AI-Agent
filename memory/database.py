"""Thread-safe SQLite database management for RecallX."""

from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages SQLite schema initialization and thread-safe connections."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self.initialize()

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA journal_mode = WAL;")
        return self._conn

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        """Provide a thread-safe transactional database connection."""
        with self._lock:
            conn = self._get_connection()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def initialize(self) -> None:
        """Create all required tables and indices if they do not exist."""
        with self.session() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS approved_folders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    added_at TEXT NOT NULL,
                    last_scanned_at TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS indexed_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    filename TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    modified_at REAL NOT NULL DEFAULT 0,
                    content_hash TEXT NOT NULL DEFAULT '',
                    extracted_text TEXT NOT NULL DEFAULT '',
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    summary TEXT NOT NULL DEFAULT '',
                    access_count INTEGER NOT NULL DEFAULT 0,
                    last_accessed_at TEXT,
                    indexed_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'indexed',
                    error_message TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS file_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    vector_id INTEGER NOT NULL UNIQUE,
                    chunk_text TEXT NOT NULL,
                    char_start INTEGER NOT NULL DEFAULT 0,
                    char_end INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (file_id) REFERENCES indexed_files(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'fact',
                    key TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    related_file_path TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '',
                    importance INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    intent TEXT NOT NULL DEFAULT '',
                    tools_used TEXT NOT NULL DEFAULT '',
                    result_count INTEGER NOT NULL DEFAULT 0,
                    top_result_path TEXT NOT NULL DEFAULT '',
                    execution_time_ms REAL NOT NULL DEFAULT 0,
                    success INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_files_filename ON indexed_files(filename);
                CREATE INDEX IF NOT EXISTS idx_files_ext ON indexed_files(extension);
                CREATE INDEX IF NOT EXISTS idx_chunks_file_id ON file_chunks(file_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_vector_id ON file_chunks(vector_id);
                CREATE INDEX IF NOT EXISTS idx_memories_cat ON memories(category);
                CREATE INDEX IF NOT EXISTS idx_history_created ON search_history(created_at DESC);
                """
            )
        logger.debug("SQLite database initialized at %s", self.db_path)

    def close(self) -> None:
        """Close the active SQLite connection safely."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
