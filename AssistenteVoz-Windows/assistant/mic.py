"""Captura do microfone com detecção de atividade de voz (VAD).

Usa o `pyaudio` (instalado junto com o PyAudioWPatch no Windows) para ler o
microfone em 16 kHz mono e um VAD simples baseado no volume RMS, com ruído de
fundo adaptativo. É o que permite ao Jarvis distinguir "silêncio" de
"Jarvis, abrir arena" sem precisar de modelo de palavra de ativação.
"""
import queue
import threading
import time
from typing import Optional

import numpy as np

SAMPLE_RATE = 16000
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 320 amostras


def rms(samples: np.ndarray) -> float:
    """Volume médio (RMS) do bloco de áudio."""
    if samples is None or len(samples) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples))))


class VoiceActivity:
    """Detector de fala por energia, com ruído de fundo adaptativo."""

    def __init__(self, limiar: float = 0.012, multiplicador: float = 3.0,
                 hangover: float = 0.35):
        self.limiar = limiar
        self.multiplicador = multiplicador
        self.hangover = hangover          # segundos de fala mantida após o volume cair
        self._ruido = 0.004
        self._ultimo_fala = 0.0

    def is_speech(self, samples: np.ndarray, agora: Optional[float] = None) -> bool:
        agora = agora if agora is not None else time.monotonic()
        nivel = rms(samples)
        if nivel < self.limiar:
            # possivelmente ruído: atualiza o piso de ruído
            self._ruido = 0.95 * self._ruido + 0.05 * nivel
            return agora - self._ultimo_fala < self.hangover
        self._ultimo_fala = agora
        return nivel >= max(self.limiar, self._ruido * self.multiplicador)

    @property
    def ruido(self) -> float:
        return self._ruido


class Microfone:
    """Microfone do Windows em 16 kHz mono."""

    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._pa = None
        self._stream = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------- ciclo
    def abrir(self) -> bool:
        with self._lock:
            if self._stream is not None:
                return True
            try:
                import pyaudio
            except Exception:
                return False
            try:
                self._pa = pyaudio.PyAudio()
                self._stream = self._pa.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=self.sample_rate,
                    input=True,
                    frames_per_buffer=FRAME_SAMPLES,
                )
                return True
            except Exception:
                self._stream = None
                if self._pa is not None:
                    try:
                        self._pa.terminate()
                    except Exception:
                        pass
                    self._pa = None
                return False

    def fechar(self) -> None:
        with self._lock:
            if self._stream is not None:
                try:
                    self._stream.stop_stream()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
            if self._pa is not None:
                try:
                    self._pa.terminate()
                except Exception:
                    pass
                self._pa = None

    @property
    def aberto(self) -> bool:
        return self._stream is not None

    # ------------------------------------------------------------ leitura
    def ler(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        """Lê um bloco de ~20 ms. Devolve None se não chegou nada a tempo."""
        if self._stream is None:
            return None
        try:
            dados = self._stream.read(FRAME_SAMPLES, exception_on_overflow=False)
        except Exception:
            return None
        if not dados:
            return None
        return np.frombuffer(dados, dtype=np.int16).astype(np.float32) / 32768.0

    def acumular(self, segundos: float) -> np.ndarray:
        """Grava por um tempo fixo (usado nos testes)."""
        total = max(0, int(segundos * 1000 / FRAME_MS))
        blocos = []
        for _ in range(total):
            bloco = self.ler(timeout=FRAME_MS / 1000.0 + 0.05)
            if bloco is not None:
                blocos.append(bloco)
        if not blocos:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(blocos)

    def gravar_ate_silencio(self, vad: VoiceActivity, max_segundos: float = 12.0,
                             silencio_segundos: float = 1.2) -> np.ndarray:
        """Grava enquanto houver voz e devolve quando ficar em silêncio."""
        blocos = []
        inicio = time.monotonic()
        ultimo_som = inicio
        while time.monotonic() - inicio < max_segundos:
            bloco = self.ler(timeout=FRAME_MS / 1000.0 + 0.05)
            if bloco is None:
                break
            blocos.append(bloco)
            if vad.is_speech(bloco):
                ultimo_som = time.monotonic()
            elif time.monotonic() - ultimo_som >= silencio_segundos:
                break
        if not blocos:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(blocos)


class Mixer:
    """Fila de blocos para o loop de escuta contínua."""

    def __init__(self, maxsize: int = 200):
        self.q: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=maxsize)

    def put(self, bloco: np.ndarray) -> None:
        try:
            self.q.put_nowait(bloco)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                self.q.put_nowait(bloco)
            except queue.Full:
                pass

    def get(self, timeout: float = 0.2) -> Optional[np.ndarray]:
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None
