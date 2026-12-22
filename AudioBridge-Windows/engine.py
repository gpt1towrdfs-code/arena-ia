"""Núcleo do AudioBridge (lado PC).

Protocolo (extraído do APK 1.0, classe AudioReceiver):
  - O celular escuta em 127.0.0.1:47123 (porta local do aparelho).
  - O PC alcança essa porta via `adb forward tcp:47123 tcp:47123` (USB).
  - Cabeçalho de 12 bytes: b"ABRG" + 4 bytes reservados + taxa (uint32 little-endian).
  - Depois do cabeçalho: PCM signed 16-bit little-endian, estéreo, na taxa do cabeçalho.
"""
import os
import shutil
import socket
import struct
import subprocess
import threading
import time

MAGIC = b"ABRG"
PORT = 47123
HOST = "127.0.0.1"
MIN_RATE = 8000
MAX_RATE = 192000

STATE_STOPPED = 0
STATE_WAITING = 1
STATE_PLAYING = 2
STATE_ERROR = 3


def build_header(sample_rate: int) -> bytes:
    if not MIN_RATE <= sample_rate <= MAX_RATE:
        raise ValueError(f"Taxa de áudio não suportada: {sample_rate}")
    return MAGIC + b"\x00\x00\x00\x00" + struct.pack("<I", sample_rate)


def find_adb(app_dir: str):
    for candidate in (os.path.join(app_dir, "adb", "adb.exe"),
                      os.path.join(app_dir, "adb.exe")):
        if os.path.isfile(candidate):
            return candidate
    return shutil.which("adb")


def adb_forward(adb: str):
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW no Windows
    r = subprocess.run([adb, "forward", f"tcp:{PORT}", f"tcp:{PORT}"],
                       capture_output=True, text=True, timeout=15,
                       creationflags=flags)
    return r.returncode == 0, (r.stderr or r.stdout or "").strip()


class Engine(threading.Thread):
    """Captura o áudio (source) e envia ao celular, reconectando sozinho."""

    def __init__(self, source_factory, adb_path, on_state, on_stats):
        super().__init__(name="AudioBridge-Sender", daemon=True)
        self.source_factory = source_factory  # cria a captura dentro da thread
        self.source = None
        self.adb_path = adb_path
        self.on_state = on_state      # (state:int, message:str)
        self.on_stats = on_stats      # (bytes_sent:int, kbps:float)
        self._stop_evt = threading.Event()
        self._sock = None
        self.bytes_sent = 0

    def stop(self):
        self._stop_evt.set()
        s = self._sock
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def run(self):
        failed = False
        try:
            self._loop()
        except Exception as e:  # erro de áudio ou inesperado
            failed = True
            self.on_state(STATE_ERROR, f"Erro: {e}")
        finally:
            if self.source is not None:
                try:
                    self.source.close()
                except Exception:
                    pass
            if not failed:
                self.on_state(STATE_STOPPED, "Desconectado")

    def _loop(self):
        self.on_state(STATE_WAITING, "Iniciando...")
        self.source = self.source_factory()
        self.source.open()
        while not self._stop_evt.is_set():
            self.on_state(STATE_WAITING, "Aguardando o celular...")

            if self.adb_path:
                ok, msg = adb_forward(self.adb_path)
                if not ok:
                    self.on_state(STATE_WAITING, f"ADB: {msg or 'falha no adb forward'}")
                    self._stop_evt.wait(2)
                    continue

            try:
                sock = socket.create_connection((HOST, PORT), timeout=3)
            except OSError:
                self._stop_evt.wait(2)
                continue

            self._sock = sock
            try:
                sock.settimeout(None)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                # Buffer de envio pequeno: evita que o TCP acumule áudio (delay)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)
                sock.sendall(build_header(self.source.sample_rate))
                self.on_state(STATE_PLAYING, "Enviando áudio do PC")
                last_t, last_bytes = time.monotonic(), self.bytes_sent
                while not self._stop_evt.is_set():
                    chunk = self.source.read()
                    sock.sendall(chunk)
                    self.bytes_sent += len(chunk)
                    now = time.monotonic()
                    if now - last_t >= 2.0:
                        kbps = (self.bytes_sent - last_bytes) * 8 / 1000 / (now - last_t)
                        self.on_stats(self.bytes_sent, kbps)
                        last_t, last_bytes = now, self.bytes_sent
            except (OSError, ValueError):
                if not self._stop_evt.is_set():
                    self.on_state(STATE_WAITING, "Celular desconectado. Aguardando...")
            finally:
                self._sock = None
                try:
                    sock.close()
                except OSError:
                    pass
