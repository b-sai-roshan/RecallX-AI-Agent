"""RecallX — Intelligent Personal Information Retrieval & Memory Agent entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from agent.brain import RecallXAgent
from ai.gemini_client import GeminiClient
from config.settings import get_settings
from indexing.index_manager import IndexManager
from interface.main_window import RecallXMainWindow
from memory.database import DatabaseManager
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager
from voice.speech_to_text import SpeechToTextEngine
from voice.text_to_speech import TextToSpeechEngine


def build_application_services():
    """Initialize core RecallX services cleanly separated from the UI."""
    settings = get_settings()
    db = DatabaseManager(settings.db_path)
    memory_manager = MemoryManager(db)
    search_history = SearchHistoryManager(db)
    index_manager = IndexManager(settings=settings, db=db)
    gemini_client = GeminiClient(settings=settings)
    agent = RecallXAgent(
        db=db,
        index_manager=index_manager,
        memory_manager=memory_manager,
        search_history=search_history,
        gemini_client=gemini_client,
    )
    stt_engine = SpeechToTextEngine(model_size=settings.whisper_model)
    tts_engine = TextToSpeechEngine()
    return {
        "settings": settings,
        "db": db,
        "memory_manager": memory_manager,
        "search_history": search_history,
        "index_manager": index_manager,
        "gemini_client": gemini_client,
        "agent": agent,
        "stt_engine": stt_engine,
        "tts_engine": tts_engine,
    }


def main() -> int:
    """Launch the RecallX desktop GUI application."""
    app = QApplication(sys.argv)
    app.setApplicationName("RecallX")
    app.setOrganizationName("RecallX")

    services = build_application_services()

    # Auto-approve demo_workspace on first launch so RecallX is immediately ready locally
    idx_mgr = services["index_manager"]
    demo_dir = Path(__file__).resolve().parent / "demo_workspace"
    if not idx_mgr.scanner.list_approved_folders() and demo_dir.exists():
        idx_mgr.scanner.add_approved_folder(demo_dir)

    window = RecallXMainWindow(
        settings=services["settings"],
        db=services["db"],
        index_manager=services["index_manager"],
        memory_manager=services["memory_manager"],
        search_history=services["search_history"],
        gemini_client=services["gemini_client"],
        agent=services["agent"],
        stt_engine=services["stt_engine"],
        tts_engine=services["tts_engine"],
    )
    window.show()

    # Run initial incremental scan in background shortly after UI opens
    if idx_mgr.scanner.list_approved_folders():
        QTimer.singleShot(250, lambda: window.start_indexing(rebuild=False))

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
