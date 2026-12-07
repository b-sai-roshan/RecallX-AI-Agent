"""Optional voice interaction modules (Speech-to-Text and Text-to-Speech) for RecallX."""

from voice.speech_to_text import SpeechToTextEngine, STTResult
from voice.text_to_speech import TextToSpeechEngine

__all__ = ["SpeechToTextEngine", "STTResult", "TextToSpeechEngine"]
