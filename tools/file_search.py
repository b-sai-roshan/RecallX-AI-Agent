"""Metadata, filename, extension, date, and keyword file search tool."""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from memory.database import DatabaseManager

STOP_WORDS = {
    "a",
    "an",
    "the",
    "my",
    "me",
    "i",
    "in",
    "on",
    "at",
    "to",
    "for",
    "of",
    "with",
    "about",
    "from",
    "where",
    "did",
    "do",
    "save",
    "saved",
    "find",
    "show",
    "get",
    "all",
    "file",
    "files",
    "document",
    "documents",
    "doc",
    "docs",
    "downloaded",
    "last",
    "week",
    "month",
    "today",
    "yesterday",
    "containing",
    "word",
    "it",
    "is",
    "are",
    "was",
    "were",
    "remember",
    "had",
    "has",
    "have",
    "please",
    "and",
    "or",
    "summarise",
    "summarize",
    "pdf",
    "docx",
    "txt",
    "markdown",
}


class FileSearchTool:
    """Searches indexed files by filename, extension, date range, and exact keywords."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def extract_filters(query: str) -> dict[str, Any]:
        """Extract extension, relative time window, and search keywords from natural text."""
        lower = query.lower()

        ext_filter: str | None = None
        ext_map = {
            "pdf": ".pdf",
            "docx": ".docx",
            "word doc": ".docx",
            "word document": ".docx",
            "txt": ".txt",
            "text file": ".txt",
            "markdown": ".md",
            "csv": ".csv",
            "json": ".json",
            "python": ".py",
        }
        for pattern, ext in ext_map.items():
            if re.search(rf"\b{re.escape(pattern)}s?\b", lower):
                ext_filter = ext
                break

        min_timestamp: float | None = None
        now = datetime.now(timezone.utc)
        if "today" in lower:
            min_timestamp = (now - timedelta(days=1)).timestamp()
        elif "yesterday" in lower:
            min_timestamp = (now - timedelta(days=2)).timestamp()
        elif "last week" in lower or "past week" in lower or "this week" in lower:
            min_timestamp = (now - timedelta(days=7)).timestamp()
        elif "last month" in lower or "past month" in lower or "this month" in lower:
            min_timestamp = (now - timedelta(days=30)).timestamp()

        # Check explicit quoted phrases or "word X"
        explicit_terms: list[str] = []
        for match in re.findall(r'"([^"]+)"|\'([^\']+)\'', query):
            term = (match[0] or match[1]).strip().lower()
            if term:
                explicit_terms.append(term)
        word_match = re.search(r"\bword\s+([a-zA-Z0-9_\-]+)", lower)
        if word_match:
            explicit_terms.append(word_match.group(1).lower())

        tokens = [
            t.strip(".,?!\"'()[]{}:;")
            for t in lower.split()
        ]
        keywords = [
            t for t in tokens if len(t) >= 2 and t not in STOP_WORDS
        ]
        for term in explicit_terms:
            if term not in keywords:
                keywords.insert(0, term)

        return {
            "extension": ext_filter,
            "min_timestamp": min_timestamp,
            "keywords": keywords,
            "explicit_terms": explicit_terms,
        }

    def search(
        self,
        query: str,
        extension: str | None = None,
        min_timestamp: float | None = None,
        keywords: list[str] | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search indexed files using metadata filters and keyword scoring."""
        started = time.perf_counter()
        auto = self.extract_filters(query)
        eff_ext = extension or auto["extension"]
        eff_min_ts = min_timestamp if min_timestamp is not None else auto["min_timestamp"]
        eff_keywords = keywords if keywords is not None else auto["keywords"]

        clauses = ["status = 'indexed'"]
        params: list[Any] = []

        if eff_ext:
            clauses.append("extension = ?")
            params.append(eff_ext.lower())
        if eff_min_ts is not None:
            clauses.append("modified_at >= ?")
            params.append(float(eff_min_ts))

        sql = f"""
            SELECT id, path, filename, extension, size_bytes, modified_at,
                   extracted_text, chunk_count, summary, access_count, indexed_at
            FROM indexed_files
            WHERE {' AND '.join(clauses)}
        """
        with self.db.session() as conn:
            rows = conn.execute(sql, params).fetchall()

        scored_matches: list[dict[str, Any]] = []
        for row in rows:
            fname_lower = row["filename"].lower()
            path_lower = row["path"].lower()
            text_lower = (row["extracted_text"] or "").lower()

            if not eff_keywords:
                # Filter-only query (e.g., "all PDFs from last week")
                score = 0.75
                snippet = (row["extracted_text"] or "")[:240].replace("\n", " ")
                reason = "Matched file type / time filter"
            else:
                hits = 0
                fname_hits = 0
                content_hits = 0
                first_hit_pos = -1

                for kw in eff_keywords:
                    in_name = kw in fname_lower or kw in path_lower
                    in_text = kw in text_lower
                    if in_name:
                        fname_hits += 1
                    if in_text:
                        content_hits += 1
                        if first_hit_pos == -1:
                            first_hit_pos = text_lower.find(kw)
                    if in_name or in_text:
                        hits += 1

                if hits == 0:
                    continue

                coverage = hits / len(eff_keywords)
                name_bonus = 0.25 * (fname_hits / len(eff_keywords))
                content_bonus = 0.15 * (content_hits / len(eff_keywords))
                score = min(1.0, round(0.60 * coverage + name_bonus + content_bonus, 4))

                if first_hit_pos >= 0:
                    start = max(0, first_hit_pos - 90)
                    end = min(len(row["extracted_text"]), first_hit_pos + 180)
                    snippet = row["extracted_text"][start:end].replace("\n", " ").strip()
                else:
                    snippet = (row["extracted_text"] or "")[:220].replace("\n", " ").strip()

                reasons: list[str] = []
                if fname_hits:
                    reasons.append("filename match")
                if content_hits:
                    reasons.append("content keyword match")
                if eff_ext:
                    reasons.append(f"{eff_ext} filter")
                reason = ", ".join(reasons).capitalize()

            scored_matches.append(
                {
                    "file_id": int(row["id"]),
                    "path": row["path"],
                    "filename": row["filename"],
                    "extension": row["extension"],
                    "size_bytes": int(row["size_bytes"]),
                    "modified_at": float(row["modified_at"]),
                    "score": score,
                    "relevance_pct": round(score * 100, 1),
                    "snippet": snippet,
                    "explanation": reason,
                    "summary": row["summary"] or "",
                    "access_count": int(row["access_count"]),
                    "source": "metadata_keyword",
                }
            )

        scored_matches.sort(
            key=lambda m: (m["score"], m["modified_at"]),
            reverse=True,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return {
            "tool": "file_search",
            "success": True,
            "query": query,
            "filters_applied": {
                "extension": eff_ext,
                "min_timestamp": eff_min_ts,
                "keywords": eff_keywords,
            },
            "matches": scored_matches[:limit],
            "total_matches": len(scored_matches),
            "execution_time_ms": elapsed_ms,
        }
