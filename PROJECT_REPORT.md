# PROJECT REPORT

## 1. Title
**RecallX – Intelligent Personal Information Retrieval & Memory Agent**  
**Course:** BTAM531 – Artificial Intelligence  
**Assessment:** CIA-3 – Design and Development of an Intelligent AI Agent  
**Submission Date:** 7 December 2026  

---

## 2. Abstract
RecallX is a Python-based desktop intelligent AI agent designed to help users organize, remember, and retrieve documents, notes, and personal knowledge across user-approved folders. Rather than forcing users to remember exact folder paths or filenames, RecallX combines local semantic vector search (Sentence Transformers `all-MiniLM-L6-v2` + `FAISS`), structured metadata and keyword search (`SQLite`), persistent personal memory, and natural-language reasoning and document summarisation via the Google Gemini API (`google-genai`). Built with a modular architecture separating the PySide6 dark-themed GUI from the autonomous agent brain, RecallX executes a transparent multi-step workflow—intent recognition, planning, tool selection, execution, result evaluation, response generation, and memory update—visible in real time inside a Live Agent Activity Panel.

---

## 3. Introduction
Modern digital workspaces contain hundreds or thousands of heterogeneous documents across PDFs, Word documents, Markdown notes, logs, and datasets. Conventional operating system file search relies primarily on filename matching or basic keyword indexing, failing when users remember the *concept* of a document rather than its exact title.

RecallX addresses this challenge by acting as an autonomous personal information retrieval and memory agent. It indexes only explicitly user-approved directories, extracts clean text across multiple document formats, encodes content into dense semantic embeddings stored in a local FAISS vector index, and maintains persistent user memories and search history in SQLite. Optional speech-to-text (`Faster-Whisper`) and text-to-speech (`pyttsx3`) enable hands-free interaction while maintaining full text-based functionality.

---

## 4. Problem Statement
Users frequently lose track of where they saved important files, lecture notes, project reports, and ideas. Existing desktop search tools:
- Depend heavily on exact filenames or exact keyword matches.
- Do not retain personal context (user preferences, file annotations, or search patterns) across sessions.
- Cannot perform multi-step tasks such as locating a conceptual match, extracting its content, and generating a concise summary or answering targeted questions from it.

Therefore, there is a need for a privacy-conscious, local-first intelligent AI agent capable of semantic understanding, multi-step tool orchestration, persistent memory, and transparent reasoning.

---

## 5. Objectives
1. Implement safe, approval-gated file discovery and incremental indexing across PDF, DOCX, TXT, MD, CSV, JSON, and code/log files.
2. Build local semantic retrieval using Sentence Transformers (`all-MiniLM-L6-v2`) and FAISS (`faiss-cpu`) that operates without requiring external API calls per search.
3. Design a persistent SQLite personal memory and search-history analytics system that survives application restarts.
4. Develop an autonomous AI agent pipeline (`IntentRecognizer`, `TaskPlanner`, `ToolSelector`, `ToolExecutor`, `ResultEvaluator`, and `RecallXAgent`) with adaptive fallback.
5. Integrate Google Gemini (`google-genai`) securely via `.env` for natural-language understanding, document summarisation, and grounded Q&A, with graceful offline fallback.
6. Deliver a responsive, dark-themed PySide6 desktop GUI featuring 7 dedicated views and a Live Agent Activity Panel.
7. Support optional microphone speech-to-text (`Faster-Whisper`) and text-to-speech (`pyttsx3`).

---

## 6. Existing System
Traditional file-search mechanisms (such as standard OS Explorer search or basic `grep`/filename search) exhibit several limitations:
- **Lexical dependency:** Searching for *"notes about artificial intelligence"* fails to rank `Machine_Learning_Research.docx` or `Intelligent_Systems.txt` if those exact words are absent.
- **No multi-step reasoning:** Users must manually open candidate files, read through pages, and synthesize answers themselves.
- **Statelessness:** Search tools forget past user queries, frequently opened files, and custom user notes about files.
- **Cloud-only AI risks:** Uploading entire private directories to external LLM APIs raises privacy and cost concerns.

---

## 7. Proposed System
RecallX overcomes these limitations through a hybrid **local-first + cloud-augmented** design:
- **Local Semantic & Metadata Retrieval:** Embeddings (`all-MiniLM-L6-v2`) and FAISS vector indices reside locally on disk, ensuring fast, offline-capable semantic search without sending private folders to external servers.
- **Autonomous Multi-Step Agent:** Given a complex request like *"Find my machine learning project report and summarise it"*, RecallX automatically plans and executes hybrid search, selects the highest-ranked document, extracts its content, generates a summary, and logs the interaction.
- **Persistent Personal Memory:** Users can store preferences, facts, tags, and file notes via natural language or the Personal Memory UI, persisted in SQLite.
- **Live Watchdog Indexing:** File creations, edits, and deletions inside approved folders automatically trigger debounced incremental index updates.

---

## 8. System Architecture
RecallX follows a clean 5-layer modular architecture:

