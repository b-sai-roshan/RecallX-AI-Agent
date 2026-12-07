"""Intent recognition and entity extraction for RecallX."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ai.gemini_client import GeminiClient


@dataclass
class IntentResult:
    """Structured intent and extracted entities from a user request."""

    intent: str
    confidence: float
    search_query: str
    entities: dict[str, Any] = field(default_factory=dict)
    used_gemini: bool = False
    reasoning: str = ""


class IntentRecognizer:
    """Determines user intent and entities using rules + optional Gemini NLU."""

    VALID_INTENTS = {
        "find_and_summarize",
        "semantic_search",
        "metadata_search",
        "summarize_document",
        "qa_document",
        "find_related",
        "memory_store",
        "memory_recall",
        "history_analysis",
        "index_status",
    }

    def __init__(self, gemini_client: GeminiClient | None = None) -> None:
        self.gemini = gemini_client

    def recognize(
        self,
        user_input: str,
        selected_file: str | None = None,
        use_gemini: bool = True,
    ) -> IntentResult:
        """Recognize user intent and extract search/file/memory entities."""
        local_res = self._recognize_locally(user_input, selected_file=selected_file)

        # Use Gemini for complex or ambiguous natural-language queries when online
        if (
            use_gemini
            and self.gemini is not None
            and self.gemini.is_available()
            and local_res.confidence < 0.88
        ):
            gem_res = self._refine_with_gemini(user_input, selected_file)
            if gem_res is not None:
                return gem_res

        return local_res

    def _recognize_locally(
        self, user_input: str, selected_file: str | None = None
    ) -> IntentResult:
        text = user_input.strip()
        lower = text.lower()

        entities: dict[str, Any] = {
            "selected_file": selected_file or "",
            "extension": None,
            "time_hint": None,
            "explicit_word": None,
        }

        # Extract file extension hint
        ext_patterns = {
            r"\bpdfs?\b": ".pdf",
            r"\bdocx\b|\bword\s+doc": ".docx",
            r"\btxt\b|\btext\s+file": ".txt",
            r"\bmarkdown\b|\.md\b": ".md",
            r"\bcsv\b": ".csv",
            r"\bjson\b": ".json",
        }
        for pat, ext in ext_patterns.items():
            if re.search(pat, lower):
                entities["extension"] = ext
                break

        # Extract time hints
        for hint in ("today", "yesterday", "last week", "this week", "last month"):
            if hint in lower:
                entities["time_hint"] = hint
                break

        # Extract explicit word hint ("had the word X")
        word_match = re.search(r"\bword\s+['\"]?([a-zA-Z0-9_\-]+)['\"]?", lower)
        if word_match:
            entities["explicit_word"] = word_match.group(1)

        # 1. Explicit memory storage
        if re.match(
            r"^(?:remember(?:\s+that)?|save\s+(?:a\s+)?(?:note|memory)|note\s+that|don'?t\s+forget)\b",
            lower,
        ):
            fact = re.sub(
                r"^(?:remember(?:\s+that)?|save\s+(?:a\s+)?(?:note|memory)\s*:?|note\s+that|don'?t\s+forget(?:\s+that)?)\s*",
                "",
                text,
                flags=re.IGNORECASE,
            ).strip()
            entities["memory_content"] = fact or text
            return IntentResult(
                intent="memory_store",
                confidence=0.95,
                search_query=fact or text,
                entities=entities,
                reasoning="Matched explicit memory-storage command.",
            )

        # 2. Memory recall
        if any(
            kw in lower
            for kw in (
                "what do you remember",
                "my memories",
                "show memory",
                "recall memory",
                "my preferences",
                "what did i tell you",
                "saved notes",
            )
        ):
            return IntentResult(
                intent="memory_recall",
                confidence=0.92,
                search_query=text,
                entities=entities,
                reasoning="Matched personal memory recall phrase.",
            )

        # 3. Search history analysis
        if any(
            kw in lower
            for kw in (
                "search history",
                "past searches",
                "previous queries",
                "what did i search",
                "searching lately",
                "history analysis",
            )
        ):
            return IntentResult(
                intent="history_analysis",
                confidence=0.93,
                search_query=text,
                entities=entities,
                reasoning="Matched search-history analysis request.",
            )

        # 4. Index status / stats
        if any(
            kw in lower
            for kw in (
                "how many files",
                "index status",
                "indexed files count",
                "approved folders",
                "what folders are",
            )
        ):
            return IntentResult(
                intent="index_status",
                confidence=0.90,
                search_query=text,
                entities=entities,
                reasoning="Matched index/workspace status query.",
            )

        # 5. Related documents
        if "related" in lower and ("document" in lower or "file" in lower or selected_file):
            if selected_file or any(ext in lower for ext in (".pdf", ".docx", ".txt", ".md")):
                return IntentResult(
                    intent="find_related",
                    confidence=0.90,
                    search_query=text,
                    entities=entities,
                    reasoning="Matched request to find documents related to a reference file.",
                )

        # 6. Summarise / Find-and-Summarise
        wants_summary = any(
            kw in lower
            for kw in ("summarise", "summarize", "summary", "key points", "takeaways", "tldr")
        )
        wants_find = any(
            kw in lower
            for kw in ("find", "search", "locate", "where is", "where did i", "show me", "get me")
        )
        if wants_summary:
            if selected_file and not wants_find:
                return IntentResult(
                    intent="summarize_document",
                    confidence=0.94,
                    search_query=text,
                    entities=entities,
                    reasoning="Selected file is present and user requested a summary.",
                )
            return IntentResult(
                intent="find_and_summarize",
                confidence=0.93,
                search_query=text,
                entities=entities,
                reasoning="User wants to locate a matching document and summarise it.",
            )

        # 7. Document Q&A when a file is explicitly selected
        if selected_file and any(
            kw in lower
            for kw in ("what does", "explain", "inside", "section", "mention", "question", "tell me about")
        ):
            return IntentResult(
                intent="qa_document",
                confidence=0.89,
                search_query=text,
                entities=entities,
                reasoning="Question directed at the currently selected document.",
            )

        # 8. Metadata/keyword-focused search vs Semantic search
        has_metadata_cues = bool(
            entities["extension"]
            or entities["time_hint"]
            or entities["explicit_word"]
            or "filename" in lower
            or "file name" in lower
            or "downloaded" in lower
        )
        if has_metadata_cues:
            return IntentResult(
                intent="metadata_search",
                confidence=0.85,
                search_query=text,
                entities=entities,
                reasoning="Query specifies file type, date window, or exact word/filename constraint.",
            )

        return IntentResult(
            intent="semantic_search",
            confidence=0.82,
            search_query=text,
            entities=entities,
            reasoning="Defaulting to semantic meaning-based document retrieval.",
        )

    def _refine_with_gemini(
        self, user_input: str, selected_file: str | None
    ) -> IntentResult | None:
        if self.gemini is None:
            return None

        system_instruction = (
            "You are RecallX's Intent Recognizer. Classify the user's request into exactly one intent "
            "from: find_and_summarize, semantic_search, metadata_search, summarize_document, "
            "qa_document, find_related, memory_store, memory_recall, history_analysis, index_status.\n"
            "Return JSON with keys: intent (string), search_query (string), confidence (float 0-1), "
            "extension (string or null), explicit_word (string or null), reasoning (short string)."
        )
        prompt = (
            f"User request: {user_input}\n"
            f"Currently selected file: {selected_file or 'None'}"
        )
        res = self.gemini.generate_json(
            system_instruction=system_instruction,
            user_prompt=prompt,
            temperature=0.0,
        )
        if not res.success or not res.parsed_json:
            return None

        data = res.parsed_json
        intent = str(data.get("intent", "")).strip()
        if intent not in self.VALID_INTENTS:
            return None

        local_fallback = self._recognize_locally(user_input, selected_file)
        entities = dict(local_fallback.entities)
        if data.get("extension"):
            entities["extension"] = data["extension"]
        if data.get("explicit_word"):
            entities["explicit_word"] = data["explicit_word"]

        return IntentResult(
            intent=intent,
            confidence=float(data.get("confidence", 0.88)),
            search_query=str(data.get("search_query") or user_input).strip(),
            entities=entities,
            used_gemini=True,
            reasoning=str(data.get("reasoning") or "Classified using Gemini NLU."),
        )
