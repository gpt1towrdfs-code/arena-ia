"""Voz do Jarvis (TTS).

Backends, em ordem de preferência quando `tts_backend = auto`:

1. **Edge TTS** — vozes neuronais da Microsoft (a `pt-BR-AntonioNeural` é a
   mais "Jarvis" em português). Requer internet.
2. **OpenAI TTS** — usa a chave de API configurada (vozes `onyx`, `echo`...).
3. **SAPI do Windows (pyttsx3)** — offline, voz do sistema.

Se o áudio não puder ser reproduzido, o texto ainda é devolvido para ser
mostrado no painel e no indicador do topo da tela.
"""
import os
import shutil
import subprocess
import tempfile
import threading
from typing import Callable, Optional

# Vozes sugeridas (id do Edge TTS, rótulo amigável)
EDGE_VOICES = [
    ("pt-BR-AntonioNeural", "Jarvis (pt-BR, masculino)"),
    ("en-GB-RyanNeural", "Jarvis (en-GB, o clássico)"),
    ("en-US-AndrewNeural", "Andrew (en-US, masculino)"),
    ("en-US-BrianNeural", "Brian (en-US, masculino)"),
    ("en-GB-ThomasNeural", "Thomas (en-GB, masculino)"),
    ("pt-BR-ThalitaNeural", "Thalita (pt-BR, feminino)"),
    ("pt-PT-DuarteNeural", "Duarte (pt-PT, masculino)"),
    ("es-ES-XimenaNeural", "Ximena (es-ES, feminino)"),
]

OPENAI_VOICES = ["onyx", "echo", "fable", "alloy", "ash", "coral", "sage", "verse"]

VOZES_OPENAI = {
    "pt-BR-AntonioNeural": "onyx",
    "en-GB-RyanNeural": "onyx",
    "en-US-AndrewNeural": "echo",
    "en-US-BrianNeural": "echo",
    "en-GB-ThomasNeural": "onyx",
    "pt-BR-ThalitaNeural": "coral",
    "pt-PT-DuarteNeural": "onyx",
    "es-ES-XimenaNeural": "shimmer",
}


class TTSResult:
    """Resultado da fala: texto, se tocou o áudio e qual backend usou."""

    def __init__(self, text: str, played: bool, backend: str, error: str = ""):
        self.text = text
        self.played = played
        self.backend = backend
        self.error = error

    def __repr__(self):
        return f"<TTSResult backend={self.backend} played={self.played}>"


