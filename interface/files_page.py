"""My Files page for managing approved folders and browsing indexed documents."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from indexing.index_manager import IndexManager
from interface.styles import create_page_header, format_bytes, open_in_explorer
from memory.memory_manager import MemoryManager


class FilesPage(QWidget):
    """Manage user-approved folders and inspect/filter all indexed files."""

    reindex_requested = Signal()
    inspect_document_requested = Signal(str)
    folders_changed = Signal()

    def __init__(
        self,
        index_manager: IndexManager,
        memory_manager: MemoryManager,
    ) -> None:
        super().__init__()
        self.index_manager = index_manager
        self.memory_manager = memory_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(
            create_page_header(
                "My Files & Approved Folders",
                "RecallX strictly scans only folders you explicitly approve. Original documents are never modified or deleted.",
            ),
            1,
        )
        add_btn = QPushButton("+ Approve Folder")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_folder_dialog)

        scan_btn = QPushButton("Re-scan Approved Folders")
        scan_btn.setObjectName("SecondaryButton")
        scan_btn.clicked.connect(self.reindex_requested.emit)

        top.addWidget(add_btn)
        top.addWidget(scan_btn)
        layout.addLayout(top)

        # Approved Folders Card
        folders_card = QFrame()
        folders_card.setObjectName("Card")
        fl_layout = QVBoxLayout(folders_card)
        fl_layout.setContentsMargins(14, 12, 14, 12)
        fl_layout.setSpacing(8)

        fl_hdr = QHBoxLayout()
        fl_title = QLabel("Approved Directories")
        fl_title.setObjectName("SectionTitle")
        remove_folder_btn = QPushButton("Remove Selected Folder")
        remove_folder_btn.setObjectName("DangerButton")
        remove_folder_btn.clicked.connect(self._remove_selected_folder)
        fl_hdr.addWidget(fl_title)
        fl_hdr.addStretch()
        fl_hdr.addWidget(remove_folder_btn)
        fl_layout.addLayout(fl_hdr)

        self.folders_list = QListWidget()
        self.folders_list.setMaximumHeight(115)
        fl_layout.addWidget(self.folders_list)
        layout.addWidget(folders_card)

        # Indexed Files Table Card
        table_card = QFrame()
        table_card.setObjectName("Card")
        tb_layout = QVBoxLayout(table_card)
        tb_layout.setContentsMargins(14, 12, 14, 12)
        tb_layout.setSpacing(10)

        filter_row = QHBoxLayout()
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter indexed files by name or path...")
        self.filter_input.textChanged.connect(self.refresh_files_table)

        self.ext_combo = QComboBox()
        self.ext_combo.addItem("All Types", "all")
        for ext in sorted(self.index_manager.settings.supported_extensions):
            self.ext_combo.addItem(ext, ext)
        self.ext_combo.currentIndexChanged.connect(self.refresh_files_table)

        inspect_btn = QPushButton("Open in Document Intelligence")
        inspect_btn.setObjectName("PrimaryButton")
        inspect_btn.clicked.connect(self._inspect_selected)

        note_btn = QPushButton("+ Add Memory Note/Tag")
        note_btn.setObjectName("SecondaryButton")
        note_btn.clicked.connect(self._add_note_for_selected)

        explorer_btn = QPushButton("Show in Folder")
        explorer_btn.setObjectName("SecondaryButton")
        explorer_btn.clicked.connect(self._open_selected_in_explorer)

        filter_row.addWidget(self.filter_input, 1)
        filter_row.addWidget(self.ext_combo)
        filter_row.addWidget(inspect_btn)
        filter_row.addWidget(note_btn)
        filter_row.addWidget(explorer_btn)
        tb_layout.addLayout(filter_row)

        self.files_table = QTableWidget(0, 6)
        self.files_table.setHorizontalHeaderLabels(
            ["Filename", "Type", "Size", "Chunks", "Status", "Location"]
        )
        self.files_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.files_table.setSelectionMode(QTableWidget.SingleSelection)
        self.files_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.files_table.setAlternatingRowColors(True)
        self.files_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.files_table.setColumnWidth(0, 195)
        self.files_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.files_table.doubleClicked.connect(self._inspect_selected)
        tb_layout.addWidget(self.files_table, 1)

        layout.addWidget(table_card, 1)

    def add_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Select Folder to Approve for RecallX"
        )
        if not folder:
            return
        try:
            self.index_manager.scanner.add_approved_folder(folder)
            self.index_manager.restart_watcher()
            self.refresh()
            self.folders_changed.emit()
            self.reindex_requested.emit()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Folder", str(exc))

    def _remove_selected_folder(self) -> None:
        item = self.folders_list.currentItem()
        if not item:
            return
        folder_path = item.data(Qt.UserRole)
        if not folder_path:
            return
        reply = QMessageBox.question(
            self,
            "Remove Approved Folder",
            f"Remove '{folder_path}' from RecallX?\n"
            "(Only removes index entries; your files on disk will NOT be touched.)",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.index_manager.remove_folder_and_prune(folder_path)
            self.refresh()
            self.folders_changed.emit()

    def _selected_file_path(self) -> str:
        row = self.files_table.currentRow()
        if row < 0:
            return ""
        item = self.files_table.item(row, 5)
        return item.text() if item else ""

    def _inspect_selected(self) -> None:
        path = self._selected_file_path()
        if path:
            self.inspect_document_requested.emit(path)

    def _open_selected_in_explorer(self) -> None:
        path = self._selected_file_path()
        if path:
            open_in_explorer(path)

    def _add_note_for_selected(self) -> None:
        path = self._selected_file_path()
        if not path:
            QMessageBox.information(self, "Select File", "Please select an indexed file first.")
            return
        note, ok = QInputDialog.getText(
            self,
            "Add Personal Memory Note",
            f"Enter a description or tag note for:\n{path}",
        )
        if ok and note.strip():
            self.memory_manager.add_memory(
                content=note.strip(),
                category="file_note",
                related_file_path=path,
                importance=3,
            )
            QMessageBox.information(self, "Saved", "File note saved to Personal Memory.")

    def refresh_files_table(self) -> None:
        ext = self.ext_combo.currentData() or "all"
        text = self.filter_input.text().strip()
        files = self.index_manager.list_indexed_files(
            extension_filter=ext, name_filter=text
        )
        self.files_table.setRowCount(len(files))
        for r, f in enumerate(files):
            self.files_table.setItem(r, 0, QTableWidgetItem(f["filename"]))
            self.files_table.setItem(r, 1, QTableWidgetItem(f["extension"]))
            self.files_table.setItem(r, 2, QTableWidgetItem(format_bytes(f["size_bytes"])))
            self.files_table.setItem(r, 3, QTableWidgetItem(str(f["chunk_count"])))
            status_text = f["status"] if not f["error_message"] else f"{f['status']}: {f['error_message'][:40]}"
            self.files_table.setItem(r, 4, QTableWidgetItem(status_text))
            self.files_table.setItem(r, 5, QTableWidgetItem(f["path"]))

    def refresh(self) -> None:
        self.folders_list.clear()
        folders = self.index_manager.scanner.list_approved_folders()
        for f in folders:
            last = f.get("last_scanned_at") or "Not scanned yet"
            item = QListWidgetItem(f"{f['path']}   (Last scanned: {last})")
            item.setData(Qt.UserRole, f["path"])
            self.folders_list.addItem(item)
        if not folders:
            self.folders_list.addItem("No approved folders added yet. Click '+ Approve Folder' to begin.")
        self.refresh_files_table()
