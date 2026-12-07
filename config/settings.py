"""Centralized configuration and settings management for RecallX."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import FrozenSet

from dotenv import load_dotenv

# Base project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env without overriding already-set OS env vars
load_dotenv(dotenv_path=BASE_DIR / ".env", override=False)

SUPPORTED_EXTENSIONS: FrozenSet[str] = frozenset(
    {
        ".pdf",
        ".txt",
        ".md",
        ".docx",
        ".csv",
        ".json",
        ".py",
        ".log",
        ".rst",
        ".yaml",
        ".yml",
    }
)

IGNORED_DIR_NAMES: FrozenSet[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".pytest_cache",
        "node_modules",
        ".venv",
        "venv",
        "env",
        ".idea",
        ".vscode",
    }
)


@dataclass
class Settings:
    """Application-wide configuration loaded from environment variables and defaults."""

    base_dir: Path = BASE_DIR
    data_dir: Path = field(default_factory=lambda: BASE_DIR / "data")
    db_path: Path = field(default_factory=lambda: BASE_DIR / "data" / "recallx.db")
    vector_index_dir: Path = field(
        default_factory=lambda: BASE_DIR / "data" / "vector_index"
    )
    faiss_index_path: Path = field(
        default_factory=lambda: BASE_DIR / "data" / "vector_index" / "recallx.faiss"
    )

    # Gemini AI configuration (API key stays private in .env / environment)
    gemini_api_key: str = field(
        default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip()
    )
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite"
    )

    # Local embedding & voice models
    embedding_model: str = field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip()
        or "all-MiniLM-L6-v2"
    )
    whisper_model: str = field(
        default_factory=lambda: os.getenv("WHISPER_MODEL", "base").strip() or "base"
    )

    # Indexing and retrieval parameters
    supported_extensions: FrozenSet[str] = SUPPORTED_EXTENSIONS
    ignored_dir_names: FrozenSet[str] = IGNORED_DIR_NAMES
    chunk_size_chars: int = 900
    chunk_overlap_chars: int = 180
    max_file_size_bytes: int = 50 * 1024 * 1024  # 50 MB safety cap
    max_extracted_chars_stored: int = 120_000
    top_k_results: int = 8

    # Logging
    log_level: str = field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper()
    )

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.vector_index_dir.mkdir(parents=True, exist_ok=True)

    def reload_env(self) -> None:
        """Reload .env variables without exposing credentials."""
        load_dotenv(dotenv_path=self.base_dir / ".env", override=True)
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = (
            os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
            or "gemini-3.5-flash-lite"
        )
        self.embedding_model = (
            os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip()
            or "all-MiniLM-L6-v2"
        )
        self.whisper_model = (
            os.getenv("WHISPER_MODEL", "base").strip() or "base"
        )

    def is_gemini_configured(self) -> bool:
        """Return True if a non-placeholder Gemini API key is present."""
        key = self.gemini_api_key
        if not key:
            return False
        placeholders = {"your_api_key_here", "replace_with_key", "none", "null"}
        return key.lower() not in placeholders and len(key) >= 12

    def get_masked_api_key_status(self) -> str:
        """Return safe status string without revealing API key characters."""
        if not self.gemini_api_key:
            return "Not configured (add GEMINI_API_KEY in .env)"
        if not self.is_gemini_configured():
            return "Placeholder key detected (update GEMINI_API_KEY in .env)"
        return "Configured securely via environment (.env)"


_settings_instance: Settings | None = None


def get_settings() -> Settings:
    """Return the singleton Settings instance and ensure directories exist."""
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
        _settings_instance.ensure_directories()
        configure_logging(_settings_instance.log_level)
    return _settings_instance


def configure_logging(level_name: str = "INFO") -> None:
    """Configure application logging safely."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
