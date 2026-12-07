"""Creates realistic demonstration documents in demo_workspace/ for RecallX testing and showcase."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from docx import Document as DocxDocument


def create_demo_files(target_dir: Path | None = None) -> Path:
    base = target_dir or (Path(__file__).resolve().parent.parent / "demo_workspace")
    base.mkdir(parents=True, exist_ok=True)

    # 1. AI_Project_Notes.pdf
    pdf1 = pymupdf.open()
    page = pdf1.new_page()
    page.insert_text(
        (54, 64),
        "BTAM531 Artificial Intelligence — Lecture & Project Notes\n\n"
        "Topic 1: Intelligent Agents\n"
        "An intelligent agent perceives its environment via sensors and acts upon it\n"
        "using actuators to maximize a performance measure. Rational agents plan\n"
        "multi-step sequences, select tools, and evaluate outcomes.\n\n"
        "Topic 2: Semantic Information Retrieval\n"
        "Dense vector embeddings convert documents into semantic representations so\n"
        "queries like 'artificial intelligence notes' retrieve relevant papers even\n"
        "when exact keyword phrasing differs.",
    )
    pdf1.save(str(base / "AI_Project_Notes.pdf"))
    pdf1.close()

    # 2. Machine_Learning_Report.pdf
    pdf2 = pymupdf.open()
    p2 = pdf2.new_page()
    p2.insert_text(
        (54, 64),
        "Machine Learning Project Report: Student Performance Prediction\n\n"
        "1. Abstract\n"
        "This report evaluates supervised machine learning models including Random Forest,\n"
        "Gradient Boosting, and Multi-Layer Perceptrons on academic engagement data.\n\n"
        "2. Methodology & Feature Engineering\n"
        "Missing values were imputed using median statistics and categorical attributes\n"
        "were one-hot encoded. Five-fold cross-validation prevented data leakage.\n\n"
        "3. Experimental Results\n"
        "Gradient Boosting achieved 93.1% accuracy and 0.94 F1-score, outperforming\n"
        "logistic regression (84.2%). Feature importance highlighted attendance and quiz\n"
        "consistency as the strongest predictors.",
    )
    pdf2.save(str(base / "Machine_Learning_Report.pdf"))
    pdf2.close()

    # 3. System_Architecture_Design.docx
    doc = DocxDocument()
    doc.add_heading("Software Architecture & Design Blueprint", level=1)
    doc.add_paragraph(
        "This architecture document specifies a layered modular system separating "
        "the PySide6 user interface, the autonomous AI agent planner, local FAISS "
        "semantic vector indexing, and SQLite persistent memory."
    )
    doc.add_heading("Core Components", level=2)
    doc.add_paragraph(
        "1. Intent Recognizer & Task Planner\n"
        "2. Tool Selector & Safe Execution Engine\n"
        "3. Result Evaluator with Adaptive Fallback\n"
        "4. Watchdog Incremental File Indexer"
    )
    doc.save(str(base / "System_Architecture_Design.docx"))

    # 4. Intelligent_Systems.txt
    (base / "Intelligent_Systems.txt").write_text(
        "Intelligent Systems Seminar Notes\n"
        "=================================\n"
        "Discussion on AI agents, tool-augmented reasoning, and memory systems:\n"
        "- Short-term working state tracks current goals and tool outputs.\n"
        "- Long-term persistent memory in SQLite retains user preferences, project facts,\n"
        "  and document annotations across sessions.\n"
        "- Combining local vector search with cloud LLM reasoning balances privacy and quality.\n",
        encoding="utf-8",
    )

    # 5. College_Project_Roadmap.md
    (base / "College_Project_Roadmap.md").write_text(
        "# College Project Roadmap — CIA-3 Submission\n\n"
        "## Milestones\n"
        "- Finalize Python 3.11 + PySide6 dark-themed desktop interface\n"
        "- Verify FAISS semantic search and PyMuPDF document extraction\n"
        "- Integrate Google Gemini API securely via `.env`\n"
        "- Prepare viva demonstration and final project report by 7 December 2026\n",
        encoding="utf-8",
    )

    return base


if __name__ == "__main__":
    out = create_demo_files()
    print(f"Created demo files in: {out}")
