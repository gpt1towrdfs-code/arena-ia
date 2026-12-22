"""Testes do controlador (sem interface e sem Windows).
Simula o celular (receptor do APK) e verifica: conexão, desconexão e nova tentativa após erro."""
import socket
import threading
import time

import engine
from audio_sources import SineSource
from controller import Controller
from engine import STATE_ERROR, STATE_PLAYING, STATE_STOPPED, STATE_WAITING


def fake_phone(received, stop_after):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((engine.HOST, engine.PORT))
    srv.listen(5)
    srv.settimeout(stop_after)
    try:
        conn, _ = srv.accept()
        conn.settimeout(0.5)
        hdr = conn.recv(12)
        assert hdr[:4] == b"ABRG", hdr
        end = time.time() + stop_after - 1
        while time.time() < end:
            try:
                data = conn.recv(8192)
                if not data:
                    break
                received.extend(data)
            except socket.timeout:
                pass
        conn.close()
    except socket.timeout:
        pass
    finally:
        srv.close()


def test_connect_stream_disconnect():
    states = []
    received = bytearray()
    t = threading.Thread(target=fake_phone, args=(received, 8), daemon=True)
    t.start()
    time.sleep(0.2)
    c = Controller(lambda: SineSource(48000), None,
                   lambda s, m: states.append(s))
    c.connect()
    time.sleep(2.5)
    assert c.state == STATE_PLAYING, c.message
    assert c.is_connected()
    c.disconnect()
    time.sleep(1.0)
    assert not c.is_connected()
    assert c.state == STATE_STOPPED, c.message
    t.join(10)
    assert len(received) > 48000 * 4 // 2, len(received)
    assert STATE_WAITING in states and STATE_PLAYING in states
    print("conexão/desconexão OK, bytes:", len(received))


def test_retry_after_error():
    calls = {"n": 0}
    states = []

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("áudio ainda não disponível")
        return SineSource(48000)

    c = Controller(flaky, None, lambda s, m: states.append(s), retry_seconds=0.5)
    c.connect()
    time.sleep(1.0)
    c.shutdown()
    time.sleep(0.5)
    assert STATE_ERROR in states, states
    assert calls["n"] >= 2, calls
    print("nova tentativa após erro OK, tentativas:", calls["n"])


if __name__ == "__main__":
    test_retry_after_error()
    test_connect_stream_disconnect()
    print("TODOS OS TESTES DO CONTROLADOR PASSARAM")
