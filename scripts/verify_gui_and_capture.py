"""Launches the real RecallX PySide6 GUI, runs a realistic demo workflow, and captures screenshots."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from interface.main_window import RecallXMainWindow
from main import build_application_services


def _pump_events(app: QApplication, seconds: float = 0.25) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def main() -> int:
    screenshots_dir = ROOT_DIR / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    demo_dir = ROOT_DIR / "demo_workspace"

    app = QApplication(sys.argv)
    app.setApplicationName("RecallX")

    services = build_application_services()
    idx = services["index_manager"]
    mem = services["memory_manager"]
    agent = services["agent"]

    # Approve demo_workspace and index files
    idx.scanner.add_approved_folder(demo_dir)
    idx.index_all_approved()

    # Seed realistic personal memories if empty
    if not mem.list_memories():
        mem.add_memory(
            content="BTAM531 AI CIA-3 submission deadline is 7 December 2026.",
            category="fact",
            key="Course Deadline",
            tags="btam531, cia3, deadline",
            importance=5,
        )
        mem.add_memory(
            content="Prefer concise bullet-point summaries for PDF reports.",
            category="preference",
            key="Summary Style",
            tags="preferences, summaries",
            importance=4,
        )
        mem.add_memory(
            content="Primary lecture & project notes for Artificial Intelligence course.",
            category="file_note",
            key="Course Notes",
            related_file_path=str((demo_dir / "AI_Project_Notes.pdf").resolve()),
            tags="ai, notes, pdf",
            importance=4,
        )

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
    _pump_events(app, 0.5)

    # Run realistic queries directly through the live agent + populate UI
    queries = [
        "Find my notes about artificial intelligence",
        "I remember a file had the word architecture in it. Find it.",
        "Find my machine learning project report and summarise it.",
    ]
    last_response = None
    for q in queries:
        window.activity_panel.start_task(q)
        last_response = agent.process_query(
            q,
            use_gemini=False,
            trace_callback=lambda evt: window.activity_panel.push_trace_event(evt),
        )
        window.activity_panel.finish_task(last_response)

    if last_response is not None:
        window.search_page.search_input.setText(last_response.query)
        window.search_page.display_response(last_response)

    window.refresh_all_views()
    _pump_events(app, 0.4)

    # 1. Home Dashboard
    window.navigate_to(0)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "01_home_dashboard.png"))

    # 2. AI Search (with multi-step trace & summary result)
    window.navigate_to(1)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "02_ai_search.png"))

    # 3. My Files
    window.navigate_to(2)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "03_my_files.png"))

    # 4. Personal Memory
    window.navigate_to(3)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "04_personal_memory.png"))

    # 5. Search History
    window.navigate_to(4)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "05_search_history.png"))

    # 6. Document Intelligence (load Machine_Learning_Report.pdf)
    window.navigate_to(5)
    window.document_page.load_document(str((demo_dir / "Machine_Learning_Report.pdf").resolve()))
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "06_document_intelligence.png"))

    # 7. Settings
    window.navigate_to(6)
    _pump_events(app, 0.3)
    window.grab().save(str(screenshots_dir / "07_settings.png"))

    window.close()
    _pump_events(app, 0.2)
    print(f"Captured 7 screenshots in: {screenshots_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
