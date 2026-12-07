"""AI Search page with natural-language query, voice input, agent answer, and file preview."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from agent.brain import AgentResponse
from interface.styles import (
    create_page_header,
    format_bytes,
    open_file_default,
    open_in_explorer,
)
from tools.document_reader import DocumentReaderTool
from voice.speech_to_text import SpeechToTextEngine, STTResult


class SearchPage(QWidget):
    """Primary natural-language and voice search interface for RecallX."""

    query_submitted = Signal(str, bool)  # query, use_gemini
    inspect_document_requested = Signal(str)
    voice_status_changed = Signal(str)

    EXAMPLE_QUERIES = [
        "Find my notes about artificial intelligence",
        "Find the PDF I downloaded last week about machine learning",
        "I remember a file had the word architecture in it. Find it.",
        "Find my machine learning project report and summarise it",
        "Show me all documents related to my college project",
    ]

    def __init__(
        self,
        document_reader: DocumentReaderTool,
        stt_engine: SpeechToTextEngine,
    ) -> None:
        super().__init__()
        self.document_reader = document_reader
        self.stt = stt_engine
        self._current_matches: list[dict] = []
        self._selected_path: str = ""
        self._voice_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        layout.addWidget(
            create_page_header(
                "AI Search",
                "Communicate naturally with RecallX. Semantic search runs locally; Gemini enhances planning, reasoning & summaries.",
            )
        )

        # Search input row
        search_card = QFrame()
        search_card.setObjectName("Card")
        sc_layout = QVBoxLayout(search_card)
        sc_layout.setContentsMargins(14, 12, 14, 12)
        sc_layout.setSpacing(10)

        bar_row = QHBoxLayout()
        bar_row.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("HeroSearchInput")
        self.search_input.setPlaceholderText(
            "Ask RecallX... e.g. 'Find my machine learning project report and summarise it'"
        )
        self.search_input.returnPressed.connect(self._submit)

        self.mic_btn = QPushButton("Mic")
        self.mic_btn.setObjectName("MicButton")
        self.mic_btn.setProperty("recording", False)
        self.mic_btn.setMinimumHeight(40)
        self.mic_btn.setToolTip("Click to record voice command, click again to transcribe")
        self.mic_btn.clicked.connect(self._toggle_voice)

        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("PrimaryButton")
        self.search_btn.setMinimumHeight(40)
        self.search_btn.clicked.connect(self._submit)

        bar_row.addWidget(self.search_input, 1)
        bar_row.addWidget(self.mic_btn)
        bar_row.addWidget(self.search_btn)
        sc_layout.addLayout(bar_row)

        # Options + quick example chips
        opts_row = QHBoxLayout()
        self.use_gemini_chk = QCheckBox("Use Gemini AI reasoning and summaries (when online)")
        self.use_gemini_chk.setChecked(True)
        self.speak_reply_chk = QCheckBox("Read reply aloud (TTS)")
        self.speak_reply_chk.setChecked(False)
        opts_row.addWidget(self.use_gemini_chk)
        opts_row.addWidget(self.speak_reply_chk)
        opts_row.addStretch()
        sc_layout.addLayout(opts_row)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        chip_presets = [
            ("AI Notes", "Find my notes about artificial intelligence"),
            ("PDFs from Last Week", "Find the PDF I downloaded last week about machine learning"),
            ("Word 'architecture'", "I remember a file had the word architecture in it. Find it."),
            ("ML Report + Summary", "Find my machine learning project report and summarise it"),
        ]
        for label, sample in chip_presets:
            chip = QPushButton(label)
            chip.setObjectName("ChipButton")
            chip.setToolTip(sample)
            chip.clicked.connect(lambda _checked=False, q=sample: self.run_query(q))
            chips_row.addWidget(chip)
        chips_row.addStretch()
        sc_layout.addLayout(chips_row)

        layout.addWidget(search_card)

        # AI Agent Synthesized Explanation / Answer
        answer_card = QFrame()
        answer_card.setObjectName("Card")
        ans_layout = QVBoxLayout(answer_card)
        ans_layout.setContentsMargins(14, 12, 14, 12)
        ans_layout.setSpacing(6)

        ans_top = QHBoxLayout()
        ans_title = QLabel("AI Agent Response")
        ans_title.setObjectName("SectionTitle")
        self.intent_badge = QLabel("Ready")
        self.intent_badge.setObjectName("BadgeAccent")
        ans_top.addWidget(ans_title)
        ans_top.addStretch()
        ans_top.addWidget(self.intent_badge)
        ans_layout.addLayout(ans_top)

        self.answer_browser = QTextBrowser()
        self.answer_browser.setMinimumHeight(110)
        self.answer_browser.setMaximumHeight(185)
        self.answer_browser.setPlaceholderText(
            "RecallX's grounded response, matched file locations, and AI summaries will appear here."
        )
        ans_layout.addWidget(self.answer_browser)
        layout.addWidget(answer_card)

        # Bottom splitter: Search Results list (left) + File Preview & Metadata (right)
        splitter = QSplitter(Qt.Horizontal)

        results_frame = QFrame()
        results_frame.setObjectName("Card")
        res_layout = QVBoxLayout(results_frame)
        res_layout.setContentsMargins(12, 12, 12, 12)
        res_layout.setSpacing(8)
        self.results_header = QLabel("Matched Documents (0)")
        self.results_header.setObjectName("SectionTitle")
        self.results_list = QListWidget()
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results_list.setTextElideMode(Qt.ElideMiddle)
        self.results_list.currentRowChanged.connect(self._on_result_selected)
        res_layout.addWidget(self.results_header)
        res_layout.addWidget(self.results_list, 1)

        preview_frame = QFrame()
        preview_frame.setObjectName("Card")
        prev_layout = QVBoxLayout(preview_frame)
        prev_layout.setContentsMargins(14, 12, 14, 12)
        prev_layout.setSpacing(8)

        prev_top = QHBoxLayout()
        self.preview_title = QLabel("Document Preview")
        self.preview_title.setObjectName("SectionTitle")
        self.open_loc_btn = QPushButton("Show in Folder")
        self.open_loc_btn.setObjectName("SecondaryButton")
        self.open_loc_btn.setEnabled(False)
        self.open_loc_btn.clicked.connect(
            lambda: open_in_explorer(self._selected_path) if self._selected_path else None
        )
        self.open_file_btn = QPushButton("Open File")
        self.open_file_btn.setObjectName("SecondaryButton")
        self.open_file_btn.setEnabled(False)
        self.open_file_btn.clicked.connect(
            lambda: open_file_default(self._selected_path) if self._selected_path else None
        )
        self.inspect_btn = QPushButton("Document Intelligence")
        self.inspect_btn.setObjectName("PrimaryButton")
        self.inspect_btn.setEnabled(False)
        self.inspect_btn.clicked.connect(
            lambda: self.inspect_document_requested.emit(self._selected_path)
            if self._selected_path
            else None
        )

        prev_top.addWidget(self.preview_title, 1)
        prev_top.addWidget(self.open_loc_btn)
        prev_top.addWidget(self.open_file_btn)
        prev_top.addWidget(self.inspect_btn)
        prev_layout.addLayout(prev_top)

        self.preview_meta = QLabel("Select a result to inspect its path, relevance explanation, and contents.")
        self.preview_meta.setObjectName("MutedText")
        self.preview_meta.setWordWrap(True)
        prev_layout.addWidget(self.preview_meta)

        self.preview_text = QTextBrowser()
        prev_layout.addWidget(self.preview_text, 1)

        splitter.addWidget(results_frame)
        splitter.addWidget(preview_frame)
        splitter.setSizes([420, 560])
        layout.addWidget(splitter, 1)

    def run_query(self, query: str) -> None:
        self.search_input.setText(query)
        self._submit()

    def _submit(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            return
        self.search_btn.setEnabled(False)
        self.search_btn.setText("Thinking...")
        self.intent_badge.setText("Running Agent")
        self.query_submitted.emit(q, self.use_gemini_chk.isChecked())

    def set_busy(self, busy: bool) -> None:
        self.search_btn.setEnabled(not busy)
        self.search_btn.setText("Thinking..." if busy else "Search")

    def display_response(self, response: AgentResponse) -> None:
        """Render the complete AgentResponse into answer box and results list."""
        self.set_busy(False)
        mode_tag = "Gemini + Local" if response.used_gemini else "Local Engine"
        self.intent_badge.setText(f"{response.intent} • {mode_tag}")
        self.answer_browser.setMarkdown(response.final_answer)

        self._current_matches = response.matched_files or []
        self.results_list.clear()
        self.results_header.setText(
            f"Matched Documents ({len(self._current_matches)})"
        )

        for match in self._current_matches:
            txt = (
                f"{match['filename']}   [{match['relevance_pct']}% relevance]\n"
                f"{match['path']}\n"
                f"{match['explanation']}"
            )
            item = QListWidgetItem(txt)
            self.results_list.addItem(item)

        if self._current_matches:
            self.results_list.setCurrentRow(0)
        elif response.summary_result.get("path"):
            self._show_file_preview(response.summary_result["path"], explanation="Summarised document")
        else:
            self._selected_path = ""
            self.open_loc_btn.setEnabled(False)
            self.open_file_btn.setEnabled(False)
            self.inspect_btn.setEnabled(False)
            self.preview_title.setText("Document Preview")
            self.preview_meta.setText("No matching documents selected.")
            self.preview_text.clear()

    def _on_result_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._current_matches):
            return
        match = self._current_matches[row]
        self._show_file_preview(
            match["path"],
            explanation=match.get("explanation", ""),
            relevance_pct=match.get("relevance_pct"),
            size_bytes=match.get("size_bytes", 0),
        )

    def _show_file_preview(
        self,
        file_path: str,
        explanation: str = "",
        relevance_pct: float | None = None,
        size_bytes: int = 0,
    ) -> None:
        self._selected_path = file_path
        self.open_loc_btn.setEnabled(True)
        self.open_file_btn.setEnabled(True)
        self.inspect_btn.setEnabled(True)

        doc = self.document_reader.read_document(file_path, record_access=False, max_chars=15_000)
        if not doc.get("success"):
            self.preview_title.setText("Preview Unavailable")
            self.preview_meta.setText(f"Path: {file_path}")
            self.preview_text.setPlainText(doc.get("error", "Could not read file."))
            return

        rel_str = f"Relevance: {relevance_pct}% • " if relevance_pct is not None else ""
        size_str = f"Size: {format_bytes(size_bytes)} • " if size_bytes else ""
        self.preview_title.setText(doc["filename"])
        self.preview_meta.setText(
            f"{rel_str}{size_str}{explanation}\nLocation: {doc['path']}"
        )
        self.preview_text.setPlainText(doc["content"] or "(No extractable text)")

    # ------------------------------------------------------------------
    # Voice input toggle (push to start, click again to transcribe)
    # ------------------------------------------------------------------
    def _toggle_voice(self) -> None:
        from interface.workers import GenericTaskWorker

        if not self.stt.is_recording():
            ok, msg = self.stt.start_recording()
            if not ok:
                self.voice_status_changed.emit(msg)
                self.answer_browser.setPlainText(f"Voice Input Error: {msg}")
                return
            self.mic_btn.setText("Stop")
            self.mic_btn.setProperty("recording", True)
            self.mic_btn.style().polish(self.mic_btn)
            self.voice_status_changed.emit("Recording voice command... Click Stop when finished.")
        else:
            self.mic_btn.setEnabled(False)
            self.mic_btn.setText("...")
            self.mic_btn.setProperty("recording", False)
            self.mic_btn.style().polish(self.mic_btn)
            self.voice_status_changed.emit("Transcribing speech with Faster-Whisper...")

            worker = GenericTaskWorker(self.stt.stop_and_transcribe)
            worker.completed.connect(self._on_voice_transcribed)
            worker.failed.connect(self._on_voice_failed)
            self._voice_worker = worker
            worker.start()

    def _on_voice_transcribed(self, res: STTResult) -> None:
        self.mic_btn.setEnabled(True)
        self.mic_btn.setText("Mic")
        if res.success and res.text:
            self.voice_status_changed.emit(f"Voice recognized: {res.text}")
            self.run_query(res.text)
        else:
            self.voice_status_changed.emit(res.error or "Speech not recognized.")
            self.answer_browser.setPlainText(
                f"Voice Input Notice: {res.error or 'Could not recognize speech.'}"
            )

    def _on_voice_failed(self, err: str) -> None:
        self.mic_btn.setEnabled(True)
        self.mic_btn.setText("Mic")
        self.voice_status_changed.emit(f"Voice error: {err}")
