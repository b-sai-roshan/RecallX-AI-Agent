"""Qt background worker threads for non-blocking agent, indexing, Gemini, and voice operations."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class AgentQueryWorker(QThread):
    """Runs RecallXAgent.process_query in a background thread with live trace signals."""

    trace_event = Signal(object)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        agent: Any,
        query: str,
        selected_file: str | None = None,
        use_gemini: bool = True,
    ) -> None:
        super().__init__()
        self.agent = agent
        self.query = query
        self.selected_file = selected_file
        self.use_gemini = use_gemini

    def run(self) -> None:
        try:
            response = self.agent.process_query(
                self.query,
                selected_file=self.selected_file,
                use_gemini=self.use_gemini,
                trace_callback=lambda evt: self.trace_event.emit(evt),
            )
            self.completed.emit(response)
        except Exception as exc:
            self.failed.emit(str(exc))


class IndexingWorker(QThread):
    """Runs folder indexing or index rebuild in a background thread."""

    progress_updated = Signal(object)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        index_manager: Any,
        rebuild: bool = False,
        force: bool = False,
    ) -> None:
        super().__init__()
        self.index_manager = index_manager
        self.rebuild = rebuild
        self.force = force

    def run(self) -> None:
        try:
            cb = lambda prog: self.progress_updated.emit(prog)
            if self.rebuild:
                result = self.index_manager.rebuild_index(progress_callback=cb)
            else:
                result = self.index_manager.index_all_approved(
                    force=self.force, progress_callback=cb
                )
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class GenericTaskWorker(QThread):
    """Runs a callable in a background thread and emits result or error."""

    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            res = self.fn()
            self.completed.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))
