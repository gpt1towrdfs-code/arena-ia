"""Controlador do AudioBridge: liga/desliga a transmissão e tenta de novo sozinho após erros.
Não depende de interface gráfica, por isso pode ser testado em qualquer sistema."""
import threading

import engine
from engine import STATE_ERROR, STATE_STOPPED, STATE_WAITING


class Controller:
    def __init__(self, source_factory, adb_path, on_change, retry_seconds=5.0):
        self._source_factory = source_factory
        self._adb_path = adb_path
        self._on_change = on_change          # (state:int, message:str)
        self._retry_seconds = retry_seconds
        self._engine = None
        self._lock = threading.Lock()
        self._closing = False
        self.state = STATE_STOPPED
        self.message = "Desconectado"
        self.sent = 0
        self.kbps = 0.0

    def is_connected(self):
        eng = self._engine
        return eng is not None and eng.is_alive()

    def connect(self):
        with self._lock:
            if self._closing or self.is_connected():
                return
            self._engine = engine.Engine(self._source_factory, self._adb_path,
                                         self._on_engine_state, self._on_engine_stats)
            self._engine.start()
        self._emit(STATE_WAITING, "Iniciando...")

    def disconnect(self):
        with self._lock:
            eng = self._engine
        if eng is not None:
            eng.stop()

    def shutdown(self):
        self._closing = True
        self.disconnect()

    def _emit(self, state, message):
        self.state = state
        self.message = message
        try:
            self._on_change(state, message)
        except Exception:
            pass  # a interface nunca deve derrubar a transmissão

    def _on_engine_state(self, state, message):
        self._emit(state, message)
        if state == STATE_ERROR and not self._closing:
            # Erro (ex.: áudio ainda não disponível ao ligar o PC): tenta de novo sozinho
            timer = threading.Timer(self._retry_seconds, self.connect)
            timer.daemon = True
            timer.start()

    def _on_engine_stats(self, sent, kbps):
        self.sent = sent
        self.kbps = kbps
