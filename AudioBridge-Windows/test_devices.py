"""Testes de vários celulares (sem Windows, sem celular de verdade).

Simula dois aparelhos (um Samsung e um Motorola) e verifica: os nomes na
lista, o `adb -s <serial> forward` do aparelho escolhido, a troca de destino
no meio da transmissão e a troca automática quando o escolhido desconecta.
"""
import socket
import threading
import time
from types import SimpleNamespace

import engine
from audio_sources import SineSource
from controller import Controller
from engine import AdbDevice

SAMSUNG = AdbDevice(serial="R5CT111AAAA", state="device", brand="samsung",
                    manufacturer="samsung", model="SM-G991B", device="o1s")
MOTOROLA = AdbDevice(serial="ZT53222BBBB", state="device", brand="motorola",
                     manufacturer="motorola", model="moto g84 5G", device="rhode")


def wait_until(predicate, timeout=8.0, what="condição"):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"tempo esgotado esperando: {what}")


# -- nomes e parsing ---------------------------------------------------------
def test_labels():
    assert SAMSUNG.label == "Samsung SM-G991B", SAMSUNG.label
    assert MOTOROLA.label == "Motorola moto g84 5G", MOTOROLA.label
    # modelo que já traz a marca não duplica
    d = AdbDevice(serial="X1", brand="motorola", model="Motorola Edge 40")
    assert d.label == "Motorola Edge 40", d.label
    # sem marca/modelo: usa o serial
    assert AdbDevice(serial="emulator-5554").label == "emulator-5554"
    print("nomes dos aparelhos OK:", SAMSUNG.label, "|", MOTOROLA.label)


def test_parse():
    out = ("List of devices attached\n"
           "R5CT111AAAA\tdevice\n"
           "ZT53222BBBB\tdevice\n"
           "PIXEL99\tunauthorized\n"
           "\n* daemon not running; starting now at tcp:5037\n")
    devs = engine.parse_adb_devices(out)
    assert [d.serial for d in devs] == ["R5CT111AAAA", "ZT53222BBBB", "PIXEL99"], devs
    assert not devs[2].ready and devs[0].ready

    # `adb devices -l`: mesmo não autorizado, o modelo vem na linha
    out_l = ("List of devices attached\n"
             "R5CT111AAAA device product:o1s model:SM_G991B device:o1s transport_id:1\n"
             "ZT53222BBBB unauthorized product:rhode model:XT2311_5 device:rhode transport_id:2\n"
             "PIXEL99 offline product:husky model:Pixel_8_Pro device:husky transport_id:3\n")
    devs_l = engine.parse_adb_devices(out_l)
    assert devs_l[0].label == "Samsung SM-G991B", devs_l[0]
    assert devs_l[1].label == "Motorola XT2311 5", devs_l[1]
    assert not devs_l[1].ready and devs_l[1].state == "unauthorized"
    assert devs_l[2].label == "Google Pixel 8 Pro", devs_l[2]
    print("parse de `adb devices -l` (não autorizado reconhecível) OK")

    props = engine.parse_getprops("[ro.product.brand]: [samsung]\n"
                                  "[ro.product.model]: [SM-G991B]\n"
                                  "[ro.product.device]: [o1s]\n"
                                  "linha sem formato\n")
    d = engine.device_from_props("R5CT111AAAA", "device", props)
    assert d.label == "Samsung SM-G991B", d
    print("parse de `adb devices`/`getprop` OK")


def test_list_devices_busca_nome_por_serial():
    calls = []
    props_by_serial = {
        SAMSUNG.serial: "[ro.product.brand]: [samsung]\n[ro.product.model]: [SM-G991B]\n",
        MOTOROLA.serial: "[ro.product.brand]: [motorola]\n[ro.product.model]: [moto g84 5G]\n",
    }

    def fake_run(args, timeout=15):
        calls.append(list(args))
        if args[1] == "devices":
            out = ("List of devices attached\n"
                   f"{SAMSUNG.serial}\tdevice product:o1s model:SM_G991B device:o1s transport_id:1\n"
                   f"{MOTOROLA.serial}\tdevice product:rhode model:XT2311_5 device:rhode transport_id:2\n")
        elif "shell" in args:
            out = props_by_serial[args[args.index("-s") + 1]]
        else:
            out = ""
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    original = engine._run_adb
    engine._run_adb = fake_run
    try:
        devs = engine.list_devices("adb")
    finally:
        engine._run_adb = original
    assert [d.label for d in devs] == ["Samsung SM-G991B", "Motorola moto g84 5G"], devs
    assert ["adb", "devices", "-l"] in calls, calls
    assert ["adb", "-s", SAMSUNG.serial, "shell", "getprop"] in calls, calls
    print("list_devices com nome por aparelho OK")


def test_adb_forward_usa_serial_escolhido():
    calls = []

    def fake_run(args, timeout=15):
        calls.append(list(args))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    original = engine._run_adb
    engine._run_adb = fake_run
    try:
        ok, _ = engine.adb_forward("adb", MOTOROLA.serial, (SAMSUNG.serial,))
    finally:
        engine._run_adb = original
    assert ok
    forward = ["adb", "-s", MOTOROLA.serial, "forward", "tcp:47123", "tcp:47123"]
    assert forward in calls, calls
    removed = ["adb", "-s", SAMSUNG.serial, "forward", "--remove", "tcp:47123"]
    assert removed in calls, calls
    # nunca faz forward "pelado" (que falha com mais de um aparelho)
    assert ["adb", "forward", "tcp:47123", "tcp:47123"] not in calls, calls
    print("adb -s <serial> forward OK")


