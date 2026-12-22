"""Teste do protocolo sem celular: simula o AudioReceiver do APK em 127.0.0.1:47123."""
import socket
import threading
import time

import engine
from audio_sources import SineSource

RECEIVED = bytearray()
HEADER = {}


def fake_phone(ready: threading.Event, stop_after: float):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((engine.HOST, engine.PORT))
    srv.listen(1)
    ready.set()
    conn, _ = srv.accept()
    # Mesma lógica do handleStream: lê 12 bytes de cabeçalho e valida como o APK.
    hdr = b""
    while len(hdr) < 12:
        hdr += conn.recv(12 - len(hdr))
    assert hdr[:4] == b"ABRG", hdr
    rate = (hdr[9] << 8 | hdr[8]) | (hdr[10] << 16) | (hdr[11] << 24)
    HEADER["rate"] = rate
    t_end = time.time() + stop_after
    conn.settimeout(0.5)
    while time.time() < t_end:
        try:
            data = conn.recv(8192)
            if not data:
                break
            RECEIVED.extend(data)
        except socket.timeout:
            pass
    conn.close()
    srv.close()


def main():
    states = []
    ready = threading.Event()
    t = threading.Thread(target=fake_phone, args=(ready, 3.0), daemon=True)
    t.start()
    ready.wait(5)

    eng = engine.Engine(lambda: SineSource(48000), adb_path=None,
                        on_state=lambda s, m: states.append((s, m)),
                        on_stats=lambda b, k: None)
    eng.start()
    time.sleep(2.5)
    eng.stop()
    eng.join(5)
    t.join(5)

    assert HEADER["rate"] == 48000, HEADER
    assert len(RECEIVED) % 4 == 0, len(RECEIVED)
    assert len(RECEIVED) > 48000 * 4, len(RECEIVED)  # ~2 s de áudio
    print("cabeçalho OK, taxa:", HEADER["rate"])
    print("bytes PCM recebidos:", len(RECEIVED), "(múltiplo de 4:", len(RECEIVED) % 4 == 0, ")")
    print("estados:", [s for s, _ in states])
    print("TODOS OS TESTES PASSARAM")


if __name__ == "__main__":
    main()
