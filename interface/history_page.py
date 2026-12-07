"""Search History and Query Analytics page for RecallX."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from interface.styles import create_metric_card, create_page_header
from memory.search_history import SearchHistoryManager


class SearchHistoryPage(QWidget):
    """Displays recorded searches, query analytics, and re-run/clear controls."""

    rerun_query_requested = Signal(str)
    history_cleared = Signal()

    def __init__(self, search_history: SearchHistoryManager) -> None:
        super().__init__()
        self.search_history = search_history
        self._rows: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(
            create_page_header(
                "Search History",
                "Inspect past agent queries, detected intents, tools used, and frequent search topics.",
            ),
            1,
        )
        clear_btn = QPushButton("Clear Search History")
        clear_btn.setObjectName("DangerButton")
        clear_btn.clicked.connect(self._clear_history)
        top.addWidget(clear_btn)
        layout.addLayout(top)

        # Analytics summary row
        metrics = QHBoxLayout()
        metrics.setSpacing(14)
        c1, self.total_val, self.total_sub = create_metric_card("Total Queries", "0", "")
        c2, self.intent_val, self.intent_sub = create_metric_card("Top Intent", "—", "")
        c3, self.topic_val, self.topic_sub = create_metric_card("Top Topic", "—", "")
        for c in (c1, c2, c3):
            metrics.addWidget(c)
        layout.addLayout(metrics)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(10)

        bar = QHBoxLayout()
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter search history...")
        self.filter_input.textChanged.connect(self.refresh)
        rerun_btn = QPushButton("Re-run Selected Query")
        rerun_btn.setObjectName("PrimaryButton")
        rerun_btn.clicked.connect(self._rerun_selected)
        bar.addWidget(self.filter_input, 1)
        bar.addWidget(rerun_btn)
        c_layout.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Query", "Intent", "Tools Used", "Matches", "Latency (ms)", "Timestamp"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self._rerun_selected)
        c_layout.addWidget(self.table, 1)

        layout.addWidget(card, 1)

    def _rerun_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            self.rerun_query_requested.emit(self._rows[row]["query"])

    def _clear_history(self) -> None:
        reply = QMessageBox.warning(
            self,
            "Confirm Clear Search History",
            "Clear all recorded search history from SQLite?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.search_history.clear_history()
            self.refresh()
            self.history_cleared.emit()

    def refresh(self) -> None:
        kw = self.filter_input.text().strip()
        self._rows = (
            self.search_history.search_history(kw)
            if kw
            else self.search_history.get_recent_history(limit=150)
        )
        analysis = self.search_history.analyze_history()

        self.total_val.setText(str(analysis["total_searches"]))
        self.total_sub.setText(
            f"{analysis['successful_searches']} succeeded • avg {analysis['avg_execution_ms']} ms"
        )
        top_intents = analysis.get("top_intents", [])
        if top_intents:
            self.intent_val.setText(top_intents[0][0])
            self.intent_sub.setText(f"{top_intents[0][1]} query(s)")
        else:
            self.intent_val.setText("—")
            self.intent_sub.setText("No data yet")

        top_kw = analysis.get("top_keywords", [])
        if top_kw:
            self.topic_val.setText(top_kw[0][0])
            self.topic_sub.setText(", ".join(k for k, _ in top_kw[:4]))
        else:
            self.topic_val.setText("—")
            self.topic_sub.setText("No topics yet")

        self.table.setRowCount(len(self._rows))
        for r, item in enumerate(self._rows):
            self.table.setItem(r, 0, QTableWidgetItem(item["query"]))
            self.table.setItem(r, 1, QTableWidgetItem(item["intent"]))
            self.table.setItem(r, 2, QTableWidgetItem(item["tools_used"]))
            self.table.setItem(r, 3, QTableWidgetItem(str(item["result_count"])))
            self.table.setItem(r, 4, QTableWidgetItem(str(item["execution_time_ms"])))
            self.table.setItem(r, 5, QTableWidgetItem(item["created_at"]))