1. **Presentation Layer (`interface/`):** PySide6 dark-themed desktop interface with 7 sections (Home Dashboard, AI Search, My Files, Personal Memory, Search History, Document Intelligence, Settings), background `QThread` workers, and the Live Agent Activity Panel.
2. **Agent Layer (`agent/`):**
   - `IntentRecognizer` (`agent/intent.py`)
   - `TaskPlanner` (`agent/planner.py`)
   - `ToolSelector` (`agent/tool_selector.py`)
   - `ToolExecutor` (`agent/executor.py`)
   - `ResultEvaluator` (`agent/evaluator.py`)
   - `RecallXAgent` (`agent/brain.py`)
3. **Tools & AI Layer (`tools/`, `ai/`):** `FileSearchTool`, `SemanticSearchTool`, `DocumentReaderTool`, `DocumentSummarizerTool`, and `GeminiClient`.
4. **Indexing & Vector Layer (`indexing/`):** `ApprovedFolderScanner`, `DocumentExtractor`, `EmbeddingEngine`, `IndexManager` (FAISS + Watchdog).
5. **Persistence & Voice Layer (`memory/`, `voice/`):** `DatabaseManager`, `MemoryManager`, `SearchHistoryManager`, `SpeechToTextEngine`, and `TextToSpeechEngine`.

```text
USER INPUT
   ↓
INPUT PROCESSING
   ↓
INTENT RECOGNITION (Local NLU + optional Gemini JSON refinement)
   ↓
AGENT PLANNER (Ordered PlanSteps)
   ↓
TOOL SELECTION (Safe tool registry mapping)
   ↓
TOOL EXECUTION (Hybrid search / Reader / Summariser / Memory / History)
   ↓
RESULT EVALUATION (Checks goal satisfaction; triggers fallback search if empty)
   ↓
RESPONSE GENERATION (Gemini grounded synthesis or deterministic local formatter)
   ↓
MEMORY UPDATE (Logs search history & increments file access statistics)
```

---

## 9. Technologies Used
| Component | Technology | Purpose |
|---|---|---|
| Language | Python 3.11 | Core application runtime |
| Desktop GUI | PySide6 | Modern dark-themed multi-page desktop UI |
| AI Model & SDK | Google Gemini (`google-genai`) | NLU refinement, summarisation, Q&A, response synthesis |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) | 384-dimensional normalized semantic vectors |
| Vector Search | `faiss-cpu` (`IndexIDMap(IndexFlatIP)`) | Local cosine-similarity search over document chunks |
| Database | SQLite (`sqlite3` with WAL mode) | File metadata, chunks, personal memory, preferences, search history |
| PDF Extraction | PyMuPDF (`pymupdf`) | Page-wise PDF text extraction and encryption detection |
| DOCX Extraction | `python-docx` | Paragraph and table extraction from Word documents |
| File Monitoring | `watchdog` | Real-time debounced incremental index updates |
| Speech Recognition | `faster-whisper` + `sounddevice` | Optional offline microphone speech-to-text |
| Text-to-Speech | `pyttsx3` | Optional non-blocking spoken responses |
| Env Management | `python-dotenv` | Secure `.env` loading without hardcoding secrets |

---

## 10. Methodology
1. **Approval-Gated Ingestion:** `ApprovedFolderScanner` recursively walks only directories registered in the SQLite `approved_folders` table, ignoring hidden/temp directories and files above the 50 MB safety threshold.
2. **Change Detection & Deduplication:** SHA-256 hashes and modification timestamps prevent unnecessary re-embedding of unchanged files. Modified files have their old FAISS vector IDs removed before updated chunks are inserted.
3. **Overlapping Chunking:** Extracted text is segmented into 900-character chunks with 180-character overlap aligned near sentence/paragraph boundaries (`indexing/embedding.py`).
4. **Hybrid Score Fusion:** `ToolExecutor.merge_search_results()` fuses semantic FAISS cosine similarity with metadata/keyword coverage scores, ensuring both conceptual queries and exact word/extension/date queries rank accurately.
5. **Prompt-Injection & Safety Isolation:** Document text sent to Gemini for summarisation or Q&A is wrapped inside `<UNTRUSTED_DOCUMENT_DATA>` delimiters with strict system instructions to treat document content strictly as passive data.

---

## 11. Implementation
- **`config/settings.py`:** Loads `GEMINI_API_KEY`, `GEMINI_MODEL`, `EMBEDDING_MODEL`, and `WHISPER_MODEL` from `.env`; masks credentials from UI and logs.
- **`memory/database.py`, `memory_manager.py`, `search_history.py`:** Thread-safe SQLite session manager with tables `approved_folders`, `indexed_files`, `file_chunks`, `memories`, `preferences`, and `search_history`.
- **`indexing/scanner.py`, `extractor.py`, `embedding.py`, `index_manager.py`:** Full extraction pipeline supporting `.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.json`, `.py`, `.log`, `.rst`, `.yaml`, `.yml`, plus Watchdog live observer.
- **`ai/gemini_client.py`:** Wraps `genai.Client` with structured error handling for missing keys, invalid keys, rate limits, and offline network conditions.
- **`tools/` & `agent/`:** Modular retrieval tools orchestrated by `RecallXAgent` with live `AgentTraceEvent` emission.
- **`interface/`:** Seven PySide6 views (`DashboardPage`, `SearchPage`, `FilesPage`, `MemoryPage`, `SearchHistoryPage`, `DocumentIntelligencePage`, `SettingsPage`) plus `LiveAgentActivityPanel`.

