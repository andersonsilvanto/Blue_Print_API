import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.assistant.memory import sanitize_sensitive_text
from app.models_config import DataClass, VoiceConfig, load_voice_config

MAX_SPEECH_CHARACTERS = 4000
MAX_AUDIO_UPLOAD_BYTES = 10 * 1024 * 1024
_AUDIO_SUFFIXES = {
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/webm": ".webm",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
}


class VoiceEngineUnavailable(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: str,
        fallback: str,
        status_code: int = 503,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.fallback = fallback
        self.status_code = status_code


class VoiceSpeakRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_SPEECH_CHARACTERS)
    voice: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9-]+$",
    )
    data_class: DataClass = "private"

    @field_validator("text")
    @classmethod
    def sanitize_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text must contain non-whitespace characters.")
        return sanitize_sensitive_text(normalized)


class VoiceTranscribeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    engine: str = "faster_whisper"
    language: str = "pt"


def audio_suffix_for_content_type(content_type: str | None) -> str:
    normalized_type = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    suffix = _AUDIO_SUFFIXES.get(normalized_type)
    if suffix is None:
        raise VoiceEngineUnavailable(
            "Upload WAV, WEBM ou MP3 audio.",
            code="unsupported_audio_type",
            fallback="Use audio/wav, audio/webm ou audio/mpeg.",
            status_code=415,
        )
    return suffix


def create_audio_temp_file(suffix: str) -> Path:
    descriptor, filename = tempfile.mkstemp(prefix="ultron-voice-", suffix=suffix)
    os.close(descriptor)
    return Path(filename)


def cleanup_audio_temp_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise VoiceEngineUnavailable(
            "A temporary audio file could not be removed.",
            code="audio_cleanup_failed",
            fallback="Check local temporary-file permissions.",
        ) from exc


def configured_voice() -> VoiceConfig:
    try:
        return load_voice_config()
    except ValueError as exc:
        raise VoiceEngineUnavailable(
            "Voice engine configuration is invalid.",
            code="voice_configuration_invalid",
            fallback="Use VOICE_TTS_ENGINE=edge_tts or browser and "
            "VOICE_STT_ENGINE=browser or faster_whisper.",
        ) from exc


async def synthesize_edge_tts(
    text: str,
    voice: str,
    destination: Path,
    *,
    data_class: DataClass,
) -> None:
    config = configured_voice()
    if config.tts_engine == "browser":
        raise VoiceEngineUnavailable(
            "Server-side text-to-speech is disabled.",
            code="browser_tts_selected",
            fallback="Use the browser speechSynthesis API.",
        )
    if data_class != "public":
        raise VoiceEngineUnavailable(
            "Edge TTS is available only for public text; private data stays local.",
            code="cloud_tts_blocked_by_data_class",
            fallback="Use browser speechSynthesis locally.",
        )

    try:
        import edge_tts
    except ImportError as exc:
        raise VoiceEngineUnavailable(
            "The optional edge-tts package is not installed.",
            code="edge_tts_not_installed",
            fallback="Use the browser speechSynthesis API.",
        ) from exc

    try:
        await edge_tts.Communicate(text, voice).save(str(destination))
        if not destination.is_file() or destination.stat().st_size == 0:
            raise OSError("Edge TTS produced no audio data.")
    except Exception as exc:
        raise VoiceEngineUnavailable(
            "Edge TTS is unavailable; use browser speech synthesis.",
            code="edge_tts_unavailable",
            fallback="Use the browser speechSynthesis API.",
        ) from exc


@lru_cache(maxsize=1)
def _load_local_whisper_model() -> Any:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoiceEngineUnavailable(
            "The optional faster-whisper package is not installed.",
            code="faster_whisper_not_installed",
            fallback="Use SpeechRecognition in the browser.",
        ) from exc

    try:
        return WhisperModel(
            "base",
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
    except Exception as exc:
        raise VoiceEngineUnavailable(
            "A local faster-whisper model is unavailable.",
            code="local_stt_model_unavailable",
            fallback="Install the model files locally or use browser recognition.",
        ) from exc


def transcribe_local_audio(audio_path: Path) -> str:
    config = configured_voice()
    if config.stt_engine != "faster_whisper":
        raise VoiceEngineUnavailable(
            "Backend speech recognition is disabled.",
            code="browser_stt_selected",
            fallback="Use SpeechRecognition in the browser.",
        )

    model = _load_local_whisper_model()
    try:
        segments, _ = model.transcribe(
            str(audio_path),
            language="pt",
            vad_filter=True,
        )
        return "".join(segment.text for segment in segments).strip()
    except Exception as exc:
        raise VoiceEngineUnavailable(
            "Local audio transcription failed.",
            code="local_transcription_failed",
            fallback="Try browser speech recognition or a supported audio file.",
        ) from exc
