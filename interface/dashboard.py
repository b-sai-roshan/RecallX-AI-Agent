"""Home Dashboard (Search Intelligence Dashboard) for RecallX."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from indexing.index_manager import IndexManager, IndexProgress
from interface.styles import create_metric_card, create_page_header, format_bytes
from memory.memory_manager import MemoryManager
from memory.search_history import SearchHistoryManager


class DashboardPage(QWidget):
    """Displays workspace metrics, supported file types, recent/frequent files, and quick actions."""

    quick_search_requested = Signal(str)
    add_folder_requested = Signal()
    reindex_requested = Signal()
    open_document_requested = Signal(str)

    def __init__(
        self,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
        search_history: SearchHistoryManager,
    ) -> None:
        super().__init__()
        self.index_manager = index_manager
        self.memory_manager = memory_manager
        self.search_history = search_history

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
        layout.setSpacing(18)

        # Header + action buttons
        top_row = QHBoxLayout()
        top_row.addWidget(
            create_page_header(
                "Home Dashboard",
                "Search intelligence overview across your approved workspace, local vector index, and personal memory.",
            ),
            1,
        )
        add_btn = QPushButton("+ Add Approved Folder")
        add_btn.setObjectName("SecondaryButton")
        add_btn.clicked.connect(self.add_folder_requested.emit)

        scan_btn = QPushButton("Scan & Index Now")
        scan_btn.setObjectName("PrimaryButton")
        scan_btn.clicked.connect(self.reindex_requested.emit)
        self.scan_btn = scan_btn

        top_row.addWidget(add_btn)
        top_row.addWidget(scan_btn)
        layout.addLayout(top_row)

        # Quick natural-language search hero card
        hero = QFrame()
        hero.setObjectName("Card")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(16, 14, 16, 14)
        hero_layout.setSpacing(10)

        self.quick_input = QLineEdit()
        self.quick_input.setObjectName("HeroSearchInput")
        self.quick_input.setPlaceholderText(
            "Ask RecallX anything... e.g. 'Find my machine learning notes and summarise them'"
        )
        self.quick_input.returnPressed.connect(self._emit_quick_search)

        go_btn = QPushButton("Ask RecallX")
        go_btn.setObjectName("PrimaryButton")
        go_btn.setMinimumHeight(40)
        go_btn.clicked.connect(self._emit_quick_search)

        hero_layout.addWidget(self.quick_input, 1)
        hero_layout.addWidget(go_btn)
        layout.addWidget(hero)

        # KPI metrics row
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(14)
        card1, self.files_val, self.files_sub = create_metric_card(
            "Total Indexed Files", "0", "0 approved folders"
        )
        card2, self.types_val, self.types_sub = create_metric_card(
            "Supported Formats", "0", "No files indexed yet"
        )
        card3, self.mem_val, self.mem_sub = create_metric_card(
            "Memory Statistics", "0", "0 saved preferences"
        )
        card4, self.search_val, self.search_sub = create_metric_card(
            "Search History", "0", "Avg latency: 0 ms"
        )
        for c in (card1, card2, card3, card4):
            metrics_row.addWidget(c)
        layout.addLayout(metrics_row)

        # Indexing Status card
        status_card = QFrame()
        status_card.setObjectName("Card")
        st_layout = QVBoxLayout(status_card)
        st_layout.setContentsMargins(16, 14, 16, 14)
        st_layout.setSpacing(8)

        st_top = QHBoxLayout()
        st_title = QLabel("Indexing & Live Monitor Status")
        st_title.setObjectName("SectionTitle")
        self.watcher_badge = QLabel("Watcher: Inactive")
        self.watcher_badge.setObjectName("BadgeAccent")
        st_top.addWidget(st_title)
        st_top.addStretch()
        st_top.addWidget(self.watcher_badge)
        st_layout.addLayout(st_top)

        self.index_status_lbl = QLabel("Ready to scan user-approved folders.")
        self.index_status_lbl.setObjectName("MutedText")
        self.index_progress = QProgressBar()
        self.index_progress.setValue(100)
        self.index_progress.setFormat("Idle")

        st_layout.addWidget(self.index_status_lbl)
        st_layout.addWidget(self.index_progress)
        layout.addWidget(status_card)

        # Three-column insight lists: Recent Indexed, Frequently Accessed, Recent Searches
        lists_row = QHBoxLayout()
        lists_row.setSpacing(14)

        self.recent_files_list = self._build_list_card(
            lists_row, "Recently Indexed Documents", self._on_file_double_clicked
        )
        self.frequent_files_list = self._build_list_card(
            lists_row, "Frequently Accessed Files", self._on_file_double_clicked
        )
        self.recent_history_list = self._build_list_card(
            lists_row, "Recent Search History", self._on_history_double_clicked
        )
        layout.addLayout(lists_row, 1)

    def _build_list_card(
        self, parent_layout: QHBoxLayout, title: str, dbl_handler
    ) -> QListWidget:
        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)

        lbl = QLabel(title)
        lbl.setObjectName("SectionTitle")
        v.addWidget(lbl)

        lw = QListWidget()
        lw.setMinimumHeight(210)
        lw.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lw.setTextElideMode(Qt.ElideMiddle)
        lw.itemDoubleClicked.connect(dbl_handler)
        v.addWidget(lw, 1)

        parent_layout.addWidget(card, 1)
        return lw

    def _emit_quick_search(self) -> None:
        q = self.quick_input.text().strip()
        if q:
            self.quick_search_requested.emit(q)

    def _on_file_double_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.UserRole)
        if path:
            self.open_document_requested.emit(str(path))

    def _on_history_double_clicked(self, item: QListWidgetItem) -> None:
        query = item.data(Qt.UserRole)
        if query:
            self.quick_search_requested.emit(str(query))

    def update_indexing_progress(self, progress: IndexProgress) -> None:
        total = max(1, progress.total_files)
        pct = int((progress.processed_files / total) * 100) if progress.total_files else 100
        self.index_progress.setValue(pct)
        if progress.status == "running":
            self.scan_btn.setEnabled(False)
            self.index_progress.setFormat(
                f"Indexing {progress.processed_files}/{progress.total_files} ({pct}%)"
            )
            self.index_status_lbl.setText(
                f"Processing: {progress.current_file or 'Scanning...'}"
            )
        else:
            self.scan_btn.setEnabled(True)
            self.index_progress.setValue(100)
            self.index_progress.setFormat("Up to date")
            self.index_status_lbl.setText(
                f"Last scan complete: {progress.indexed_count} indexed/updated, "
                f"{progress.skipped_count} unchanged, {progress.removed_count} pruned, "
                f"{progress.failed_count} failed."
            )
            self.refresh()

    def refresh(self) -> None:
        """Reload all dashboard statistics and lists from SQLite/FAISS."""
        stats = self.index_manager.get_index_stats()
        mem_stats = self.memory_manager.get_memory_stats()
        hist_stats = self.search_history.analyze_history()

        self.files_val.setText(str(stats["total_files"]))
        self.files_sub.setText(
            f"{stats['approved_folders_count']} approved folder(s) • "
            f"{stats['total_vectors']} vectors • {format_bytes(stats['total_bytes'])}"
        )

        by_ext = stats.get("by_extension", {})
        self.types_val.setText(str(len(by_ext)))
        if by_ext:
            top_ext = ", ".join(f"{ext} ({cnt})" for ext, cnt in list(by_ext.items())[:4])
            self.types_sub.setText(top_ext)
        else:
            self.types_sub.setText("Supports PDF, DOCX, TXT, MD, CSV, JSON")

        self.mem_val.setText(str(mem_stats["total_memories"]))
        cats = mem_stats.get("by_category", {})
        cat_txt = ", ".join(f"{k}: {v}" for k, v in cats.items()) or "No entries yet"
        self.mem_sub.setText(
            f"{cat_txt} • {mem_stats['total_preferences']} preference(s)"
        )

        self.search_val.setText(str(hist_stats["total_searches"]))
        self.search_sub.setText(
            f"Avg latency: {hist_stats['avg_execution_ms']} ms • "
            f"{hist_stats['successful_searches']} succeeded"
        )

        if stats.get("watcher_active"):
            self.watcher_badge.setText("Watchdog: Active")
            self.watcher_badge.setObjectName("BadgeOk")
        else:
            self.watcher_badge.setText("Watchdog: Inactive")
            self.watcher_badge.setObjectName("BadgeWarn")
        self.watcher_badge.style().polish(self.watcher_badge)

        # Populate recent files
        self.recent_files_list.clear()
        for f in stats.get("recent_files", []):
            item = QListWidgetItem(
                f"{f['filename']}  [{f['extension']}]\n{f['path']}"
            )
            item.setData(Qt.UserRole, f["path"])
            item.setToolTip("Double-click to inspect in Document Intelligence")
            self.recent_files_list.addItem(item)
        if self.recent_files_list.count() == 0:
            self.recent_files_list.addItem("No indexed documents yet.")

        # Populate frequently accessed files
        self.frequent_files_list.clear()
        for f in self.memory_manager.get_frequently_accessed_files(limit=8):
            item = QListWidgetItem(
                f"{f['filename']}  ({f['access_count']} opens)\n{f['path']}"
            )
            item.setData(Qt.UserRole, f["path"])
            item.setToolTip("Double-click to inspect in Document Intelligence")
            self.frequent_files_list.addItem(item)
        if self.frequent_files_list.count() == 0:
            self.frequent_files_list.addItem("No file access history yet.")

        # Populate recent searches
        self.recent_history_list.clear()
        for h in self.search_history.get_recent_history(limit=8):
            item = QListWidgetItem(
                f"{h['query']}\nIntent: {h['intent']} • {h['result_count']} match(es)"
            )
            item.setData(Qt.UserRole, h["query"])
            item.setToolTip("Double-click to run this search again")
            self.recent_history_list.addItem(item)
        if self.recent_history_list.count() == 0:
            self.recent_history_list.addItem("No searches recorded yet.")
