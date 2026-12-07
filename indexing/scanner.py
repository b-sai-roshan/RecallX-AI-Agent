"""Safe, approval-gated directory scanner for RecallX."""

from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from config.settings import IGNORED_DIR_NAMES, SUPPORTED_EXTENSIONS
from memory.database import DatabaseManager

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiscoveredFile:
    """Metadata of a discovered file inside an approved folder."""

    path: str
    filename: str
    extension: str
    size_bytes: int
    modified_at: float
    content_hash: str


def compute_file_hash(file_path: Path, block_size: int = 65536) -> str:
    """Compute SHA-256 hash of a file safely without modifying it."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(block_size):
            hasher.update(chunk)
    return hasher.hexdigest()


class ApprovedFolderScanner:
    """Manages user-approved folders and safely discovers indexable files."""

    def __init__(
        self,
        db: DatabaseManager,
        supported_extensions: Iterable[str] = SUPPORTED_EXTENSIONS,
        ignored_dirs: Iterable[str] = IGNORED_DIR_NAMES,
        max_file_size_bytes: int = 50 * 1024 * 1024,
    ) -> None:
        self.db = db
        self.supported_extensions = {ext.lower() for ext in supported_extensions}
        self.ignored_dirs = {d.lower() for d in ignored_dirs}
        self.max_file_size_bytes = max_file_size_bytes

    def add_approved_folder(self, folder_path: str | Path) -> str:
        """Approve a folder for local scanning and return its normalized path."""
        resolved = Path(folder_path).expanduser().resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError(f"Selected folder does not exist: {resolved}")

        norm_path = str(resolved)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.db.session() as conn:
            conn.execute(
                """
                INSERT INTO approved_folders (path, added_at, enabled)
                VALUES (?, ?, 1)
                ON CONFLICT(path) DO UPDATE SET enabled = 1
                """,
                (norm_path, now),
            )
        logger.info("Approved folder added: %s", norm_path)
        return norm_path

    def remove_approved_folder(self, folder_path: str | Path) -> bool:
        """Remove a folder from the approved folders list."""
        norm_path = str(Path(folder_path).expanduser().resolve())
        with self.db.session() as conn:
            cursor = conn.execute(
                "DELETE FROM approved_folders WHERE path = ? OR path = ?",
                (norm_path, str(folder_path)),
            )
            return cursor.rowcount > 0

    def list_approved_folders(self) -> list[dict[str, Any]]:
        """Return all user-approved folders."""
        with self.db.session() as conn:
            rows = conn.execute(
                "SELECT * FROM approved_folders WHERE enabled = 1 ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def is_path_approved(self, target_path: str | Path) -> bool:
        """Return True only if target_path resides inside an approved folder."""
        try:
            resolved_target = Path(target_path).expanduser().resolve()
        except OSError:
            return False

        for folder in self.list_approved_folders():
            try:
                folder_path = Path(folder["path"]).resolve()
                if resolved_target == folder_path or folder_path in resolved_target.parents:
                    return True
            except OSError:
                continue
        return False

    def is_supported_file(self, file_path: Path) -> bool:
        """Return True if the file has a supported extension and is not temporary/hidden."""
        name = file_path.name
        if name.startswith("~$") or name.startswith("."):
            return False
        return file_path.suffix.lower() in self.supported_extensions

    def scan_folder(self, folder_path: str | Path) -> list[DiscoveredFile]:
        """Recursively scan a single approved folder for supported files."""
        root = Path(folder_path).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            logger.warning("Approved folder missing on disk: %s", root)
            return []

        discovered: list[DiscoveredFile] = []
        for dirpath, dirnames, filenames in os.walk(root):
            # Prune ignored and hidden directories in-place
            dirnames[:] = [
                d
                for d in dirnames
                if d.lower() not in self.ignored_dirs and not d.startswith(".")
            ]
            for fname in filenames:
                fpath = Path(dirpath) / fname
                if not self.is_supported_file(fpath):
                    continue
                try:
                    stat = fpath.stat()
                    if stat.st_size > self.max_file_size_bytes:
                        logger.warning(
                            "Skipping oversized file (%d bytes): %s",
                            stat.st_size,
                            fpath,
                        )
                        continue
                    content_hash = compute_file_hash(fpath)
                    discovered.append(
                        DiscoveredFile(
                            path=str(fpath.resolve()),
                            filename=fpath.name,
                            extension=fpath.suffix.lower(),
                            size_bytes=int(stat.st_size),
                            modified_at=float(stat.st_mtime),
                            content_hash=content_hash,
                        )
                    )
                except (PermissionError, OSError) as exc:
                    logger.warning("Cannot read file %s: %s", fpath, exc)

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.db.session() as conn:
            conn.execute(
                "UPDATE approved_folders SET last_scanned_at = ? WHERE path = ?",
                (now, str(root)),
            )
        return discovered

    def scan_all_approved(self) -> list[DiscoveredFile]:
        """Scan all enabled approved folders and deduplicate paths."""
        seen_paths: set[str] = set()
        results: list[DiscoveredFile] = []
        for folder in self.list_approved_folders():
            for item in self.scan_folder(folder["path"]):
                if item.path not in seen_paths:
                    seen_paths.add(item.path)
                    results.append(item)
        return results
