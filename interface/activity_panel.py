"""Live Agent Activity Panel widget showing real-time agent reasoning and execution."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from agent.brain import AgentResponse, AgentTraceEvent


class LiveAgentActivityPanel(QFrame):
    """Persistent side panel displaying current task, step, tool, status, completed ops, and errors."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("ActivityPanel")
        self.setMinimumWidth(290)
        self.setMaximumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Live Agent Activity")
        title.setObjectName("SectionTitle")
        self.status_badge = QLabel("IDLE")
        self.status_badge.setObjectName("BadgeAccent")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.status_badge)
        layout.addLayout(header)

        # Current task / step summary card
        summary_card = QFrame()
        summary_card.setObjectName("SubCard")
        s_layout = QVBoxLayout(summary_card)
        s_layout.setContentsMargins(12, 10, 12, 10)
        s_layout.setSpacing(5)

        self.task_label = QLabel("Current Task: Waiting for request")
        self.task_label.setWordWrap(True)
        self.task_label.setStyleSheet("font-weight: 600; color: #F3F4F6;")

        self.step_label = QLabel("Step: —")
        self.step_label.setObjectName("MutedText")
        self.step_label.setWordWrap(True)

        self.tool_label = QLabel("Selected Tool: —")
        self.tool_label.setStyleSheet("color: #A5B4FC; font-size: 12px;")
        self.tool_label.setWordWrap(True)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #FCA5A5; font-size: 12px;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        s_layout.addWidget(self.task_label)
        s_layout.addWidget(self.step_label)
        s_layout.addWidget(self.tool_label)
        s_layout.addWidget(self.error_label)
        layout.addWidget(summary_card)

        ops_header = QHBoxLayout()
        ops_title = QLabel("Execution Pipeline Trace")
        ops_title.setObjectName("MutedText")
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("SecondaryButton")
        clear_btn.setFixedHeight(26)
        clear_btn.clicked.connect(self.reset)
        ops_header.addWidget(ops_title)
        ops_header.addStretch()
        ops_header.addWidget(clear_btn)
        layout.addLayout(ops_header)

        self.trace_list = QListWidget()
        self.trace_list.setWordWrap(True)
        self.trace_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.trace_list, 1)

    def start_task(self, query: str) -> None:
        """Reset panel for a newly launched agent task."""
        self.trace_list.clear()
        self.error_label.hide()
        self.error_label.setText("")
        self.task_label.setText(f"Current Task: {query}")
        self.step_label.setText("Step: Initializing pipeline...")
        self.tool_label.setText("Selected Tool: Pending")
        self.status_badge.setText("RUNNING")
        self.status_badge.setObjectName("BadgeWarn")
        self.status_badge.style().polish(self.status_badge)

    def push_trace_event(self, event: AgentTraceEvent) -> None:
        """Append a live AgentTraceEvent emitted during execution."""
        self.step_label.setText(f"Step: {event.stage}")
        if event.tool_name:
            self.tool_label.setText(f"Selected Tool: {event.tool_name}")

        icon = {
            "completed": "✓",
            "running": "▶",
            "warning": "⚠",
            "error": "✖",
        }.get(event.status, "•")

        tool_part = f" [{event.tool_name}]" if event.tool_name else ""
        dur_part = f" ({event.duration_ms:.0f} ms)" if event.duration_ms else ""
        text = f"{icon} {event.stage}{tool_part}{dur_part}\n   {event.detail}"

        item = QListWidgetItem(text)
        if event.status == "error":
            item.setForeground(Qt.red)
            self.error_label.setText(f"Error: {event.detail}")
            self.error_label.show()
        elif event.status == "warning":
            item.setForeground(Qt.yellow)
        elif event.status == "completed":
            item.setForeground(Qt.lightGray)
        self.trace_list.addItem(item)
        self.trace_list.scrollToBottom()

    def finish_task(self, response: AgentResponse) -> None:
        """Update panel summary once the agent completes."""
        self.step_label.setText(
            f"Step: Completed ({response.intent}) in {response.execution_time_ms:.0f} ms"
        )
        tools = [r.tool_name for r in response.execution_records]
        self.tool_label.setText(
            f"Tools Used: {', '.join(dict.fromkeys(tools)) or 'None'}"
        )
        if response.error:
            self.status_badge.setText("ERROR")
            self.error_label.setText(f"Error: {response.error}")
            self.error_label.show()
        else:
            self.status_badge.setText("READY")
            self.status_badge.setObjectName("BadgeOk")
            self.status_badge.style().polish(self.status_badge)

    def fail_task(self, error_message: str) -> None:
        self.status_badge.setText("ERROR")
        self.step_label.setText("Step: Execution failed")
        self.error_label.setText(f"Error: {error_message}")
        self.error_label.show()

    def reset(self) -> None:
        self.trace_list.clear()
        self.task_label.setText("Current Task: Waiting for request")
        self.step_label.setText("Step: —")
        self.tool_label.setText("Selected Tool: —")
        self.error_label.hide()
        self.status_badge.setText("IDLE")
        self.status_badge.setObjectName("BadgeAccent")
        self.status_badge.style().polish(self.status_badge)
