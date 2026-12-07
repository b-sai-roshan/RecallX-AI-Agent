"""Document content reader, in-document topic search, and related-document finder."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from indexing.extractor import DocumentExtractor
from indexing.index_manager import IndexManager
from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager


class DocumentReaderTool:
    """Reads indexed document text, searches inside documents, and finds related files."""

    def __init__(
        self,
        db: DatabaseManager,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
    ) -> None:
        self.db = db
        self.index_manager = index_manager
        self.memory_manager = memory_manager
        self.extractor = DocumentExtractor()

    def read_document(
        self,
        file_path: str,
        record_access: bool = True,
        max_chars: int = 80_000,
    ) -> dict[str, Any]:
        """Read document content from SQLite cache or safe on-disk extraction."""
        target = str(Path(file_path))
        if not self.index_manager.scanner.is_path_approved(target):
            return {
                "tool": "document_reader",
                "success": False,
                "error": "Access denied: file is outside user-approved folders.",
                "path": target,
            }

        with self.db.session() as conn:
            row = conn.execute(
                "SELECT * FROM indexed_files WHERE path = ?", (target,)
            ).fetchone()

        text = ""
        metadata: dict[str, Any] = {}
        if row:
            metadata = dict(row)
            text = row["extracted_text"] or ""

        # Re-extract fresh content from disk if needed or empty
        if not text and Path(target).exists():
            ext_res = self.extractor.extract(target)
            if not ext_res.success:
                return {
                    "tool": "document_reader",
                    "success": False,
                    "error": ext_res.error,
                    "path": target,
                }
            text = ext_res.text

        if not Path(target).exists() and not text:
            return {
                "tool": "document_reader",
                "success": False,
                "error": f"Document no longer exists on disk: {target}",
                "path": target,
            }

        if record_access:
            self.memory_manager.record_file_access(target)

        return {
            "tool": "document_reader",
            "success": True,
            "path": target,
            "filename": Path(target).name,
            "extension": Path(target).suffix.lower(),
            "content": text[:max_chars],
            "total_chars": len(text),
            "truncated": len(text) > max_chars,
            "summary": metadata.get("summary", ""),
        }

    def search_inside_document(
        self, file_path: str, topic_query: str, max_passages: int = 6
    ) -> dict[str, Any]:
        """Find matching lines/passages for a specific topic inside a document."""
        doc = self.read_document(file_path, record_access=True)
        if not doc["success"]:
            return doc

        content = doc["content"]
        if not content.strip():
            return {
                "tool": "document_reader",
                "success": True,
                "path": doc["path"],
                "filename": doc["filename"],
                "passages": [],
                "message": "Document has no searchable text.",
            }

        tokens = [
            t.lower()
            for t in re.split(r"\W+", topic_query)
            if len(t) >= 2
        ]
        if not tokens:
            return {
                "tool": "document_reader",
                "success": False,
                "error": "Please provide a topic or keyword to search inside the document.",
            }

        paragraphs = [p.strip() for p in re.split(r"\n{2,}|\n", content) if p.strip()]
        scored: list[tuple[int, str]] = []
        for para in paragraphs:
            lower = para.lower()
            score = sum(lower.count(tok) for tok in tokens)
            if score > 0:
                scored.append((score, para))

        scored.sort(key=lambda item: item[0], reverse=True)
        passages = [
            {"hit_score": sc, "text": txt[:600]} for sc, txt in scored[:max_passages]
        ]

        return {
            "tool": "document_reader",
            "success": True,
            "path": doc["path"],
            "filename": doc["filename"],
            "query": topic_query,
            "passages": passages,
            "match_count": len(scored),
        }

    def find_related_documents(
        self, file_path: str, top_k: int = 5
    ) -> dict[str, Any]:
        """Identify documents semantically related to the selected file."""
        doc = self.read_document(file_path, record_access=False, max_chars=4000)
        if not doc["success"]:
            return doc

        query_seed = f"{doc['filename']}\n{doc['content'][:1500]}".strip()
        if not query_seed:
            return {
                "tool": "find_related_documents",
                "success": True,
                "source_path": doc["path"],
                "related": [],
            }

        raw_hits = self.index_manager.search_vectors(query_seed, top_k_chunks=30)
        by_path: dict[str, dict[str, Any]] = {}
        target_norm = str(Path(file_path))

        for hit in raw_hits:
            if hit["path"] == target_norm:
                continue
            sim = float(hit["similarity"])
            if sim < 0.20:
                continue
            existing = by_path.get(hit["path"])
            if existing is None or sim > existing["score"]:
                by_path[hit["path"]] = {
                    "path": hit["path"],
                    "filename": hit["filename"],
                    "extension": hit["extension"],
                    "score": round(sim, 4),
                    "relevance_pct": round(sim * 100, 1),
                    "snippet": hit["chunk_text"][:220].replace("\n", " ").strip(),
                }

        related = sorted(by_path.values(), key=lambda x: x["score"], reverse=True)[:top_k]
        return {
            "tool": "find_related_documents",
            "success": True,
            "source_path": target_norm,
            "source_filename": doc["filename"],
            "related": related,
        }
