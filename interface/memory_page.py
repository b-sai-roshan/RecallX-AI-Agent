"""Personal Memory management page for RecallX."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from interface.styles import create_page_header
from memory.memory_manager import MemoryManager


class _MemoryEditDialog(QDialog):
    """Modal dialog for adding or editing a personal memory entry."""

    def __init__(self, parent=None, existing: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Memory" if existing else "Add Personal Memory")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.category_combo = QComboBox()
        self.category_combo.addItems(list(MemoryManager.VALID_CATEGORIES))
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Optional short label (e.g. Supervisor, Project Tag)")
        self.content_input = QTextEdit()
        self.content_input.setMinimumHeight(90)
        self.content_input.setPlaceholderText("Enter important info, preference, or file note...")
        self.tags_input = QLineEdit()
        self.tags_input.setPlaceholderText("Comma-separated tags (e.g. ai, college, exam)")
        self.file_input = QLineEdit()
        self.file_input.setPlaceholderText("Optional related file path")
        self.importance_spin = QSpinBox()
        self.importance_spin.setRange(1, 5)
        self.importance_spin.setValue(3)

        if existing:
            idx = self.category_combo.findText(existing.get("category", "fact"))
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
            self.key_input.setText(existing.get("key", ""))
            self.content_input.setPlainText(existing.get("content", ""))
            self.tags_input.setText(existing.get("tags", ""))
            self.file_input.setText(existing.get("related_file_path", ""))
            self.importance_spin.setValue(int(existing.get("importance", 1)))

        form.addRow("Category:", self.category_combo)
        form.addRow("Label / Key:", self.key_input)
        form.addRow("Content:", self.content_input)
        form.addRow("Tags:", self.tags_input)
        form.addRow("Related File:", self.file_input)
        form.addRow("Importance (1-5):", self.importance_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        if not self.content_input.toPlainText().strip():
            QMessageBox.warning(self, "Required", "Memory content cannot be empty.")
            return
        self.accept()

    def get_values(self) -> dict:
        return {
            "category": self.category_combo.currentText(),
            "key": self.key_input.text().strip(),
            "content": self.content_input.toPlainText().strip(),
            "tags": self.tags_input.text().strip(),
            "related_file_path": self.file_input.text().strip(),
            "importance": self.importance_spin.value(),
        }


class MemoryPage(QWidget):
    """View, add, edit, delete, and clear persistent SQLite personal memories."""

    memory_changed = Signal()

    def __init__(self, memory_manager: MemoryManager) -> None:
        super().__init__()
        self.memory_manager = memory_manager
        self._memories: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.addWidget(
            create_page_header(
                "Personal Memory",
                "Persistent local SQLite memory storing user preferences, facts, tags, and file descriptions across restarts.",
            ),
            1,
        )
        add_btn = QPushButton("+ New Memory")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_memory)
        top.addWidget(add_btn)
        layout.addLayout(top)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(14, 12, 14, 12)
        c_layout.setSpacing(10)

        controls = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter memories by content, tag, or file...")
        self.search_input.textChanged.connect(self.refresh)

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("All Categories", "all")
        for cat in MemoryManager.VALID_CATEGORIES:
            self.cat_combo.addItem(cat, cat)
        self.cat_combo.currentIndexChanged.connect(self.refresh)

        edit_btn = QPushButton("Edit Selected")
        edit_btn.setObjectName("SecondaryButton")
        edit_btn.clicked.connect(self._edit_selected)

        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._delete_selected)

        clear_btn = QPushButton("Clear All Memory")
        clear_btn.setObjectName("DangerButton")
        clear_btn.clicked.connect(self._clear_all)

        controls.addWidget(self.search_input, 1)
        controls.addWidget(self.cat_combo)
        controls.addWidget(edit_btn)
        controls.addWidget(del_btn)
        controls.addWidget(clear_btn)
        c_layout.addLayout(controls)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Category", "Content", "Tags", "Related File", "Imp"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self._edit_selected)
        c_layout.addWidget(self.table, 1)

        self.stats_lbl = QLabel("0 memories stored")
        self.stats_lbl.setObjectName("MutedText")
        c_layout.addWidget(self.stats_lbl)

        layout.addWidget(card, 1)

    def _add_memory(self) -> None:
        dlg = _MemoryEditDialog(self)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.get_values()
            self.memory_manager.add_memory(**vals)
            self.refresh()
            self.memory_changed.emit()

    def _selected_memory(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._memories):
            return None
        return self._memories[row]

    def _edit_selected(self) -> None:
        mem = self._selected_memory()
        if not mem:
            QMessageBox.information(self, "Select Memory", "Select a memory row to edit.")
            return
        dlg = _MemoryEditDialog(self, existing=mem)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.get_values()
            self.memory_manager.update_memory(mem["id"], **vals)
            self.refresh()
            self.memory_changed.emit()

    def _delete_selected(self) -> None:
        mem = self._selected_memory()
        if not mem:
            return
        reply = QMessageBox.question(
            self,
            "Delete Memory",
            f"Delete memory #{mem['id']}?\n\"{mem['content'][:80]}\"",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.memory_manager.delete_memory(mem["id"])
            self.refresh()
            self.memory_changed.emit()

    def _clear_all(self) -> None:
        reply = QMessageBox.warning(
            self,
            "Confirm Clear Personal Memory",
            "Are you sure you want to permanently delete ALL stored personal memories?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.memory_manager.clear_memories()
            self.refresh()
            self.memory_changed.emit()

    def refresh(self) -> None:
        cat = self.cat_combo.currentData() or "all"
        q = self.search_input.text().strip()
        self._memories = self.memory_manager.list_memories(category=cat, search_text=q)
        self.table.setRowCount(len(self._memories))
        for r, m in enumerate(self._memories):
            self.table.setItem(r, 0, QTableWidgetItem(str(m["id"])))
            self.table.setItem(r, 1, QTableWidgetItem(m["category"]))
            self.table.setItem(r, 2, QTableWidgetItem(m["content"]))
            self.table.setItem(r, 3, QTableWidgetItem(m["tags"]))
            self.table.setItem(r, 4, QTableWidgetItem(m["related_file_path"]))
            imp_item = QTableWidgetItem(str(m["importance"]))
            imp_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 5, imp_item)
        self.stats_lbl.setText(f"Showing {len(self._memories)} persistent memory record(s)")
