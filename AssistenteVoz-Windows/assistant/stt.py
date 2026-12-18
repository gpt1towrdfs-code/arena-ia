"""Transcrição de voz -> texto (STT).

Backends, em ordem de preferência quando `stt_backend = auto`:

1. **Whisper via IA** — usa a chave de API configurada (é o mais preciso).
2. **Google Web Speech** — gratuito, sem chave, precisa de internet.
3. **Vosk** — offline (opcional; exige o pacote `vosk` e um modelo local).

Todos recebem PCM float32 mono e devolvem o texto transcrito (string vazia
quando não deu para entender).
"""
import io
import os
import tempfile
import wave
from typing import Optional

import numpy as np

SAMPLE_RATE = 16000


def pcm_to_wav(pcm: np.ndarray, rate: int = SAMPLE_RATE) -> bytes:
    """PCM float32 mono -> bytes de um arquivo WAV 16 bits mono."""
    pcm = np.asarray(pcm, dtype=np.float32)
    pcm = np.clip(pcm, -1.0, 1.0)
    data = (pcm * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(data)
    return buf.getvalue()


def pcm_to_int16(pcm: np.ndarray) -> bytes:
    pcm = np.clip(np.asarray(pcm, dtype=np.float32), -1.0, 1.0)
    return (pcm * 32767.0).astype("<i2").tobytes()


# --------------------------------------------------------------------- backends
class WhisperAPI:
    """Transcreve usando a API de áudio da IA configurada (Whisper)."""

    name = "whisper"

    def __init__(self, config):
        self.config = config

    def available(self) -> bool:
        return bool(self.config.has_ai and self.config.whisper_model)

    def transcribe(self, pcm: np.ndarray, rate: int = SAMPLE_RATE) -> str:
        if not self.available():
            return ""
        try:
            import requests
        except ImportError:
            return ""
        wav = pcm_to_wav(pcm, rate)
        lang = (self.config.language or "pt-BR").split("-")[0]
        files = {"file": ("audio.wav", wav, "audio/wav")}
        data = {
            "model": self.config.whisper_model,
            "language": lang,
            "response_format": "text",
            "temperature": "0",
        }
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        try:
            resp = requests.post(self.config.transcribe_url, headers=headers,
                                 files=files, data=data, timeout=60)
            if resp.status_code >= 400:
                return ""
            return (resp.text or "").strip()
        except Exception:
            return ""


class GoogleSTT:
    """Web Speech API do Google (grátis, sem chave, requer internet)."""

    name = "google"

    def __init__(self, config=None):
        self.config = config

    def available(self) -> bool:
        try:
            import speech_recognition  # noqa: F401
            return True
        except Exception:
            return False

    def transcribe(self, pcm: np.ndarray, rate: int = SAMPLE_RATE) -> str:
        try:
            import speech_recognition as sr
        except Exception:
            return ""
        recognizer = sr.Recognizer()
        audio = sr.AudioData(pcm_to_int16(pcm), rate, 2)
        lang = "pt-BR"
        if self.config is not None:
            lang = self.config.language or "pt-BR"
        for method in ("recognize_google",):
            try:
                return recognizer.recognize_google(audio, language=lang)
            except Exception:
                continue
        return ""


class VoskSTT:
    """Vosk offline (opcional). Precisa do modelo em %APPDATA%\\AssistenteVoz\\vosk-model."""

    name = "vosk"

    def __init__(self, model_path: Optional[str] = None):
        self.model_path = model_path or self._default_model_path()
        self._model = None

    @staticmethod
    def _default_model_path() -> str:
        base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
        return os.path.join(base, "AssistenteVoz", "vosk-model")

    def available(self) -> bool:
        try:
            import vosk  # noqa: F401
        except Exception:
            return False
        return os.path.isdir(self.model_path)

    def _load(self):
        if self._model is None:
            import vosk
            vosk.SetLogLevel(-1)
            self._model = vosk.Model(self.model_path)
        return self._model

    def transcribe(self, pcm: np.ndarray, rate: int = SAMPLE_RATE) -> str:
        if not self.available():
            return ""
        try:
            import json as _json
            import vosk
            model = self._load()
            rec = vosk.KaldiRecognizer(model, rate)
            rec.AcceptWaveform(pcm_to_int16(pcm))
            data = _json.loads(rec.FinalResult())
            return (data.get("text") or "").strip()
        except Exception:
            return ""


class Transcriber:
    """Escolhe o backend de transcrição conforme a configuração."""

    def __init__(self, config):
        self.config = config
        self.backends = {
            "whisper": WhisperAPI(config),
            "google": GoogleSTT(config),
            "vosk": VoskSTT(),
        }
        self._active = None

    @property
    def active_name(self) -> str:
        return self._active.name if self._active else "nenhum"

    def _pick(self):
        escolha = str(self.config.get("stt_backend") or "auto").lower()
        if escolha != "auto":
            backend = self.backends.get(escolha)
            if backend and backend.available():
                return backend
            return None
        for nome in ("whisper", "google", "vosk"):
            backend = self.backends[nome]
            if backend.available():
                return backend
        return None

    def transcribe(self, pcm: np.ndarray, rate: int = SAMPLE_RATE) -> str:
        if pcm is None or len(pcm) == 0:
            return ""
        if self._active is None:
            self._active = self._pick()
        if self._active is None:
            return ""
        texto = self._active.transcribe(pcm, rate)
        if not texto:
            # Se o backend escolhido falhar, tenta o próximo uma vez.
            for nome in ("whisper", "google", "vosk"):
                backend = self.backends[nome]
                if backend is self._active or not backend.available():
                    continue
                texto = backend.transcribe(pcm, rate)
                if texto:
                    self._active = backend
                    break
        return texto.strip()


def save_temp_wav(pcm: np.ndarray, rate: int = SAMPLE_RATE) -> str:
    """Salva um WAV temporário (útil para depuração)."""
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="assistentevoz_")
    os.close(fd)
    with open(path, "wb") as fh:
        fh.write(pcm_to_wav(pcm, rate))
    return path
