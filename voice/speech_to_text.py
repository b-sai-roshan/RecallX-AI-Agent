"""Local microphone capture and Faster-Whisper speech-to-text for RecallX."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class STTResult:
    """Result of a voice recording + transcription attempt."""

    success: bool
    text: str = ""
    error: str = ""


class SpeechToTextEngine:
    """Records microphone audio via sounddevice and transcribes with Faster-Whisper."""

    SAMPLE_RATE = 16000

    def __init__(self, model_size: str = "base") -> None:
        self.model_size = model_size
        self._model = None
        self._model_lock = threading.Lock()
        self._stream = None
        self._frames: list[np.ndarray] = []
        self._recording = False
        self._rec_lock = threading.Lock()

    def check_microphone(self) -> tuple[bool, str]:
        """Verify whether a working audio input device is available."""
        try:
            import sounddevice as sd

            devices = sd.query_devices()
            input_devs = [d for d in devices if d.get("max_input_channels", 0) > 0]
            if not input_devs:
                return False, "No microphone input device detected."
            default_in = sd.query_devices(kind="input")
            return True, f"Microphone ready: {default_in.get('name', 'Default Input')}"
        except Exception as exc:
            return False, f"Microphone unavailable: {exc}"

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                logger.info("Loading Faster-Whisper model: %s", self.model_size)
                self._model = WhisperModel(
                    self.model_size,
                    device="cpu",
                    compute_type="int8",
                )
        return self._model

    def is_recording(self) -> bool:
        with self._rec_lock:
            return self._recording

    def start_recording(self) -> tuple[bool, str]:
        """Begin non-blocking microphone capture at 16 kHz mono."""
        ok, msg = self.check_microphone()
        if not ok:
            return False, msg

        with self._rec_lock:
            if self._recording:
                return True, "Already recording."
            try:
                import sounddevice as sd

                self._frames = []

                def _callback(indata, frames, time_info, status):
                    if status:
                        logger.debug("Audio input status: %s", status)
                    self._frames.append(indata.copy())

                self._stream = sd.InputStream(
                    samplerate=self.SAMPLE_RATE,
                    channels=1,
                    dtype="float32",
                    callback=_callback,
                )
                self._stream.start()
                self._recording = True
                return True, "Listening..."
            except Exception as exc:
                self._recording = False
                self._stream = None
                return False, f"Could not access microphone: {exc}"

    def stop_and_transcribe(self) -> STTResult:
        """Stop active microphone capture and transcribe captured audio."""
        with self._rec_lock:
            if not self._recording:
                return STTResult(success=False, error="Microphone was not recording.")
            try:
                if self._stream is not None:
                    self._stream.stop()
                    self._stream.close()
            finally:
                self._stream = None
                self._recording = False

            if not self._frames:
                return STTResult(
                    success=False, error="No audio captured from microphone."
                )
            audio = np.concatenate(self._frames, axis=0).flatten().astype(np.float32)
            self._frames = []

        return self.transcribe_audio(audio)

    def record_fixed_duration(self, duration_sec: float = 5.0) -> STTResult:
        """Record for a fixed duration and transcribe to text."""
        ok, msg = self.check_microphone()
        if not ok:
            return STTResult(success=False, error=msg)
        try:
            import sounddevice as sd

            num_samples = int(max(0.5, duration_sec) * self.SAMPLE_RATE)
            recording = sd.rec(
                num_samples,
                samplerate=self.SAMPLE_RATE,
                channels=1,
                dtype="float32",
            )
            sd.wait()
            audio = recording.flatten().astype(np.float32)
            return self.transcribe_audio(audio)
        except Exception as exc:
            return STTResult(success=False, error=f"Voice recording failed: {exc}")

    def transcribe_audio(self, audio: np.ndarray) -> STTResult:
        """Transcribe a 16 kHz float32 mono numpy array using Faster-Whisper."""
        if audio.size < int(0.25 * self.SAMPLE_RATE):
            return STTResult(
                success=False, error="Recording too short to transcribe."
            )
        # Skip pure silence
        if float(np.max(np.abs(audio))) < 0.003:
            return STTResult(
                success=False, error="No speech detected (audio signal too quiet)."
            )

        try:
            model = self._ensure_model()
            segments, _info = model.transcribe(
                audio,
                language="en",
                vad_filter=True,
                beam_size=2,
            )
            transcript = " ".join(seg.text.strip() for seg in segments).strip()
            if not transcript:
                return STTResult(
                    success=False, error="Could not recognize any clear speech."
                )
            return STTResult(success=True, text=transcript)
        except Exception as exc:
            logger.exception("Faster-Whisper transcription failed")
            return STTResult(
                success=False,
                error=f"Speech transcription failed: {exc}",
            )
