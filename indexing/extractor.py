"""Safe multi-format text extraction for RecallX."""

from __future__ import annotations

import csv
import io
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtractionResult:
    """Structured result of extracting text from a document."""

    success: bool
    text: str
    char_count: int = 0
    page_count: int = 0
    error: str = ""


class DocumentExtractor:
    """Extracts readable text from PDF, DOCX, TXT, MD, CSV, JSON, and code/log files."""

    TEXT_LIKE_EXTENSIONS = {
        ".txt",
        ".md",
        ".py",
        ".log",
        ".rst",
        ".yaml",
        ".yml",
    }

    def extract(self, file_path: str | Path) -> ExtractionResult:
        """Extract text from a supported document without modifying it."""
        path = Path(file_path)
        if not path.exists():
            return ExtractionResult(
                success=False, text="", error=f"File not found: {path}"
            )
        if not path.is_file():
            return ExtractionResult(
                success=False, text="", error=f"Path is not a file: {path}"
            )

        ext = path.suffix.lower()
        try:
            if ext == ".pdf":
                return self._extract_pdf(path)
            if ext == ".docx":
                return self._extract_docx(path)
            if ext == ".csv":
                return self._extract_csv(path)
            if ext == ".json":
                return self._extract_json(path)
            if ext in self.TEXT_LIKE_EXTENSIONS:
                return self._extract_plain_text(path)
            return ExtractionResult(
                success=False,
                text="",
                error=f"Unsupported file format: {ext or 'no extension'}",
            )
        except PermissionError:
            return ExtractionResult(
                success=False,
                text="",
                error=f"Permission denied reading file: {path.name}",
            )
        except Exception as exc:
            logger.exception("Failed extracting text from %s", path)
            return ExtractionResult(
                success=False,
                text="",
                error=f"Extraction failed for {path.name}: {exc}",
            )

    def _extract_pdf(self, path: Path) -> ExtractionResult:
        """Extract text page by page from a PDF using PyMuPDF."""
        try:
            with pymupdf.open(str(path)) as doc:
                if doc.is_encrypted:
                    return ExtractionResult(
                        success=False,
                        text="",
                        page_count=len(doc),
                        error=f"PDF is password-protected: {path.name}",
                    )
                pages: list[str] = []
                for idx, page in enumerate(doc, start=1):
                    page_text = page.get_text("text").strip()
                    if page_text:
                        pages.append(f"[Page {idx}]\n{page_text}")
                full_text = "\n\n".join(pages).strip()
                if not full_text:
                    # Still valid PDF, maybe scanned images without OCR text
                    return ExtractionResult(
                        success=True,
                        text="",
                        char_count=0,
                        page_count=len(doc),
                        error="No selectable text found in PDF (may be scanned image).",
                    )
                return ExtractionResult(
                    success=True,
                    text=full_text,
                    char_count=len(full_text),
                    page_count=len(doc),
                )
        except Exception as exc:
            return ExtractionResult(
                success=False,
                text="",
                error=f"Corrupted or unreadable PDF ({path.name}): {exc}",
            )

    def _extract_docx(self, path: Path) -> ExtractionResult:
        """Extract paragraphs and table text from a DOCX file."""
        try:
            doc = DocxDocument(str(path))
            parts: list[str] = []
            for para in doc.paragraphs:
                txt = para.text.strip()
                if txt:
                    parts.append(txt)
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            full_text = "\n".join(parts).strip()
            return ExtractionResult(
                success=True,
                text=full_text,
                char_count=len(full_text),
                page_count=1,
            )
        except Exception as exc:
            return ExtractionResult(
                success=False,
                text="",
                error=f"Corrupted or unreadable DOCX ({path.name}): {exc}",
            )

    def _read_text_with_fallback(self, path: Path) -> str:
        raw = path.read_bytes()
        if b"\x00" in raw[:4096]:
            raise ValueError("Binary content detected in text file.")
        for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def _extract_plain_text(self, path: Path) -> ExtractionResult:
        content = self._read_text_with_fallback(path).strip()
        return ExtractionResult(
            success=True,
            text=content,
            char_count=len(content),
            page_count=1,
        )

    def _extract_csv(self, path: Path) -> ExtractionResult:
        raw_text = self._read_text_with_fallback(path)
        reader = csv.reader(io.StringIO(raw_text))
        lines = [" | ".join(col.strip() for col in row) for row in reader if any(row)]
        content = "\n".join(lines).strip()
        return ExtractionResult(
            success=True,
            text=content,
            char_count=len(content),
            page_count=1,
        )

    def _extract_json(self, path: Path) -> ExtractionResult:
        raw_text = self._read_text_with_fallback(path)
        try:
            parsed = json.loads(raw_text)
            pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            pretty = raw_text.strip()
        return ExtractionResult(
            success=True,
            text=pretty,
            char_count=len(pretty),
            page_count=1,
        )
