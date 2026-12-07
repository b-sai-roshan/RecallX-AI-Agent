"""Document summarisation and Q&A tool using Gemini with local extractive fallback."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ai.gemini_client import GeminiClient
from memory.database import DatabaseManager
from tools.document_reader import DocumentReaderTool


def _extractive_fallback_summary(filename: str, text: str, max_sentences: int = 5) -> str:
    """Create a deterministic extractive summary when Gemini is offline or unavailable."""
    cleaned = re.sub(r"\[Page \d+\]", "", text).strip()
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned)
        if len(s.strip()) >= 25
    ]
    if not sentences:
        return f"Extractive preview for {filename}:\n{cleaned[:500]}"

    words = re.findall(r"[a-zA-Z]{3,}", cleaned.lower())
    freq = Counter(words)
    scored: list[tuple[int, float, str]] = []
    for idx, sent in enumerate(sentences[:80]):
        s_words = re.findall(r"[a-zA-Z]{3,}", sent.lower())
        if not s_words:
            continue
        score = sum(freq[w] for w in s_words) / (len(s_words) ** 0.5)
        scored.append((idx, score, sent))

    top = sorted(scored, key=lambda item: item[1], reverse=True)[:max_sentences]
    top_ordered = sorted(top, key=lambda item: item[0])
    bullets = "\n".join(f"- {item[2]}" for item in top_ordered)
    return f"Local Extractive Summary (Offline Mode) for **{filename}**:\n\n{bullets}"


class DocumentSummarizerTool:
    """Summarises documents and answers document questions via Gemini or local fallback."""

    def __init__(
        self,
        db: DatabaseManager,
        reader_tool: DocumentReaderTool,
        gemini_client: GeminiClient,
    ) -> None:
        self.db = db
        self.reader = reader_tool
        self.gemini = gemini_client

    def summarize(
        self,
        file_path: str,
        focus_query: str | None = None,
    ) -> dict[str, Any]:
        """Read and summarise a document, persisting the summary in SQLite."""
        doc = self.reader.read_document(file_path, record_access=True)
        if not doc["success"]:
            return {
                "tool": "document_summarizer",
                "success": False,
                "path": file_path,
                "error": doc.get("error", "Could not read document."),
            }

        content = doc["content"]
        if not content.strip():
            return {
                "tool": "document_summarizer",
                "success": False,
                "path": doc["path"],
                "filename": doc["filename"],
                "error": "Document contains no extractable text to summarize.",
            }

        gem_res = self.gemini.summarize_document(
            filename=doc["filename"],
            content=content,
            focus_query=focus_query,
        )

        if gem_res.success:
            summary_text = gem_res.text
            mode = "gemini"
            note = ""
        else:
            summary_text = _extractive_fallback_summary(doc["filename"], content)
            mode = "local_extractive_fallback"
            note = gem_res.error

        # Cache generated summary in SQLite
        with self.db.session() as conn:
            conn.execute(
                "UPDATE indexed_files SET summary = ? WHERE path = ?",
                (summary_text, doc["path"]),
            )

        return {
            "tool": "document_summarizer",
            "success": True,
            "path": doc["path"],
            "filename": doc["filename"],
            "summary": summary_text,
            "mode": mode,
            "fallback_reason": note,
        }

    def answer_question(self, file_path: str, question: str) -> dict[str, Any]:
        """Answer a specific question about a document using Gemini or local passage search."""
        doc = self.reader.read_document(file_path, record_access=True)
        if not doc["success"]:
            return {
                "tool": "document_qa",
                "success": False,
                "path": file_path,
                "error": doc.get("error", "Could not read document."),
            }

        gem_res = self.gemini.answer_document_question(
            filename=doc["filename"],
            content=doc["content"],
            question=question,
        )
        if gem_res.success:
            return {
                "tool": "document_qa",
                "success": True,
                "path": doc["path"],
                "filename": doc["filename"],
                "answer": gem_res.text,
                "mode": "gemini",
            }

        # Local fallback: search passages inside the document
        local = self.reader.search_inside_document(file_path, question, max_passages=4)
        passages = local.get("passages", [])
        if passages:
            joined = "\n\n".join(f"- {p['text']}" for p in passages)
            answer = (
                f"Gemini is unavailable ({gem_res.error}). "
                f"Relevant passages found in **{doc['filename']}**:\n\n{joined}"
            )
        else:
            answer = (
                f"Gemini is unavailable ({gem_res.error}), and no exact keyword "
                f"passages matched '{question}' in {doc['filename']}."
            )
        return {
            "tool": "document_qa",
            "success": True,
            "path": doc["path"],
            "filename": doc["filename"],
            "answer": answer,
            "mode": "local_passage_fallback",
            "fallback_reason": gem_res.error,
        }
