"""Fontes de áudio. Todas entregam PCM s16le estéreo em blocos de bytes."""
import math
import queue
import time

import numpy as np

BLOCK_SECONDS = 0.1


def to_stereo_s16(frames: np.ndarray, channels: int) -> bytes:
    """frames: float32 shape (n, channels) em [-1, 1] -> bytes s16le estéreo."""
    if channels == 1:
        frames = np.repeat(frames, 2, axis=1)
    elif channels > 2:
        frames = frames[:, :2]  # frente esquerda/direita
    frames = np.clip(frames, -1.0, 1.0)
    return (frames * 32767.0).astype("<i2").tobytes()


class SineSource:
    """Fonte de teste (sem Windows): tom de 440 Hz em tempo real."""

    def __init__(self, sample_rate=48000):
        self.sample_rate = sample_rate
        self._phase = 0

    def open(self):
        pass

    def close(self):
        pass

    def read(self):
        n = int(self.sample_rate * BLOCK_SECONDS)
        t = (self._phase + np.arange(n)) / self.sample_rate
        self._phase += n
        tone = (0.2 * np.sin(2 * math.pi * 440 * t)).astype(np.float32)
        time.sleep(BLOCK_SECONDS)
        return to_stereo_s16(np.stack([tone, tone], axis=1), 2)


class LoopbackSource:
    """Captura o som que sai pelos alto-falantes padrão do Windows (WASAPI loopback)."""

    def __init__(self):
        import pyaudiowpatch as pyaudio  # disponível apenas no Windows
        self._pyaudio = pyaudio
        self._pa = pyaudio.PyAudio()
        self._dev = self._pa.get_default_wasapi_loopback()
        self.sample_rate = int(self._dev["defaultSampleRate"])
        self._channels = int(self._dev["maxInputChannels"])
        self._q = queue.Queue(maxsize=8)  # ~160 ms de fila: latência limitada
        self._stream = None

    def open(self):
        pa = self._pyaudio
        self._stream = self._pa.open(
            format=pa.paFloat32,
            channels=self._channels,
            rate=self.sample_rate,
            input=True,
            input_device_index=self._dev["index"],
            frames_per_buffer=int(self.sample_rate * 0.02),
            stream_callback=self._callback,
        )
        self._stream.start_stream()

    def _callback(self, in_data, frame_count, time_info, status):
        frames = np.frombuffer(in_data, dtype=np.float32).reshape(-1, self._channels).copy()
        block = to_stereo_s16(frames, self._channels)
        try:
            self._q.put_nowait(block)
        except queue.Full:
            # Fila cheia = envio atrasado: descarta o áudio mais antigo para não acumular delay
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(block)
            except queue.Full:
                pass
        return (None, self._pyaudio.paContinue)

    def read(self):
        try:
            return self._q.get(timeout=BLOCK_SECONDS)
        except queue.Empty:
            # Sem som tocando o loopback fica mudo: envia silêncio para manter o celular tocando.
            return b"\x00" * (int(self.sample_rate * BLOCK_SECONDS) * 4)

    def close(self):
        try:
            if self._stream is not None:
                self._stream.stop_stream()
                self._stream.close()
        finally:
            self._pa.terminate()
