"""Settings, API status, voice config, privacy controls, and safety rules page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ai.gemini_client import GeminiClient, GeminiResult
from config.settings import Settings
from indexing.index_manager import IndexManager
from interface.styles import create_page_header
from interface.workers import GenericTaskWorker
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager
from voice.speech_to_text import SpeechToTextEngine
from voice.text_to_speech import TextToSpeechEngine


class SettingsPage(QWidget):
    """Configuration, connection testing, voice controls, and privacy management."""

    data_changed = Signal()
    rebuild_index_requested = Signal()

    def __init__(
        self,
        settings: Settings,
        gemini_client: GeminiClient,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
        search_history: SearchHistoryManager,
        stt_engine: SpeechToTextEngine,
        tts_engine: TextToSpeechEngine,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.gemini = gemini_client
        self.index_manager = index_manager
        self.memory_manager = memory_manager
        self.search_history = search_history
        self.stt = stt_engine
        self.tts = tts_engine
        self._worker: GenericTaskWorker | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(16)

        layout.addWidget(
            create_page_header(
                "Settings & Privacy",
                "Manage Gemini API status, local AI models, optional voice interaction, and data privacy controls.",
            )
        )

        # Gemini API & Models card (never exposes raw API key)
        api_card = QFrame()
        api_card.setObjectName("Card")
        api_layout = QVBoxLayout(api_card)
        api_layout.setContentsMargins(16, 14, 16, 14)
        api_layout.setSpacing(8)

        api_title = QLabel("Google Gemini & Local Model Configuration")
        api_title.setObjectName("SectionTitle")
        api_layout.addWidget(api_title)

        self.api_status_lbl = QLabel()
        self.models_lbl = QLabel()
        self.models_lbl.setObjectName("MutedText")
        self.models_lbl.setWordWrap(True)

        btn_row = QHBoxLayout()
        self.test_api_btn = QPushButton("Test Gemini Connection")
        self.test_api_btn.setObjectName("PrimaryButton")
        self.test_api_btn.clicked.connect(self._test_gemini)

        reload_env_btn = QPushButton("Reload .env")
        reload_env_btn.setObjectName("SecondaryButton")
        reload_env_btn.clicked.connect(self._reload_env)

        self.api_test_result = QLabel("")
        self.api_test_result.setObjectName("MutedText")
        self.api_test_result.setWordWrap(True)

        btn_row.addWidget(self.test_api_btn)
        btn_row.addWidget(reload_env_btn)
        btn_row.addWidget(self.api_test_result, 1)

        api_layout.addWidget(self.api_status_lbl)
        api_layout.addWidget(self.models_lbl)
        api_layout.addLayout(btn_row)
        layout.addWidget(api_card)

        # Voice Interaction card
        voice_card = QFrame()
        voice_card.setObjectName("Card")
        v_layout = QVBoxLayout(voice_card)
        v_layout.setContentsMargins(16, 14, 16, 14)
        v_layout.setSpacing(10)

        v_title = QLabel("Voice Interaction (Optional)")
        v_title.setObjectName("SectionTitle")
        v_layout.addWidget(v_title)

        self.tts_enable_chk = QCheckBox("Enable Text-to-Speech responses (pyttsx3)")
        self.tts_enable_chk.setChecked(self.tts.enabled)
        self.tts_enable_chk.toggled.connect(self._on_tts_toggled)

        rate_row = QHBoxLayout()
        rate_row.addWidget(QLabel("TTS Speech Rate (WPM):"))
        self.rate_spin = QSpinBox()
        self.rate_spin.setRange(110, 280)
        self.rate_spin.setValue(self.tts.rate)
        self.rate_spin.valueChanged.connect(self._on_rate_changed)
        test_tts_btn = QPushButton("Test Voice Output")
        test_tts_btn.setObjectName("SecondaryButton")
        test_tts_btn.clicked.connect(
            lambda: self.tts.speak("RecallX voice output is active and ready.")
        )
        test_mic_btn = QPushButton("Check Microphone")
        test_mic_btn.setObjectName("SecondaryButton")
        test_mic_btn.clicked.connect(self._check_mic)
        rate_row.addWidget(self.rate_spin)
        rate_row.addWidget(test_tts_btn)
        rate_row.addWidget(test_mic_btn)
        rate_row.addStretch()

        self.voice_info_lbl = QLabel("")
        self.voice_info_lbl.setObjectName("MutedText")
        self.voice_info_lbl.setWordWrap(True)

        v_layout.addWidget(self.tts_enable_chk)
        v_layout.addLayout(rate_row)
        v_layout.addWidget(self.voice_info_lbl)
        layout.addWidget(voice_card)

        # Privacy & Maintenance card
        priv_card = QFrame()
        priv_card.setObjectName("Card")
        p_layout = QVBoxLayout(priv_card)
        p_layout.setContentsMargins(16, 14, 16, 14)
        p_layout.setSpacing(10)

        p_title = QLabel("Privacy, Data & Index Maintenance")
        p_title.setObjectName("SectionTitle")
        p_layout.addWidget(p_title)

        p_btns = QHBoxLayout()
        rebuild_btn = QPushButton("Rebuild Vector Index")
        rebuild_btn.setObjectName("SecondaryButton")
        rebuild_btn.clicked.connect(self._confirm_rebuild)

        clear_hist_btn = QPushButton("Clear Search History")
        clear_hist_btn.setObjectName("DangerButton")
        clear_hist_btn.clicked.connect(self._confirm_clear_history)

        clear_mem_btn = QPushButton("Clear Personal Memory")
        clear_mem_btn.setObjectName("DangerButton")
        clear_mem_btn.clicked.connect(self._confirm_clear_memory)

        p_btns.addWidget(rebuild_btn)
        p_btns.addWidget(clear_hist_btn)
        p_btns.addWidget(clear_mem_btn)
        p_btns.addStretch()
        p_layout.addLayout(p_btns)

        safety_lbl = QLabel(
            "Safety & Privacy Guarantees:\n"
            "• Only folders you explicitly approve are scanned; original files are never modified or deleted.\n"
            "• Personal memory, search history, and FAISS vector indices stay strictly in local SQLite/disk storage.\n"
            "• API keys are loaded solely from .env and never displayed in the interface or logs.\n"
            "• Document contents are isolated as untrusted data during AI summarisation and Q&A."
        )
        safety_lbl.setObjectName("MutedText")
        safety_lbl.setWordWrap(True)
        p_layout.addWidget(safety_lbl)
        layout.addWidget(priv_card)
        layout.addStretch(1)

        self.refresh()

    def refresh(self) -> None:
        self.api_status_lbl.setText(
            f"Gemini API Key Status: {self.settings.get_masked_api_key_status()}"
        )
        self.models_lbl.setText(
            f"Gemini Model: {self.settings.gemini_model}  •  "
            f"Embedding Model: {self.settings.embedding_model}  •  "
            f"Whisper Model: {self.settings.whisper_model}"
        )
        mic_ok, mic_msg = self.stt.check_microphone()
        self.voice_info_lbl.setText(
            f"{self.tts.get_status_message()}  |  {mic_msg}"
        )

    def _reload_env(self) -> None:
        self.settings.reload_env()
        self.refresh()
        self.data_changed.emit()

    def _test_gemini(self) -> None:
        self.test_api_btn.setEnabled(False)
        self.api_test_result.setText("Testing Gemini API connection...")
        worker = GenericTaskWorker(self.gemini.test_connection)
        worker.completed.connect(self._on_test_done)
        worker.failed.connect(self._on_test_fail)
        self._worker = worker
        worker.start()

    def _on_test_done(self, res: GeminiResult) -> None:
        self.test_api_btn.setEnabled(True)
        if res.success:
            self.api_test_result.setText(
                f"Connected successfully ({self.settings.gemini_model}): {res.text}"
            )
            self.api_test_result.setStyleSheet("color: #34D399;")
        else:
            self.api_test_result.setText(f"Connection check: {res.error}")
            self.api_test_result.setStyleSheet("color: #FBBF24;")

    def _on_test_fail(self, err: str) -> None:
        self.test_api_btn.setEnabled(True)
        self.api_test_result.setText(f"Error: {err}")
        self.api_test_result.setStyleSheet("color: #FCA5A5;")

    def _on_tts_toggled(self, checked: bool) -> None:
        self.tts.enabled = checked
        self.memory_manager.set_preference("tts_enabled", "1" if checked else "0")

    def _on_rate_changed(self, value: int) -> None:
        self.tts.set_rate(value)
        self.memory_manager.set_preference("tts_rate", str(value))

    def _check_mic(self) -> None:
        ok, msg = self.stt.check_microphone()
        QMessageBox.information(
            self, "Microphone Check", msg if ok else f"Notice: {msg}"
        )

    def _confirm_rebuild(self) -> None:
        reply = QMessageBox.question(
            self,
            "Rebuild Vector Index",
            "Re-extract and re-embed all files in your approved folders?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.rebuild_index_requested.emit()

    def _confirm_clear_history(self) -> None:
        reply = QMessageBox.warning(
            self,
            "Confirm Clear History",
            "Delete all search history records?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.search_history.clear_history()
            self.data_changed.emit()

    def _confirm_clear_memory(self) -> None:
        reply = QMessageBox.warning(
            self,
            "Confirm Clear Memory",
            "Delete all personal memories?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.memory_manager.clear_memories()
            self.data_changed.emit()
