"""Local FAISS + SentenceTransformer semantic search tool."""

from __future__ import annotations

import time
from typing import Any

from indexing.index_manager import IndexManager
from tools.file_search import FileSearchTool


class SemanticSearchTool:
    """Performs local semantic vector search over indexed documents without calling Gemini."""

    def __init__(self, index_manager: IndexManager) -> None:
        self.index_manager = index_manager

    def search(
        self,
        query: str,
        top_k: int = 8,
        extension: str | None = None,
        min_timestamp: float | None = None,
        min_score: float = 0.18,
    ) -> dict[str, Any]:
        """Run semantic vector search and aggregate top chunk hits per document."""
        started = time.perf_counter()
        if not query.strip():
            return {
                "tool": "semantic_search",
                "success": False,
                "error": "Search query cannot be empty.",
                "matches": [],
                "total_matches": 0,
            }

        filters = FileSearchTool.extract_filters(query)
        eff_ext = extension or filters["extension"]
        eff_min_ts = min_timestamp if min_timestamp is not None else filters["min_timestamp"]

        raw_hits = self.index_manager.search_vectors(query, top_k_chunks=max(24, top_k * 4))
        if not raw_hits:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            return {
                "tool": "semantic_search",
                "success": True,
                "matches": [],
                "total_matches": 0,
                "execution_time_ms": elapsed_ms,
                "note": "No semantic vector matches found (index may be empty).",
            }

        # Aggregate chunk similarities per file
        by_file: dict[int, dict[str, Any]] = {}
        query_terms = set(filters["keywords"])

        for hit in raw_hits:
            if eff_ext and hit["extension"].lower() != eff_ext.lower():
                continue
            if eff_min_ts is not None and float(hit["modified_at"]) < float(eff_min_ts):
                continue

            fid = int(hit["file_id"])
            sim = max(0.0, float(hit["similarity"]))
            fname_lower = hit["filename"].lower()

            # Light filename boost if user's terms appear in filename
            term_hits = sum(1 for t in query_terms if t in fname_lower)
            fname_boost = 0.08 * (term_hits / len(query_terms)) if query_terms else 0.0

            entry = by_file.get(fid)
            if entry is None:
                by_file[fid] = {
                    "file_id": fid,
                    "path": hit["path"],
                    "filename": hit["filename"],
                    "extension": hit["extension"],
                    "size_bytes": int(hit["size_bytes"]),
                    "modified_at": float(hit["modified_at"]),
                    "best_similarity": sim,
                    "chunk_hits": 1,
                    "fname_boost": fname_boost,
                    "snippet": hit["chunk_text"][:280].replace("\n", " ").strip(),
                    "summary": hit["summary"] or "",
                    "access_count": int(hit["access_count"]),
                    "source": "semantic_faiss",
                }
            else:
                entry["chunk_hits"] += 1
                if sim > entry["best_similarity"]:
                    entry["best_similarity"] = sim
                    entry["snippet"] = hit["chunk_text"][:280].replace("\n", " ").strip()

        matches: list[dict[str, Any]] = []
        for entry in by_file.values():
            multi_chunk_bonus = min(0.08, 0.02 * (entry["chunk_hits"] - 1))
            combined = min(
                1.0,
                round(entry["best_similarity"] + multi_chunk_bonus + entry["fname_boost"], 4),
            )
            if combined < min_score:
                continue
            entry["score"] = combined
            entry["relevance_pct"] = round(combined * 100, 1)
            entry["explanation"] = (
                f"Semantic similarity ({entry['relevance_pct']}%) across "
                f"{entry['chunk_hits']} matching passage(s)"
            )
            matches.append(entry)

        matches.sort(key=lambda m: m["score"], reverse=True)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return {
            "tool": "semantic_search",
            "success": True,
            "query": query,
            "matches": matches[:top_k],
            "total_matches": len(matches),
            "execution_time_ms": elapsed_ms,
        }
