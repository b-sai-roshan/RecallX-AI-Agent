"""Main desktop window coordinating navigation, 7 pages, live agent panel, and workers."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from agent.brain import AgentResponse, RecallXAgent
from ai.gemini_client import GeminiClient
from config.settings import Settings
from indexing.index_manager import IndexManager, IndexProgress
from interface.activity_panel import LiveAgentActivityPanel
from interface.dashboard import DashboardPage
from interface.document_page import DocumentIntelligencePage
from interface.files_page import FilesPage
from interface.history_page import SearchHistoryPage
from interface.memory_page import MemoryPage
from interface.search_page import SearchPage
from interface.settings_page import SettingsPage
from interface.styles import DARK_STYLESHEET
from interface.workers import AgentQueryWorker, IndexingWorker
from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager
from voice.speech_to_text import SpeechToTextEngine
from voice.text_to_speech import TextToSpeechEngine


class RecallXMainWindow(QMainWindow):
    """Primary PySide6 desktop application window for RecallX."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
        search_history: SearchHistoryManager,
        gemini_client: GeminiClient,
        agent: RecallXAgent,
        stt_engine: SpeechToTextEngine,
        tts_engine: TextToSpeechEngine,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.db = db
        self.index_manager = index_manager
        self.memory_manager = memory_manager
        self.search_history = search_history
        self.gemini = gemini_client
        self.agent = agent
        self.stt = stt_engine
        self.tts = tts_engine

        self._agent_worker: AgentQueryWorker | None = None
        self._index_worker: IndexingWorker | None = None

        # Restore persisted voice preferences
        tts_pref = self.memory_manager.get_preference("tts_enabled", "1")
        self.tts.enabled = tts_pref == "1"
        rate_pref = self.memory_manager.get_preference("tts_rate", "185")
        try:
            self.tts.set_rate(int(rate_pref))
        except ValueError:
            pass

        self.setWindowTitle("RecallX — Intelligent Personal Information Retrieval & Memory Agent")
        self.resize(1380, 860)
        self.setMinimumSize(1040, 680)
        self.setStyleSheet(DARK_STYLESHEET)

        self._build_ui()
        self._connect_signals()
        self.refresh_all_views()

        # Start Watchdog live monitoring for approved folders
        self.index_manager.start_watcher()
        self._update_status_bar()

        # Periodic light refresh when Watchdog updates files in background
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(8000)
        self._refresh_timer.timeout.connect(self._update_status_bar)
        self._refresh_timer.start()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left Navigation Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 16)
        sb_layout.setSpacing(6)

        brand_title = QLabel("RecallX")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("AI Memory & Retrieval Agent")
        brand_sub.setObjectName("BrandSubtitle")
        sb_layout.addWidget(brand_title)
        sb_layout.addWidget(brand_sub)
        sb_layout.addSpacing(14)

        self.stack = QStackedWidget()

        self.dashboard_page = DashboardPage(
            self.index_manager, self.memory_manager, self.search_history
        )
        self.search_page = SearchPage(self.agent.document_reader_tool, self.stt)
        self.files_page = FilesPage(self.index_manager, self.memory_manager)
        self.memory_page = MemoryPage(self.memory_manager)
        self.history_page = SearchHistoryPage(self.search_history)
        self.document_page = DocumentIntelligencePage(
            self.index_manager,
            self.agent.document_reader_tool,
            self.agent.document_summarizer_tool,
        )
        self.settings_page = SettingsPage(
            self.settings,
            self.gemini,
            self.index_manager,
            self.memory_manager,
            self.search_history,
            self.stt,
            self.tts,
        )

        pages = [
            ("Home Dashboard", self.dashboard_page),
            ("AI Search", self.search_page),
            ("My Files", self.files_page),
            ("Personal Memory", self.memory_page),
            ("Search History", self.history_page),
            ("Document Intelligence", self.document_page),
            ("Settings", self.settings_page),
        ]

        self._nav_buttons: list[QPushButton] = []
        for idx, (label, page) in enumerate(pages):
            self.stack.addWidget(page)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setProperty("active", idx == 0)
            btn.clicked.connect(lambda _c=False, i=idx: self.navigate_to(i))
            sb_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        sb_layout.addStretch(1)

        footer_lbl = QLabel("Local FAISS + SQLite\nGemini AI Integration")
        footer_lbl.setObjectName("MutedText")
        sb_layout.addWidget(footer_lbl)

        # Center + Right Activity Panel inside responsive QSplitter
        self.activity_panel = LiveAgentActivityPanel()

        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.addWidget(self.stack)
        main_splitter.addWidget(self.activity_panel)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 0)
        main_splitter.setSizes([960, 320])

        root_layout.addWidget(sidebar)
        root_layout.addWidget(main_splitter, 1)

        # Status Bar
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_msg = QLabel("Ready")
        self.gemini_status_lbl = QLabel("")
        self.index_status_lbl = QLabel("")
        status_bar.addWidget(self.status_msg, 1)
        status_bar.addPermanentWidget(self.gemini_status_lbl)
        status_bar.addPermanentWidget(self.index_status_lbl)

    def _connect_signals(self) -> None:
        # Dashboard actions
        self.dashboard_page.quick_search_requested.connect(self._run_search_from_anywhere)
        self.dashboard_page.add_folder_requested.connect(self._open_add_folder)
        self.dashboard_page.reindex_requested.connect(lambda: self.start_indexing(rebuild=False))
        self.dashboard_page.open_document_requested.connect(self._open_document_intelligence)

        # Search page
        self.search_page.query_submitted.connect(self.execute_agent_query)
        self.search_page.inspect_document_requested.connect(self._open_document_intelligence)
        self.search_page.voice_status_changed.connect(self.status_msg.setText)

        # Files page
        self.files_page.reindex_requested.connect(lambda: self.start_indexing(rebuild=False))
        self.files_page.inspect_document_requested.connect(self._open_document_intelligence)
        self.files_page.folders_changed.connect(self.refresh_all_views)

        # Memory & History pages
        self.memory_page.memory_changed.connect(self.dashboard_page.refresh)
        self.history_page.rerun_query_requested.connect(self._run_search_from_anywhere)
        self.history_page.history_cleared.connect(self.dashboard_page.refresh)

        # Settings page
        self.settings_page.data_changed.connect(self.refresh_all_views)
        self.settings_page.rebuild_index_requested.connect(
            lambda: self.start_indexing(rebuild=True)
        )

    def navigate_to(self, index: int) -> None:
        """Switch main stack page and update active sidebar highlight."""
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().polish(btn)

        # Refresh destination page on visit
        widget = self.stack.currentWidget()
        if hasattr(widget, "refresh"):
            widget.refresh()

    def refresh_all_views(self) -> None:
        self.dashboard_page.refresh()
        self.files_page.refresh()
        self.memory_page.refresh()
        self.history_page.refresh()
        self.document_page.refresh()
        self.settings_page.refresh()
        self._update_status_bar()

    def _update_status_bar(self) -> None:
        stats = self.index_manager.get_index_stats()
        gem_ok = self.gemini.is_available()
        self.gemini_status_lbl.setText(
            f"Gemini: {'Configured (' + self.settings.gemini_model + ')' if gem_ok else 'Offline Mode'}"
        )
        self.index_status_lbl.setText(
            f"  |  Indexed: {stats['total_files']} file(s) ({stats['total_vectors']} vectors)"
        )

    def _open_add_folder(self) -> None:
        self.navigate_to(2)  # My Files
        self.files_page.add_folder_dialog()

    def _open_document_intelligence(self, file_path: str) -> None:
        self.navigate_to(5)  # Document Intelligence
        self.document_page.load_document(file_path)

    def _run_search_from_anywhere(self, query: str) -> None:
        self.navigate_to(1)  # AI Search
        self.search_page.run_query(query)

    # ------------------------------------------------------------------
    # Background Agent Execution
    # ------------------------------------------------------------------
    def execute_agent_query(self, query: str, use_gemini: bool) -> None:
        if self._agent_worker is not None and self._agent_worker.isRunning():
            self.status_msg.setText("Agent is currently finishing the previous task...")
            return

        self.activity_panel.start_task(query)
        self.status_msg.setText(f"RecallX Agent processing: {query}")

        worker = AgentQueryWorker(
            agent=self.agent,
            query=query,
            selected_file=None,
            use_gemini=use_gemini,
        )
        worker.trace_event.connect(self.activity_panel.push_trace_event)
        worker.completed.connect(self._on_agent_completed)
        worker.failed.connect(self._on_agent_failed)
        self._agent_worker = worker
        worker.start()

    def _on_agent_completed(self, response: AgentResponse) -> None:
        self.activity_panel.finish_task(response)
        self.search_page.display_response(response)
        self.dashboard_page.refresh()
        self.history_page.refresh()
        self.memory_page.refresh()
        self._update_status_bar()
        self.status_msg.setText(
            f"Completed '{response.intent}' in {response.execution_time_ms:.0f} ms."
        )
        if self.search_page.speak_reply_chk.isChecked():
            self.tts.speak(response.final_answer)

    def _on_agent_failed(self, err: str) -> None:
        self.search_page.set_busy(False)
        self.activity_panel.fail_task(err)
        self.status_msg.setText(f"Agent error: {err}")

    # ------------------------------------------------------------------
    # Background Indexing Execution
    # ------------------------------------------------------------------
    def start_indexing(self, rebuild: bool = False) -> None:
        if self._index_worker is not None and self._index_worker.isRunning():
            self.status_msg.setText("Indexing is already in progress...")
            return

        self.status_msg.setText("Rebuilding index..." if rebuild else "Scanning approved folders...")
        worker = IndexingWorker(self.index_manager, rebuild=rebuild, force=rebuild)
        worker.progress_updated.connect(self._on_index_progress)
        worker.completed.connect(self._on_index_completed)
        worker.failed.connect(self._on_index_failed)
        self._index_worker = worker
        worker.start()

    def _on_index_progress(self, progress: IndexProgress) -> None:
        self.dashboard_page.update_indexing_progress(progress)

    def _on_index_completed(self, progress: IndexProgress) -> None:
        self.dashboard_page.update_indexing_progress(progress)
        self.refresh_all_views()
        self.status_msg.setText(
            f"Indexing complete: {progress.indexed_count} indexed, "
            f"{progress.skipped_count} unchanged, {progress.failed_count} failed."
        )

    def _on_index_failed(self, err: str) -> None:
        self.dashboard_page.scan_btn.setEnabled(True)
        self.status_msg.setText(f"Indexing error: {err}")

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop Watchdog, TTS worker, and SQLite cleanly on exit."""
        self._refresh_timer.stop()
        self.index_manager.stop_watcher()
        self.tts.shutdown()
        self.db.close()
        super().closeEvent(event)