# ------------------------------------------------------------------ reprodução
def play_mp3(data: bytes) -> bool:
    """Reproduz bytes MP3 no Windows (ou em qualquer sistema com ffmpeg/mpv)."""
    if not data:
        return False
    path = None
    try:
        fd, path = tempfile.mkstemp(suffix=".mp3", prefix="jarvis_")
        os.close(fd)
        with open(path, "wb") as fh:
            fh.write(data)

        # 1) Windows Media Player (silencioso, sem abrir janela)
        if os.name == "nt":
            try:
                import win32com.client
                player = win32com.client.Dispatch("WMPlayer.OCX")
                player.URL = path
                player.control.Play()
                return True
            except Exception:
                pass

        # 2) Reprodução pelo programa padrão do sistema
        if os.name == "nt":
            try:
                os.startfile(path)  # type: ignore[attr-defined]
                return True
            except Exception:
                pass

        # 3) Players via linha de comando
        for exe, args in (("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
                          ("mpv", ["--really-quiet", "--no-video"]),
                          ("vlc", ["--intf", "dummy", "--play-and-exit"])):
            caminho = shutil.which(exe)
            if caminho:
                try:
                    subprocess.Popen([caminho] + args + [path],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
                except Exception:
                    continue

        # 4) afplay (macOS)
        if os.name == "posix" and shutil.which("afplay"):
            try:
                subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
            except Exception:
                pass
        return False
    except Exception:
        return False
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


# --------------------------------------------------------------------- backends
def _synth_edge(text: str, voice: str, rate: str = "+0%") -> Optional[bytes]:
    try:
        import asyncio
        import edge_tts
    except Exception:
        return None

    async def _run():
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        chunks = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                chunks.append(chunk["data"])
        return b"".join(chunks)

    try:
        return asyncio.run(_run())
    except Exception:
        return None


def _synth_openai(text: str, config) -> Optional[bytes]:
    if not config.has_ai:
        return None
    try:
        import requests
    except Exception:
        return None
    voz = VOZES_OPENAI.get(config.voice, "onyx")
    payload = {
        "model": config.provider_info.get("tts_model") or "tts-1",
        "voice": voz,
        "input": text,
        "response_format": "mp3",
    }
    headers = {"Authorization": f"Bearer {config.api_key}",
               "Content-Type": "application/json"}
    try:
        resp = requests.post(config.speech_url, headers=headers, json=payload, timeout=60)
        if resp.status_code >= 400:
            return None
        return resp.content
    except Exception:
        return None


def _synth_sapi(text: str, config) -> bool:
    """Fala offline com o SAPI do Windows (pyttsx3)."""
    try:
        import pyttsx3
    except Exception:
        return False
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 165)
        try:
            engine.setProperty("volume", 1.0)
        except Exception:
            pass
        engine.say(text)
        engine.runAndWait()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------- classe
class Speaker:
    """Fala textos com a voz configurada."""

    def __init__(self, config):
        self.config = config
        self._lock = threading.Lock()
        self._last_backend = ""

    @property
    def last_backend(self) -> str:
        return self._last_backend

    def speak(self, text: str, on_start: Optional[Callable] = None,
              on_end: Optional[Callable] = None) -> TTSResult:
        """Fala o texto (bloqueante). Chama on_start/on_end para atualizar a UI."""
        texto = (text or "").strip()
        if not texto:
            return TTSResult("", False, "nenhum")
        with self._lock:
            if on_start:
                try:
                    on_start()
                except Exception:
                    pass
            backend = str(self.config.get("tts_backend") or "auto").lower()
            played = False
            usado = ""
            audio = None

            def _edge():
                nonlocal played, usado, audio
                audio = _synth_edge(texto, self.config.voice)
                if audio:
                    usado = "edge-tts"
                    played = play_mp3(audio)
                    if not played:
                        played = _synth_sapi(texto, self.config)
                        usado = "sapi" if played else "edge-tts(sem áudio)"

            def _openai():
                nonlocal played, usado, audio
                audio = _synth_openai(texto, self.config)
                if audio:
                    usado = "openai-tts"
                    played = play_mp3(audio)
                    if not played:
                        played = _synth_sapi(texto, self.config)
                        usado = "sapi" if played else "openai-tts(sem áudio)"

            def _sapi():
                nonlocal played, usado
                usado = "sapi"
                played = _synth_sapi(texto, self.config)

            try:
                if backend == "edge":
                    _edge()
                elif backend == "openai":
                    _openai()
                elif backend == "sapi":
                    _sapi()
                else:  # auto
                    _edge()
                    if not played:
                        _openai()
                    if not played:
                        _sapi()
            except Exception as exc:
                usado = usado or "erro"
                played = False
                if on_end:
                    try:
                        on_end()
                    except Exception:
                        pass
                return TTSResult(texto, False, usado, str(exc))

            self._last_backend = usado
            if on_end:
                try:
                    on_end()
                except Exception:
                    pass
            return TTSResult(texto, played, usado)

    def speak_async(self, text: str, on_start=None, on_end=None) -> threading.Thread:
        """Fala em uma thread (para não travar a interface)."""
        thread = threading.Thread(target=self.speak, args=(text, on_start, on_end),
                                  name="AssistenteVoz-TTS", daemon=True)
        thread.start()
        return thread