---

## 12. AI Agent Workflow
Example execution for *"Find my machine learning project report and summarise it."*:
1. **Input Processing:** Normalizes query and fetches relevant stored memories.
2. **Intent Recognition:** Classifies intent as `find_and_summarize`.
3. **Agent Planner:** Creates a 2-step plan (`hybrid_search` → `summarize_top_match`).
4. **Tool Selection:** Maps step 1 to `hybrid_search_tool` and step 2 to `document_summarizer`.
5. **Tool Execution:** Runs local FAISS + metadata search, identifies `Machine_Learning_Report.pdf`, reads extracted content, and calls Gemini (or local extractive fallback when offline) to summarise.
6. **Result Evaluation:** Confirms a match was found and summary succeeded (or triggers relaxed semantic fallback if filtered search yields zero hits).
7. **Response Generation & Memory Update:** Outputs file location and summary, logs query in `search_history`, and increments `access_count`.

---

## 13. Results and Screenshots
- Automated unit & integration tests (`pytest -v tests/`) passed **6/6** tests covering SQLite persistence across restarts, PDF/DOCX/TXT extraction, corrupted-file resilience, local SentenceTransformer + FAISS semantic search, metadata/keyword filtering, incremental pruning, Watchdog/file access tracking, and multi-step `RecallXAgent` execution with offline fallback.
- Desktop application screenshots captured from the live PySide6 GUI (`python scripts/verify_gui_and_capture.py`):
  - `screenshots/01_home_dashboard.png` — Home Dashboard with KPI cards, indexing progress, recent/frequent files, and search history.
  - `screenshots/02_ai_search.png` — AI Search with natural-language query, matched documents, relevance scores, file preview, and Live Agent Activity Panel.
  - `screenshots/03_my_files.png` — My Files & Approved Directories browser.
  - `screenshots/04_personal_memory.png` — Personal Memory CRUD table.
  - `screenshots/05_search_history.png` — Search History & query analytics view.
  - `screenshots/06_document_intelligence.png` — Document Intelligence view displaying extracted text, summary/Q&A, and semantically related documents.
  - `screenshots/07_settings.png` — Settings, masked Gemini API status, voice controls, and privacy options.

---

## 14. Advantages
- **Semantic Intelligence:** Retrieves conceptually relevant files even when exact keywords are absent.
- **Privacy-Preserving Local Search:** Local Sentence Transformers + FAISS + SQLite prevent bulk upload of private folders.
- **Offline Continuity:** File discovery, semantic search, personal memory, and extractive fallback summaries continue functioning without internet access.
- **Explainable Agent Trace:** Every step (intent, plan, tool selection, execution timing, errors) is visible in the Live Agent Activity Panel.
- **Non-Destructive:** Original files are never altered or deleted by indexing.

---

## 15. Limitations
- **Image-Only Scanned PDFs:** PDFs without embedded selectable text (pure scanned images) do not extract text because OCR is not integrated.
- **Gemini Cloud Features Require API Key & Network:** Full abstractive Gemini summarisation and NLU refinement require a valid `GEMINI_API_KEY` and internet connection; otherwise, RecallX falls back to local extractive summarisation and rule-based intent classification.
- **Voice Hardware Dependency:** Speech-to-text requires an active system microphone and initial download of the Faster-Whisper model.

---

## 16. Future Enhancements
- Integrate lightweight local OCR (e.g., Tesseract) for scanned image PDFs and screenshots.
- Add hybrid BM25 + cross-encoder reranking for very large document collections (10,000+ files).
- Support calendar/email connectors and encrypted SQLite backup export.
- Package as a standalone Windows installer via PyInstaller.

---

## 17. Conclusion
RecallX demonstrates a complete, practical, and privacy-aware intelligent AI agent built with Python 3.11 and PySide6. By unifying local FAISS semantic vector search, persistent SQLite memory, Watchdog real-time file monitoring, and Google Gemini document intelligence within a transparent multi-step agent architecture, RecallX effectively solves the everyday problem of locating, understanding, and remembering personal workspace information.

---

## 18. References
1. Russell, S., & Norvig, P. *Artificial Intelligence: A Modern Approach* (4th ed.). Pearson.
2. Reimers, N., & Gurevych, I. (2019). *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks*. EMNLP.
3. Johnson, J., Douze, M., & Jégou, H. (2019). *Billion-scale similarity search with GPUs (FAISS)*. IEEE Transactions on Big Data.
4. Google AI for Developers. *Google Gen AI Python SDK (`google-genai`) Documentation*.
5. Qt for Python (`PySide6`) Official Documentation.
6. PyMuPDF (`pymupdf`) & `python-docx` Official Documentation.
