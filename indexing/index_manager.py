"""FAISS + SQLite incremental index manager and Watchdog file monitor."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import faiss
import numpy as np
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from config.settings import Settings
from indexing.embedding import EmbeddingEngine, chunk_text
from indexing.extractor import DocumentExtractor
from indexing.scanner import ApprovedFolderScanner, compute_file_hash
from memory.database import DatabaseManager

logger = logging.getLogger(__name__)


@dataclass
class IndexProgress:
    """Live progress snapshot emitted during indexing."""

    total_files: int
    processed_files: int
    indexed_count: int
    skipped_count: int
    failed_count: int
    removed_count: int
    current_file: str = ""
    status: str = "running"


class _WatchdogHandler(FileSystemEventHandler):
    """Debounced Watchdog handler that triggers incremental file re-indexing."""

    def __init__(self, index_manager: "IndexManager", debounce_sec: float = 1.2) -> None:
        super().__init__()
        self.index_manager = index_manager
        self.debounce_sec = debounce_sec
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def _schedule(self, path_str: str, is_delete: bool = False) -> None:
        path = Path(path_str)
        if not self.index_manager.scanner.is_supported_file(path):
            return
        norm = str(path)
        with self._lock:
            existing = self._timers.pop(norm, None)
            if existing is not None:
                existing.cancel()
            timer = threading.Timer(
                self.debounce_sec,
                self._handle_event,
                args=(norm, is_delete),
            )
            timer.daemon = True
            self._timers[norm] = timer
            timer.start()

    def _handle_event(self, path_str: str, is_delete: bool) -> None:
        with self._lock:
            self._timers.pop(path_str, None)
        try:
            if is_delete or not Path(path_str).exists():
                self.index_manager.remove_file(path_str)
            else:
                self.index_manager.index_single_file(path_str)
        except Exception:
            logger.exception("Watchdog update failed for %s", path_str)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule(event.src_path, is_delete=False)

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule(event.src_path, is_delete=False)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule(event.src_path, is_delete=True)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule(event.src_path, is_delete=True)
            if hasattr(event, "dest_path"):
                self._schedule(event.dest_path, is_delete=False)


class IndexManager:
    """Coordinates scanning, extraction, embedding, FAISS vector persistence, and Watchdog."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        embedding_engine: EmbeddingEngine | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.scanner = ApprovedFolderScanner(
            db=db,
            supported_extensions=settings.supported_extensions,
            ignored_dirs=settings.ignored_dir_names,
            max_file_size_bytes=settings.max_file_size_bytes,
        )
        self.extractor = DocumentExtractor()
        self.embedding = embedding_engine or EmbeddingEngine(settings.embedding_model)
        self.faiss_path = Path(settings.faiss_index_path)
        self.faiss_path.parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._faiss_index = self._load_or_create_faiss()
        self._observer: Observer | None = None
        self._watcher_active = False

    def _create_empty_faiss(self) -> faiss.IndexIDMap:
        base_index = faiss.IndexFlatIP(self.embedding.dimension)
        return faiss.IndexIDMap(base_index)

    def _load_or_create_faiss(self) -> faiss.IndexIDMap:
        if self.faiss_path.exists():
            try:
                loaded = faiss.read_index(str(self.faiss_path))
                if isinstance(loaded, faiss.IndexIDMap):
                    return loaded
                # Wrap if somehow saved without IDMap
                return faiss.IndexIDMap(loaded)
            except Exception as exc:
                logger.warning(
                    "Could not load existing FAISS index (%s); creating fresh index.",
                    exc,
                )
        return self._create_empty_faiss()

    def _save_faiss(self) -> None:
        self.faiss_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._faiss_index, str(self.faiss_path))

    def _next_vector_id(self) -> int:
        with self.db.session() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(vector_id), 0) AS max_id FROM file_chunks"
            ).fetchone()
            return int(row["max_id"]) + 1

    def _remove_vectors_for_file(self, file_id: int) -> None:
        with self.db.session() as conn:
            rows = conn.execute(
                "SELECT vector_id FROM file_chunks WHERE file_id = ?", (file_id,)
            ).fetchall()
            vector_ids = [int(r["vector_id"]) for r in rows]
            conn.execute("DELETE FROM file_chunks WHERE file_id = ?", (file_id,))

        if vector_ids and self._faiss_index.ntotal > 0:
            id_array = np.asarray(vector_ids, dtype=np.int64)
            try:
                self._faiss_index.remove_ids(id_array)
            except Exception as exc:
                logger.warning("FAISS remove_ids warning: %s", exc)

    def remove_file(self, file_path: str | Path) -> bool:
        """Remove a file and its embeddings from SQLite and FAISS."""
        norm_path = str(Path(file_path))
        with self._lock:
            with self.db.session() as conn:
                row = conn.execute(
                    "SELECT id FROM indexed_files WHERE path = ?", (norm_path,)
                ).fetchone()
                if not row:
                    return False
                file_id = int(row["id"])
            self._remove_vectors_for_file(file_id)
            with self.db.session() as conn:
                conn.execute("DELETE FROM indexed_files WHERE id = ?", (file_id,))
            self._save_faiss()
            return True

    def remove_folder_and_prune(self, folder_path: str | Path) -> int:
        """Unapprove a folder and remove its indexed files from SQLite and FAISS."""
        resolved = str(Path(folder_path).expanduser().resolve())
        self.scanner.remove_approved_folder(resolved)

        removed = 0
        with self._lock:
            with self.db.session() as conn:
                rows = conn.execute(
                    "SELECT id, path FROM indexed_files"
                ).fetchall()
            for row in rows:
                if not self.scanner.is_path_approved(row["path"]):
                    if self.remove_file(row["path"]):
                        removed += 1
        self.restart_watcher()
        return removed

    def index_single_file(
        self, file_path: str | Path, force: bool = False
    ) -> dict[str, Any]:
        """Index or incrementally update a single file inside an approved folder."""
        path = Path(file_path).expanduser().resolve()
        if not self.scanner.is_path_approved(path):
            return {
                "path": str(path),
                "status": "rejected",
                "error": "Path is outside user-approved folders.",
            }
        if not path.exists() or not path.is_file():
            self.remove_file(path)
            return {"path": str(path), "status": "removed", "error": "File missing."}
        if not self.scanner.is_supported_file(path):
            return {
                "path": str(path),
                "status": "skipped",
                "error": "Unsupported or ignored file type.",
            }

        try:
            stat = path.stat()
            if stat.st_size > self.settings.max_file_size_bytes:
                return {
                    "path": str(path),
                    "status": "skipped",
                    "error": "File exceeds maximum safety size limit.",
                }
            content_hash = compute_file_hash(path)
        except OSError as exc:
            return {"path": str(path), "status": "failed", "error": str(exc)}

        norm_path = str(path)
        with self._lock:
            with self.db.session() as conn:
                existing = conn.execute(
                    "SELECT * FROM indexed_files WHERE path = ?", (norm_path,)
                ).fetchone()
                if (
                    not force
                    and existing
                    and existing["status"] == "indexed"
                    and existing["content_hash"] == content_hash
                    and abs(float(existing["modified_at"]) - float(stat.st_mtime)) < 1e-3
                ):
                    return {"path": norm_path, "status": "unchanged", "chunks": existing["chunk_count"]}

            extraction = self.extractor.extract(path)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")

            if not extraction.success:
                with self.db.session() as conn:
                    conn.execute(
                        """
                        INSERT INTO indexed_files (
                            path, filename, extension, size_bytes, modified_at,
                            content_hash, extracted_text, chunk_count, indexed_at, status, error_message
                        )
                        VALUES (?, ?, ?, ?, ?, ?, '', 0, ?, 'error', ?)
                        ON CONFLICT(path) DO UPDATE SET
                            size_bytes = excluded.size_bytes,
                            modified_at = excluded.modified_at,
                            content_hash = excluded.content_hash,
                            indexed_at = excluded.indexed_at,
                            status = 'error',
                            error_message = excluded.error_message
                        """,
                        (
                            norm_path,
                            path.name,
                            path.suffix.lower(),
                            int(stat.st_size),
                            float(stat.st_mtime),
                            content_hash,
                            now,
                            extraction.error,
                        ),
                    )
                return {"path": norm_path, "status": "error", "error": extraction.error}

            # Include filename + path context in first searchable text for metadata recall
            stored_text = extraction.text[: self.settings.max_extracted_chars_stored]
            text_for_chunks = (
                f"Filename: {path.name}\n{extraction.text}"
                if extraction.text
                else f"Filename: {path.name}"
            )
            chunks = chunk_text(
                text_for_chunks,
                chunk_size=self.settings.chunk_size_chars,
                overlap=self.settings.chunk_overlap_chars,
            )

            embeddings = self.embedding.encode([c.text for c in chunks])

            with self.db.session() as conn:
                if existing:
                    file_id = int(existing["id"])
                    conn.execute(
                        """
                        UPDATE indexed_files
                        SET filename = ?, extension = ?, size_bytes = ?, modified_at = ?,
                            content_hash = ?, extracted_text = ?, chunk_count = ?,
                            indexed_at = ?, status = 'indexed', error_message = ?
                        WHERE id = ?
                        """,
                        (
                            path.name,
                            path.suffix.lower(),
                            int(stat.st_size),
                            float(stat.st_mtime),
                            content_hash,
                            stored_text,
                            len(chunks),
                            now,
                            extraction.error,
                            file_id,
                        ),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO indexed_files (
                            path, filename, extension, size_bytes, modified_at,
                            content_hash, extracted_text, chunk_count, indexed_at, status, error_message
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed', ?)
                        """,
                        (
                            norm_path,
                            path.name,
                            path.suffix.lower(),
                            int(stat.st_size),
                            float(stat.st_mtime),
                            content_hash,
                            stored_text,
                            len(chunks),
                            now,
                            extraction.error,
                        ),
                    )
                    file_id = int(cursor.lastrowid)

            # Replace old vectors if re-indexing
            self._remove_vectors_for_file(file_id)

            if chunks and len(embeddings) == len(chunks):
                next_id = self._next_vector_id()
                vector_ids = np.arange(
                    next_id, next_id + len(chunks), dtype=np.int64
                )
                self._faiss_index.add_with_ids(embeddings, vector_ids)
                with self.db.session() as conn:
                    conn.executemany(
                        """
                        INSERT INTO file_chunks (
                            file_id, chunk_index, vector_id, chunk_text, char_start, char_end
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                file_id,
                                chunk.chunk_index,
                                int(vid),
                                chunk.text,
                                chunk.char_start,
                                chunk.char_end,
                            )
                            for chunk, vid in zip(chunks, vector_ids)
                        ],
                    )

            self._save_faiss()
            return {"path": norm_path, "status": "indexed", "chunks": len(chunks)}

    def index_all_approved(
        self,
        force: bool = False,
        progress_callback: Callable[[IndexProgress], None] | None = None,
    ) -> IndexProgress:
        """Scan all approved folders, index new/changed files, and prune deleted files."""
        discovered = self.scanner.scan_all_approved()
        discovered_paths = {d.path for d in discovered}

        removed_count = 0
        with self._lock:
            with self.db.session() as conn:
                existing_rows = conn.execute(
                    "SELECT path FROM indexed_files"
                ).fetchall()
            for row in existing_rows:
                if row["path"] not in discovered_paths or not self.scanner.is_path_approved(row["path"]):
                    if self.remove_file(row["path"]):
                        removed_count += 1

        progress = IndexProgress(
            total_files=len(discovered),
            processed_files=0,
            indexed_count=0,
            skipped_count=0,
            failed_count=0,
            removed_count=removed_count,
            status="running",
        )
        if progress_callback:
            progress_callback(progress)

        for item in discovered:
            progress.current_file = item.filename
            res = self.index_single_file(item.path, force=force)
            status = res.get("status", "failed")
            if status == "indexed":
                progress.indexed_count += 1
            elif status == "unchanged":
                progress.skipped_count += 1
            else:
                progress.failed_count += 1
            progress.processed_files += 1
            if progress_callback:
                progress_callback(progress)

        progress.status = "completed"
        progress.current_file = ""
        if progress_callback:
            progress_callback(progress)
        return progress

    def rebuild_index(
        self, progress_callback: Callable[[IndexProgress], None] | None = None
    ) -> IndexProgress:
        """Clear FAISS and chunk mappings and re-index all approved folders from scratch."""
        with self._lock:
            with self.db.session() as conn:
                conn.execute("DELETE FROM file_chunks")
                conn.execute("DELETE FROM indexed_files")
            self._faiss_index = self._create_empty_faiss()
            self._save_faiss()
        return self.index_all_approved(force=True, progress_callback=progress_callback)

    def search_vectors(self, query: str, top_k_chunks: int = 24) -> list[dict[str, Any]]:
        """Query FAISS locally for top matching document chunks with metadata."""
        if not query.strip():
            return []

        with self._lock:
            if self._faiss_index.ntotal == 0:
                return []
            q_vec = self.embedding.encode_query(query)
            k = min(top_k_chunks, int(self._faiss_index.ntotal))
            scores, vector_ids = self._faiss_index.search(q_vec, k)

        hits: list[tuple[int, float]] = []
        for score, vid in zip(scores[0], vector_ids[0]):
            if int(vid) >= 0:
                hits.append((int(vid), float(score)))

        if not hits:
            return []

        placeholders = ",".join("?" for _ in hits)
        vid_list = [h[0] for h in hits]
        score_map = {h[0]: h[1] for h in hits}

        with self.db.session() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    fc.vector_id, fc.chunk_index, fc.chunk_text,
                    f.id AS file_id, f.path, f.filename, f.extension,
                    f.size_bytes, f.modified_at, f.summary, f.access_count, f.indexed_at
                FROM file_chunks fc
                JOIN indexed_files f ON f.id = fc.file_id
                WHERE fc.vector_id IN ({placeholders}) AND f.status = 'indexed'
                """,
                vid_list,
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["similarity"] = score_map.get(int(row["vector_id"]), 0.0)
            results.append(item)

        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results

    def get_index_stats(self) -> dict[str, Any]:
        """Return comprehensive dashboard statistics about indexed documents."""
        with self.db.session() as conn:
            total_files = conn.execute(
                "SELECT COUNT(*) AS c FROM indexed_files WHERE status = 'indexed'"
            ).fetchone()["c"]
            error_files = conn.execute(
                "SELECT COUNT(*) AS c FROM indexed_files WHERE status = 'error'"
            ).fetchone()["c"]
            total_chunks = conn.execute(
                "SELECT COUNT(*) AS c FROM file_chunks"
            ).fetchone()["c"]
            total_bytes = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS s FROM indexed_files WHERE status = 'indexed'"
            ).fetchone()["s"]
            ext_rows = conn.execute(
                """
                SELECT extension, COUNT(*) AS count
                FROM indexed_files
                WHERE status = 'indexed'
                GROUP BY extension
                ORDER BY count DESC
                """
            ).fetchall()
            recent_rows = conn.execute(
                """
                SELECT id, path, filename, extension, size_bytes, chunk_count, indexed_at, access_count
                FROM indexed_files
                WHERE status = 'indexed'
                ORDER BY indexed_at DESC, id DESC
                LIMIT 8
                """
            ).fetchall()
            folder_count = conn.execute(
                "SELECT COUNT(*) AS c FROM approved_folders WHERE enabled = 1"
            ).fetchone()["c"]

        return {
            "total_files": int(total_files),
            "error_files": int(error_files),
            "total_chunks": int(total_chunks),
            "total_vectors": int(self._faiss_index.ntotal),
            "total_bytes": int(total_bytes),
            "approved_folders_count": int(folder_count),
            "by_extension": {r["extension"]: int(r["count"]) for r in ext_rows},
            "recent_files": [dict(r) for r in recent_rows],
            "watcher_active": self._watcher_active,
        }

    def list_indexed_files(
        self,
        extension_filter: str = "all",
        name_filter: str = "",
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        """List indexed files for the My Files and Document Intelligence pages."""
        clauses: list[str] = []
        params: list[Any] = []
        if extension_filter and extension_filter != "all":
            clauses.append("extension = ?")
            params.append(extension_filter.lower())
        if name_filter.strip():
            like = f"%{name_filter.strip()}%"
            clauses.append("(filename LIKE ? OR path LIKE ?)")
            params.extend([like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, path, filename, extension, size_bytes, modified_at,
                   chunk_count, summary, access_count, last_accessed_at,
                   indexed_at, status, error_message
            FROM indexed_files
            {where_sql}
            ORDER BY indexed_at DESC, filename ASC
            LIMIT ?
        """
        params.append(limit)
        with self.db.session() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Watchdog live monitoring
    # ------------------------------------------------------------------
    def start_watcher(self) -> None:
        """Start Watchdog observer on all enabled approved folders."""
        self.stop_watcher()
        folders = self.scanner.list_approved_folders()
        valid_folders = [
            f["path"] for f in folders if Path(f["path"]).exists() and Path(f["path"]).is_dir()
        ]
        if not valid_folders:
            self._watcher_active = False
            return

        observer = Observer()
        handler = _WatchdogHandler(self)
        for folder in valid_folders:
            try:
                observer.schedule(handler, folder, recursive=True)
            except Exception as exc:
                logger.warning("Could not watch folder %s: %s", folder, exc)
        observer.daemon = True
        observer.start()
        self._observer = observer
        self._watcher_active = True
        logger.info("Watchdog monitoring started for %d folder(s).", len(valid_folders))

    def restart_watcher(self) -> None:
        """Restart Watchdog observer after approved folders change."""
        self.start_watcher()

    def stop_watcher(self) -> None:
        """Stop active Watchdog observer cleanly."""
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=2.0)
            except Exception:
                pass
            self._observer = None
        self._watcher_active = False
