"""Tests for scanning, extraction (PDF/DOCX/TXT), FAISS semantic search, and file search."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

from config.settings import Settings
from indexing.index_manager import IndexManager
from memory.database import DatabaseManager
from tools.file_search import FileSearchTool
from tools.semantic_search import SemanticSearchTool


def _create_sample_files(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)

    # 1. TXT file
    txt_file = folder / "Intelligent_Systems.txt"
    txt_file.write_text(
        "Intelligent systems and autonomous AI agents perceive their environment, "
        "plan actions, select tools, and evaluate outcomes for personal productivity.",
        encoding="utf-8",
    )

    # 2. PDF file via PyMuPDF
    pdf_file = folder / "AI_Project_Notes.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "Artificial Intelligence Study Notes.\n"
        "Machine learning, neural networks, transformers, and semantic embeddings "
        "enable meaning-based document retrieval.",
    )
    pdf.save(str(pdf_file))
    pdf.close()

    # 3. DOCX file via python-docx
    docx_file = folder / "System_Blueprint.docx"
    doc = DocxDocument()
    doc.add_heading("Software Architecture Overview", level=1)
    doc.add_paragraph(
        "This document describes the modular software architecture with SQLite "
        "persistence, FAISS vector search, and Gemini integration."
    )
    doc.save(str(docx_file))

    # 4. Corrupted PDF to test graceful error handling
    corrupt_pdf = folder / "corrupted.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4\nnot-a-valid-pdf-stream-corrupted")

    return {
        "txt": txt_file,
        "pdf": pdf_file,
        "docx": docx_file,
        "corrupt": corrupt_pdf,
    }


def _make_test_settings(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    vec_dir = data_dir / "vector_index"
    return Settings(
        base_dir=tmp_path,
        data_dir=data_dir,
        db_path=data_dir / "recallx.db",
        vector_index_dir=vec_dir,
        faiss_index_path=vec_dir / "recallx.faiss",
        gemini_api_key="",
    )


def test_indexing_semantic_and_metadata_search(tmp_path: Path) -> None:
    docs_dir = tmp_path / "approved_docs"
    unapproved_dir = tmp_path / "private_unapproved"
    unapproved_dir.mkdir()
    (unapproved_dir / "secret.txt").write_text("Unapproved secret content", encoding="utf-8")

    files = _create_sample_files(docs_dir)
    settings = _make_test_settings(tmp_path)
    settings.ensure_directories()

    db = DatabaseManager(settings.db_path)
    idx = IndexManager(settings=settings, db=db)

    idx.scanner.add_approved_folder(docs_dir)
    assert idx.scanner.is_path_approved(files["pdf"]) is True
    assert idx.scanner.is_path_approved(unapproved_dir / "secret.txt") is False

    progress = idx.index_all_approved()
    assert progress.indexed_count == 3  # txt, pdf, docx
    assert progress.failed_count == 1   # corrupt pdf handled without crashing

    # Incremental re-scan skips unchanged files
    progress2 = idx.index_all_approved()
    assert progress2.indexed_count == 0
    assert progress2.skipped_count == 3

    # Semantic search: meaning match ("notes about artificial intelligence")
    sem_tool = SemanticSearchTool(idx)
    sem_res = sem_tool.search("Find my notes about artificial intelligence", top_k=5)
    assert sem_res["success"] is True
    assert len(sem_res["matches"]) >= 1
    top_names = [m["filename"] for m in sem_res["matches"]]
    assert "AI_Project_Notes.pdf" in top_names

    # Metadata/keyword search: "word architecture"
    meta_tool = FileSearchTool(db)
    meta_res = meta_tool.search("I remember a file had the word architecture in it. Find it.")
    assert meta_res["success"] is True
    assert len(meta_res["matches"]) >= 1
    assert meta_res["matches"][0]["filename"] == "System_Blueprint.docx"

    # Deleting file on disk removes it cleanly from index
    files["txt"].unlink()
    progress3 = idx.index_all_approved()
    assert progress3.removed_count == 1
    stats = idx.get_index_stats()
    assert stats["total_files"] == 2

    db.close()
