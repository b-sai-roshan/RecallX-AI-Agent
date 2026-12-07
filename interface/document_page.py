"""Document Intelligence page: reading, Gemini summarisation, topic search, Q&A, and related files."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from indexing.index_manager import IndexManager
from interface.styles import create_page_header, open_file_default, open_in_explorer
from interface.workers import GenericTaskWorker
from tools.document_reader import DocumentReaderTool
from tools.document_summarizer import DocumentSummarizerTool


class DocumentIntelligencePage(QWidget):
    """Deep inspection, Gemini summarisation, Q&A, and related-document discovery."""

    def __init__(
        self,
        index_manager: IndexManager,
        document_reader: DocumentReaderTool,
        document_summarizer: DocumentSummarizerTool,
    ) -> None:
        super().__init__()
        self.index_manager = index_manager
        self.reader = document_reader
        self.summarizer = document_summarizer
        self._current_path: str = ""
        self._worker: GenericTaskWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        layout.addWidget(
            create_page_header(
                "Document Intelligence",
                "Read extracted contents, generate Gemini summaries, search topics inside documents, ask questions, and discover related files.",
            )
        )

        # Document selector bar
        sel_card = QFrame()
        sel_card.setObjectName("Card")
        sel_layout = QHBoxLayout(sel_card)
        sel_layout.setContentsMargins(14, 12, 14, 12)
        sel_layout.setSpacing(8)

        self.file_combo = QComboBox()
        self.file_combo.setMinimumWidth(180)
        self.file_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.file_combo.currentIndexChanged.connect(self._on_combo_changed)

        self.summarize_btn = QPushButton("Generate AI Summary")
        self.summarize_btn.setObjectName("PrimaryButton")
        self.summarize_btn.clicked.connect(self._run_summary)

        self.related_btn = QPushButton("Find Related Docs")
        self.related_btn.setObjectName("SecondaryButton")
        self.related_btn.clicked.connect(self._find_related)

        self.open_loc_btn = QPushButton("Show in Folder")
        self.open_loc_btn.setObjectName("SecondaryButton")
        self.open_loc_btn.clicked.connect(
            lambda: open_in_explorer(self._current_path) if self._current_path else None
        )

        self.open_btn = QPushButton("Open File")
        self.open_btn.setObjectName("SecondaryButton")
        self.open_btn.clicked.connect(
            lambda: open_file_default(self._current_path) if self._current_path else None
        )

        sel_layout.addWidget(QLabel("Document:"))
        sel_layout.addWidget(self.file_combo, 1)
        sel_layout.addWidget(self.summarize_btn)
        sel_layout.addWidget(self.related_btn)
        sel_layout.addWidget(self.open_loc_btn)
        sel_layout.addWidget(self.open_btn)
        layout.addWidget(sel_card)

        # Main workspace splitter
        splitter = QSplitter(Qt.Horizontal)

        # Left: Document text + In-document topic search
        left_card = QFrame()
        left_card.setObjectName("Card")
        l_layout = QVBoxLayout(left_card)
        l_layout.setContentsMargins(14, 12, 14, 12)
        l_layout.setSpacing(8)

        topic_row = QHBoxLayout()
        self.topic_input = QLineEdit()
        self.topic_input.setPlaceholderText("Search for a specific topic inside this document...")
        self.topic_input.returnPressed.connect(self._search_inside)
        topic_btn = QPushButton("Find in Doc")
        topic_btn.setObjectName("SecondaryButton")
        topic_btn.clicked.connect(self._search_inside)
        topic_row.addWidget(self.topic_input, 1)
        topic_row.addWidget(topic_btn)
        l_layout.addLayout(topic_row)

        self.doc_meta_lbl = QLabel("No document selected.")
        self.doc_meta_lbl.setObjectName("MutedText")
        self.doc_meta_lbl.setWordWrap(True)
        l_layout.addWidget(self.doc_meta_lbl)

        self.doc_content_view = QTextBrowser()
        l_layout.addWidget(self.doc_content_view, 1)

        # Right: AI Summary, Q&A, Related Documents
        right_card = QFrame()
        right_card.setObjectName("Card")
        r_layout = QVBoxLayout(right_card)
        r_layout.setContentsMargins(14, 12, 14, 12)
        r_layout.setSpacing(10)

        ai_title = QLabel("Summary & Document Q&A")
        ai_title.setObjectName("SectionTitle")
        r_layout.addWidget(ai_title)

        qa_row = QHBoxLayout()
        self.qa_input = QLineEdit()
        self.qa_input.setPlaceholderText("Ask a question about this document...")
        self.qa_input.returnPressed.connect(self._ask_question)
        self.qa_btn = QPushButton("Ask AI")
        self.qa_btn.setObjectName("PrimaryButton")
        self.qa_btn.clicked.connect(self._ask_question)
        qa_row.addWidget(self.qa_input, 1)
        qa_row.addWidget(self.qa_btn)
        r_layout.addLayout(qa_row)

        self.ai_output = QTextBrowser()
        self.ai_output.setPlaceholderText(
            "Click 'Generate AI Summary' or ask a question about the selected document."
        )
        r_layout.addWidget(self.ai_output, 2)

        rel_title = QLabel("Related Documents")
        rel_title.setObjectName("SectionTitle")
        r_layout.addWidget(rel_title)

        self.related_list = QListWidget()
        self.related_list.setMaximumHeight(165)
        self.related_list.itemDoubleClicked.connect(self._open_related_item)
        r_layout.addWidget(self.related_list, 1)

        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setSizes([520, 480])
        layout.addWidget(splitter, 1)

    def refresh(self) -> None:
        current = self._current_path
        self.file_combo.blockSignals(True)
        self.file_combo.clear()
        files = self.index_manager.list_indexed_files()
        for f in files:
            if f["status"] == "indexed":
                self.file_combo.addItem(f"{f['filename']}  ({f['extension']})", f["path"])
        self.file_combo.blockSignals(False)

        if current:
            idx = self.file_combo.findData(current)
            if idx >= 0:
                self.file_combo.setCurrentIndex(idx)
                self.load_document(current)
                return
        if self.file_combo.count() > 0:
            self.load_document(self.file_combo.currentData())

    def load_document(self, file_path: str) -> None:
        if not file_path:
            return
        self._current_path = file_path
        idx = self.file_combo.findData(file_path)
        if idx >= 0 and self.file_combo.currentIndex() != idx:
            self.file_combo.blockSignals(True)
            self.file_combo.setCurrentIndex(idx)
            self.file_combo.blockSignals(False)

        doc = self.reader.read_document(file_path, record_access=True, max_chars=80_000)
        if not doc.get("success"):
            self.doc_meta_lbl.setText(f"Error: {doc.get('error')}")
            self.doc_content_view.clear()
            return

        self.doc_meta_lbl.setText(
            f"Path: {doc['path']} • {doc['total_chars']:,} characters"
        )
        self.doc_content_view.setPlainText(doc["content"] or "(No extractable text)")
        if doc.get("summary"):
            self.ai_output.setMarkdown(doc["summary"])
        else:
            self.ai_output.clear()
        self._find_related()

    def _on_combo_changed(self, idx: int) -> None:
        path = self.file_combo.itemData(idx)
        if path:
            self.load_document(str(path))

    def _search_inside(self) -> None:
        if not self._current_path:
            return
        q = self.topic_input.text().strip()
        if not q:
            return
        res = self.reader.search_inside_document(self._current_path, q)
        passages = res.get("passages", [])
        if not passages:
            self.ai_output.setMarkdown(f"No passages matched **'{q}'** in this document.")
            return
        lines = [f"**In-Document Matches for '{q}' ({res['match_count']} total):**\n"]
        for i, p in enumerate(passages, start=1):
            lines.append(f"**Match {i}:**\n> {p['text']}\n")
        self.ai_output.setMarkdown("\n".join(lines))

    def _run_summary(self) -> None:
        if not self._current_path:
            return
        self.summarize_btn.setEnabled(False)
        self.summarize_btn.setText("Summarising...")
        target = self._current_path

        worker = GenericTaskWorker(lambda: self.summarizer.summarize(target))
        worker.completed.connect(self._on_summary_done)
        worker.failed.connect(self._on_ai_error)
        self._worker = worker
        worker.start()

    def _on_summary_done(self, res: dict) -> None:
        self.summarize_btn.setEnabled(True)
        self.summarize_btn.setText("Generate AI Summary")
        if res.get("success"):
            note = (
                f"\n\n*Note: {res['fallback_reason']}*"
                if res.get("fallback_reason")
                else ""
            )
            self.ai_output.setMarkdown(res["summary"] + note)
        else:
            self.ai_output.setPlainText(f"Summary failed: {res.get('error')}")

    def _ask_question(self) -> None:
        if not self._current_path:
            return
        q = self.qa_input.text().strip()
        if not q:
            return
        self.qa_btn.setEnabled(False)
        self.qa_btn.setText("Asking...")
        target = self._current_path

        worker = GenericTaskWorker(lambda: self.summarizer.answer_question(target, q))
        worker.completed.connect(self._on_qa_done)
        worker.failed.connect(self._on_ai_error)
        self._worker = worker
        worker.start()

    def _on_qa_done(self, res: dict) -> None:
        self.qa_btn.setEnabled(True)
        self.qa_btn.setText("Ask AI")
        if res.get("success"):
            self.ai_output.setMarkdown(res["answer"])
        else:
            self.ai_output.setPlainText(f"Q&A failed: {res.get('error')}")

    def _on_ai_error(self, err: str) -> None:
        self.summarize_btn.setEnabled(True)
        self.summarize_btn.setText("Generate AI Summary")
        self.qa_btn.setEnabled(True)
        self.qa_btn.setText("Ask AI")
        self.ai_output.setPlainText(f"Error: {err}")

    def _find_related(self) -> None:
        self.related_list.clear()
        if not self._current_path:
            return
        res = self.reader.find_related_documents(self._current_path, top_k=5)
        related = res.get("related", [])
        for doc in related:
            item = QListWidgetItem(
                f"{doc['filename']} ({doc['relevance_pct']}% match)\n{doc['path']}"
            )
            item.setData(Qt.UserRole, doc["path"])
            self.related_list.addItem(item)
        if not related:
            self.related_list.addItem("No strongly related documents found yet.")

    def _open_related_item(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.UserRole)
        if path:
            self.load_document(str(path))
