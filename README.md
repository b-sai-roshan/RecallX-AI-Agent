# RecallX — Intelligent Personal Information Retrieval & Memory Agent

**Course:** BTAM531 – Artificial Intelligence (CIA-3 Assessment)  
**Language & GUI:** Python 3.11 + PySide6 (Dark Theme)  
**AI & Retrieval Stack:** Google Gemini (`google-genai`), Sentence Transformers (`all-MiniLM-L6-v2`), FAISS (`faiss-cpu`), SQLite, PyMuPDF, `python-docx`, Watchdog, Faster-Whisper, `pyttsx3`

---

## Overview

RecallX is an intelligent personal desktop AI agent that helps users remember, organise, and retrieve documents, notes, and personal knowledge stored across user-approved folders. Instead of manually browsing nested directories or relying solely on exact filenames, users interact with RecallX in natural language (text or optional voice).

### Key Features

- **Autonomous Multi-Step AI Agent (`agent/`):** Executes a transparent pipeline — *Input Processing → Intent Recognition → Task Planner → Tool Selection → Tool Execution → Result Evaluation → Response Generation → Memory Update* — streamed live in the **Live Agent Activity Panel**.
- **Local Semantic Search (`indexing/`, `tools/semantic_search.py`):** Uses `all-MiniLM-L6-v2` and `FAISS` (`IndexIDMap(IndexFlatIP)`) to understand meaning even when filenames and keywords differ, working 100% locally without requiring a Gemini API call per search.
- **Metadata & Keyword Retrieval (`tools/file_search.py`):** Filters by file type (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`, etc.), relative date hints (*last week*, *today*), filenames, and exact in-text words.
- **Document Intelligence (`tools/document_reader.py`, `tools/document_summarizer.py`):** Reads PDF, DOCX, TXT, MD, CSV, and JSON files, generates AI summaries and document Q&A via Google Gemini (with deterministic offline fallback), searches topics inside documents, and discovers related files.
- **Persistent Personal Memory (`memory/`):** SQLite storage for user preferences, important facts, file notes/tags, frequently accessed files, and search history analytics across restarts.
- **Live File Monitoring (`indexing/index_manager.py`):** Watchdog observer automatically detects newly added, modified, or deleted files in user-approved folders.
- **Optional Voice Interaction (`voice/`):** Microphone speech-to-text via `Faster-Whisper` + `sounddevice`, and non-blocking text-to-speech via `pyttsx3`.
- **Safety & Privacy First:** Only scans explicitly approved folders, never modifies or deletes original documents, keeps credentials out of source code and UI, and isolates document contents as untrusted data.

---

## Project Structure

```text
RecallX/
├── main.py                  # Desktop application entry point
├── requirements.txt         # Python dependencies
├── pytest.ini               # Pytest configuration
├── .env.example             # Environment variable template
├── .gitignore               # Protects .env and local runtime data
├── README.md                # Installation & usage guide
├── PROJECT_REPORT.md        # CIA-3 Academic Project Report
├── config/
│   └── settings.py          # Environment & configurable model settings
├── agent/
│   ├── brain.py             # RecallXAgent pipeline orchestrator
│   ├── intent.py            # Intent recognition & entity extraction
│   ├── planner.py           # Multi-step task planner
│   ├── tool_selector.py     # Tool registry & safe tool selection
│   ├── executor.py          # Tool execution & hybrid score fusion
│   └── evaluator.py         # Result evaluation & adaptive fallback
├── tools/
│   ├── file_search.py       # Metadata, extension, date & keyword search
│   ├── semantic_search.py   # Local FAISS + SentenceTransformer search
│   ├── document_reader.py   # Extraction, topic search & related docs
│   └── document_summarizer.py # Gemini summarisation & Q&A (+ fallback)
├── indexing/
│   ├── scanner.py           # Approved-folder scanner & SHA-256 hashing
│   ├── extractor.py         # PyMuPDF, python-docx & text extraction
│   ├── embedding.py         # Chunking & SentenceTransformer encoder
│   └── index_manager.py     # Incremental SQLite + FAISS + Watchdog
├── memory/
│   ├── database.py          # Thread-safe SQLite schema & sessions
│   ├── memory_manager.py    # CRUD for personal memories & preferences
│   └── search_history.py    # Search logging & query analytics
├── ai/
│   └── gemini_client.py     # google-genai SDK wrapper & error handling
├── voice/
│   ├── speech_to_text.py    # sounddevice + Faster-Whisper STT
│   └── text_to_speech.py    # Non-blocking pyttsx3 TTS
├── interface/
│   ├── main_window.py       # 7-page PySide6 window & status bar
│   ├── dashboard.py         # Home Dashboard (metrics & quick search)
│   ├── search_page.py       # AI Search + voice + file preview
│   ├── files_page.py        # Approved folders & indexed files browser
│   ├── memory_page.py       # Personal Memory CRUD UI
│   ├── history_page.py      # Search History & analytics UI
│   ├── document_page.py     # Document Intelligence (Summary, Q&A, Related)
│   ├── settings_page.py     # Masked API status, voice & privacy controls
│   ├── activity_panel.py    # Live Agent Activity Panel
│   ├── workers.py           # Background QThread workers
│   └── styles.py            # Modern dark QSS theme & helpers
├── scripts/
│   └── create_demo_workspace.py # Generates realistic demo files
└── tests/
    ├── test_memory.py
    ├── test_search.py
    └── test_agent.py
```

---

## Installation & Setup (Windows / Python 3.11)

1. **Create and activate a virtual environment (recommended):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure your Google Gemini API key:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Open `.env` and replace `your_api_key_here` with your Google AI Studio API key:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
   *(Never commit `.env` to GitHub. RecallX also works locally in offline mode for semantic search and memory if no API key is configured.)*

4. **(Optional) Generate sample demonstration documents:**
   ```powershell
   python scripts/create_demo_workspace.py
   ```

5. **Run the RecallX desktop application:**
   ```powershell
   python main.py
   ```
   Or double-click `run_recallx.bat` (or run `.\run_recallx.ps1`) for automatic local startup. On first launch, RecallX automatically approves and indexes `demo_workspace/` so you can search immediately.

6. **Run automated tests:**
   ```powershell
   pytest -v tests/
   ```
