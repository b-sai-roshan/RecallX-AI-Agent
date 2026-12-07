"""Non-blocking pyttsx3 text-to-speech engine for RecallX."""

from __future__ import annotations

import logging
import queue
import re
import threading

logger = logging.getLogger(__name__)


def _clean_markdown_for_speech(text: str) -> str:
    """Strip markdown punctuation and long file paths so TTS reads smoothly."""
    cleaned = re.sub(r"`[^`]*`", "", text)
    cleaned = re.sub(r"[*_#>-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:900]


class TextToSpeechEngine:
    """Thread-safe TTS worker using pyttsx3 on a dedicated background thread."""

    def __init__(self, rate: int = 185) -> None:
        self.rate = rate
        self.enabled = True
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._available = False
        self._init_error = ""
        self._ready_event = threading.Event()
        self._worker = threading.Thread(target=self._run_loop, daemon=True)
        self._worker.start()
        self._ready_event.wait(timeout=2.5)

    def _run_loop(self) -> None:
        engine = None
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            self._available = True
        except Exception as exc:
            self._available = False
            self._init_error = str(exc)
            logger.warning("TTS unavailable: %s", exc)
        finally:
            self._ready_event.set()

        while True:
            item = self._queue.get()
            if item is None:
                break
            if not self.enabled or engine is None:
                continue
            try:
                engine.setProperty("rate", self.rate)
                engine.say(item)
                engine.runAndWait()
            except Exception as exc:
                logger.warning("TTS playback error: %s", exc)

    def is_available(self) -> bool:
        return self._available

    def get_status_message(self) -> str:
        if self._available:
            return "Text-to-Speech ready (pyttsx3)"
        return f"TTS unavailable: {self._init_error or 'driver error'}"

    def set_rate(self, rate: int) -> None:
        self.rate = max(110, min(280, int(rate)))

    def speak(self, text: str) -> bool:
        """Queue text to be spoken asynchronously."""
        if not self._available or not self.enabled:
            return False
        cleaned = _clean_markdown_for_speech(text)
        if not cleaned:
            return False
        self._queue.put(cleaned)
        return True

    def clear_pending(self) -> None:
        """Drop queued speech items not yet spoken."""
        while not self._queue.empty():
            try:
                item = self._queue.get_nowait()
                if item is None:
                    self._queue.put(None)
                    break
            except queue.Empty:
                break

    def shutdown(self) -> None:
        """Stop background TTS worker cleanly."""
        self.clear_pending()
        self._queue.put(None)
