"""Modern dark-theme QSS stylesheet and UI helper utilities for RecallX."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0D1017;
    color: #E5E7EB;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QLabel, QCheckBox {
    background-color: transparent;
}

QFrame#Sidebar {
    background-color: #121621;
    border-right: 1px solid #1F2637;
}

QFrame#Card {
    background-color: #151A26;
    border: 1px solid #22293B;
    border-radius: 12px;
}

QFrame#SubCard {
    background-color: #1A2030;
    border: 1px solid #283147;
    border-radius: 10px;
}

QFrame#ActivityPanel {
    background-color: #111520;
    border-left: 1px solid #1F2637;
}

QLabel#BrandTitle {
    color: #F8FAFC;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.4px;
}

QLabel#BrandSubtitle {
    color: #818CF8;
    font-size: 11px;
    font-weight: 600;
}

QLabel#PageTitle {
    color: #F9FAFB;
    font-size: 22px;
    font-weight: 700;
}

QLabel#SectionTitle {
    color: #F3F4F6;
    font-size: 15px;
    font-weight: 600;
}

QLabel#MutedText {
    color: #9CA3AF;
    font-size: 12px;
}

QLabel#MetricValue {
    color: #F9FAFB;
    font-size: 26px;
    font-weight: 700;
}

QLabel#BadgeOk {
    background-color: rgba(16, 185, 129, 0.16);
    color: #34D399;
    border: 1px solid rgba(52, 211, 153, 0.35);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeWarn {
    background-color: rgba(245, 158, 11, 0.16);
    color: #FBBF24;
    border: 1px solid rgba(251, 191, 36, 0.35);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeAccent {
    background-color: rgba(99, 102, 241, 0.18);
    color: #A5B4FC;
    border: 1px solid rgba(129, 140, 248, 0.35);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #9CA3AF;
    border: none;
    border-radius: 9px;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #1B2130;
    color: #F3F4F6;
}

QPushButton#NavButton[active="true"] {
    background-color: rgba(99, 102, 241, 0.18);
    color: #E0E7FF;
    border-left: 3px solid #6366F1;
    font-weight: 600;
}

QPushButton#PrimaryButton {
    background-color: #6366F1;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #4F46E5;
}

QPushButton#PrimaryButton:disabled {
    background-color: #374151;
    color: #9CA3AF;
}

QPushButton#SecondaryButton {
    background-color: #1F2637;
    color: #E5E7EB;
    border: 1px solid #303952;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton#SecondaryButton:hover {
    background-color: #283147;
    border-color: #4B5563;
}

QPushButton#DangerButton {
    background-color: rgba(239, 68, 68, 0.15);
    color: #FCA5A5;
    border: 1px solid rgba(239, 68, 68, 0.38);
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: rgba(239, 68, 68, 0.28);
}

QPushButton#ChipButton {
    background-color: #181E2C;
    color: #C7D2FE;
    border: 1px solid #2A334A;
    border-radius: 14px;
    padding: 5px 12px;
    font-size: 12px;
}

QPushButton#ChipButton:hover {
    background-color: #232B40;
    border-color: #6366F1;
}

QPushButton#MicButton {
    background-color: #1F2637;
    color: #E5E7EB;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 8px 12px;
    font-weight: 600;
}

QPushButton#MicButton[recording="true"] {
    background-color: rgba(239, 68, 68, 0.25);
    color: #FCA5A5;
    border-color: #EF4444;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #0F131D;
    color: #F3F4F6;
    border: 1px solid #273045;
    border-radius: 8px;
    padding: 8px 10px;
    selection-background-color: #4F46E5;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #6366F1;
}

QLineEdit#HeroSearchInput {
    background-color: #141926;
    border: 1px solid #2F3A56;
    border-radius: 10px;
    padding: 11px 14px;
    font-size: 14px;
}

QLineEdit#HeroSearchInput:focus {
    border: 1px solid #818CF8;
}

QTableWidget, QListWidget {
    background-color: #121621;
    border: 1px solid #22293B;
    border-radius: 10px;
    gridline-color: #1F2637;
    alternate-background-color: #161B29;
}

QHeaderView::section {
    background-color: #181E2C;
    color: #9CA3AF;
    border: none;
    border-bottom: 1px solid #262E42;
    padding: 7px 10px;
    font-weight: 600;
    font-size: 12px;
}

QListWidget::item {
    padding: 8px 10px;
    border-bottom: 1px solid #1C2232;
}

QListWidget::item:selected, QTableWidget::item:selected {
    background-color: rgba(99, 102, 241, 0.22);
    color: #F9FAFB;
}

QScrollBar:vertical {
    background: #0F131D;
    width: 8px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #2C354D;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QProgressBar {
    background-color: #181E2C;
    border: 1px solid #273045;
    border-radius: 6px;
    text-align: center;
    height: 14px;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #6366F1;
    border-radius: 5px;
}

QStatusBar {
    background-color: #111520;
    border-top: 1px solid #1F2637;
    color: #9CA3AF;
    font-size: 12px;
}
"""


def create_metric_card(title: str, value: str = "0", subtitle: str = "") -> tuple[QFrame, QLabel, QLabel]:
    """Build a consistent KPI metric card and return (card, value_label, subtitle_label)."""
    card = QFrame()
    card.setObjectName("Card")
    card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(4)

    title_lbl = QLabel(title)
    title_lbl.setObjectName("MutedText")
    val_lbl = QLabel(value)
    val_lbl.setObjectName("MetricValue")
    sub_lbl = QLabel(subtitle)
    sub_lbl.setObjectName("MutedText")
    sub_lbl.setWordWrap(True)

    layout.addWidget(title_lbl)
    layout.addWidget(val_lbl)
    layout.addWidget(sub_lbl)
    return card, val_lbl, sub_lbl


def create_page_header(title: str, subtitle: str) -> QWidget:
    """Create a standard page title + subtitle header block."""
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 4)
    layout.setSpacing(2)

    title_lbl = QLabel(title)
    title_lbl.setObjectName("PageTitle")
    sub_lbl = QLabel(subtitle)
    sub_lbl.setObjectName("MutedText")
    sub_lbl.setWordWrap(True)

    layout.addWidget(title_lbl)
    layout.addWidget(sub_lbl)
    return widget


def format_bytes(num_bytes: int) -> str:
    """Format byte sizes into human-readable strings."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} GB"


def open_in_explorer(file_path: str) -> None:
    """Open file location in the OS file explorer safely."""
    path = Path(file_path)
    if not path.exists():
        return
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


def open_file_default(file_path: str) -> None:
    """Open a file with the OS default viewer without modifying it."""
    path = Path(file_path)
    if not path.exists():
        return
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