# -- Controller: seleção e troca automática -----------------------------------
def test_controller_seleciona_e_troca_quando_desconecta():
    fake = {"devices": [SAMSUNG, MOTOROLA]}
    changes = []
    c = Controller(lambda: SineSource(48000), "adb", lambda s, m: None,
                   devices_provider=lambda: list(fake["devices"]),
                   on_device_change=lambda devs, sel: changes.append((list(devs), sel)))
    try:
        c.refresh_devices()
        assert c.selected_serial == SAMSUNG.serial, c.selected_serial  # 1º sozinho

        c.select_device(MOTOROLA.serial)
        assert c.selected_serial == MOTOROLA.serial
        assert c.device_label() == "Motorola moto g84 5G", c.device_label()

        # o escolhido desconecta: cai automaticamente para o outro
        fake["devices"] = [SAMSUNG]
        c.refresh_devices()
        assert c.selected_serial == SAMSUNG.serial, c.selected_serial

        # nenhum conectado: a preferência NÃO é apagada
        fake["devices"] = []
        c.refresh_devices()
        assert c.selected_serial == SAMSUNG.serial, c.selected_serial

        selections = [sel for _, sel in changes]
        assert MOTOROLA.serial in selections and SAMSUNG.serial in selections, selections
        print("seleção/troca automática no Controller OK")
    finally:
        c.shutdown()


# -- Engine: resolver escolhe o aparelho certo --------------------------------
def test_engine_resolve_aparelho_escolhido():
    eng = engine.Engine(lambda: SineSource(48000), "adb",
                        lambda s, m: None, lambda sent, kbps: None,
                        device_serial=lambda: MOTOROLA.serial,
                        devices_provider=lambda: [SAMSUNG, MOTOROLA])
    serial, label, known, _ = eng._resolve_target()
    assert serial == MOTOROLA.serial and label == "Motorola moto g84 5G", (serial, label)
    assert set(known) == {SAMSUNG.serial, MOTOROLA.serial}
    print("Engine resolve o aparelho escolhido OK")


# -- Integração: dois celulares, troca no meio da transmissão ------------------
def fake_phone_multi(received, stop_evt):
    """Aceita conexões em sequência e guarda os cabeçalhos recebidos."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((engine.HOST, engine.PORT))
    srv.listen(5)
    srv.settimeout(0.5)
    while not stop_evt.is_set():
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        conn.settimeout(0.5)
        hdr = b""
        while len(hdr) < 12:
            try:
                chunk = conn.recv(12 - len(hdr))
            except socket.timeout:
                continue
            if not chunk:
                break
            hdr += chunk
        if hdr[:4] == b"ABRG":
            received.append(hdr)
        end = time.time() + 30
        while not stop_evt.is_set() and time.time() < end:
            try:
                data = conn.recv(8192)
            except socket.timeout:
                continue
            if not data:
                break
        conn.close()
    srv.close()


def test_trocar_destino_no_meio_da_transmissao():
    received = []
    forwards = []
    stop_evt = threading.Event()
    t = threading.Thread(target=fake_phone_multi, args=(received, stop_evt), daemon=True)
    t.start()
    time.sleep(0.2)

    def fake_run(args, timeout=15):
        if "forward" in args and "--remove" not in args:
            forwards.append(args[args.index("-s") + 1])
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    original = engine._run_adb
    engine._run_adb = fake_run
    fake = {"devices": [SAMSUNG, MOTOROLA]}
    states = []
    c = Controller(lambda: SineSource(48000), "adb",
                   lambda s, m: states.append((s, m)),
                   devices_provider=lambda: list(fake["devices"]),
                   device_poll_seconds=0.2)
    try:
        c.connect()
        wait_until(lambda: forwards and forwards[-1] == SAMSUNG.serial,
                   what="forward para o Samsung")
        wait_until(lambda: len(received) >= 1, what="áudio chegando no Samsung")
        assert any("Samsung" in m for _, m in states), states

        c.select_device(MOTOROLA.serial)
        wait_until(lambda: forwards and forwards[-1] == MOTOROLA.serial,
                   what="forward trocado para o Motorola")
        wait_until(lambda: len(received) >= 2, what="áudio chegando no Motorola")
        assert any("Motorola" in m for _, m in states), states
        print("troca de Samsung -> Motorola no meio da transmissão OK:",
              "forwards=", forwards, "| mensagens Motorola:",
              [m for _, m in states if "Motorola" in m][-1:])
    finally:
        c.shutdown()
        stop_evt.set()
        engine._run_adb = original
        t.join(5)


if __name__ == "__main__":
    test_labels()
    test_parse()
    test_list_devices_busca_nome_por_serial()
    test_adb_forward_usa_serial_escolhido()
    test_controller_seleciona_e_troca_quando_desconecta()
    test_engine_resolve_aparelho_escolhido()
    test_trocar_destino_no_meio_da_transmissao()
    print("TODOS OS TESTES DE VÁRIOS APARELHOS PASSARAM")
