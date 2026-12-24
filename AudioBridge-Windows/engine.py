"""Núcleo do AudioBridge (lado PC).

Protocolo (extraído do APK 1.0, classe AudioReceiver):
  - O celular escuta em 127.0.0.1:47123 (porta local do aparelho).
  - O PC alcança essa porta via `adb forward tcp:47123 tcp:47123` (USB).
  - Cabeçalho de 12 bytes: b"ABRG" + 4 bytes reservados + taxa (uint32 little-endian).
  - Depois do cabeçalho: PCM signed 16-bit little-endian, estéreo, na taxa do cabeçalho.

Vários celulares ao mesmo tempo:
  - Com mais de um aparelho conectado, `adb forward` sem `-s` falha
    ("more than one device/emulator"). Por isso todo comando passa a usar
    `adb -s <serial> ...` para o aparelho escolhido.
  - `list_devices()` lista os aparelhos (`adb devices`) e busca o nome de cada
    um (`getprop ro.product.brand/model`), ex.: "Samsung SM-G991B",
    "Motorola moto g84 5G", para o usuário escolher na bandeja do Windows.
"""
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
from dataclasses import dataclass

MAGIC = b"ABRG"
PORT = 47123
HOST = "127.0.0.1"
MIN_RATE = 8000
MAX_RATE = 192000

STATE_STOPPED = 0
STATE_WAITING = 1
STATE_PLAYING = 2
STATE_ERROR = 3

# Nome bonito da marca para mostrar na lista (getprop vem minúsculo: "samsung")
_BRAND_LABELS = {
    "samsung": "Samsung",
    "motorola": "Motorola",
    "google": "Google",
    "xiaomi": "Xiaomi",
    "redmi": "Redmi",
    "poco": "POCO",
    "oneplus": "OnePlus",
    "asus": "ASUS",
    "sony": "Sony",
    "lg": "LG",
    "huawei": "Huawei",
    "honor": "Honor",
    "realme": "realme",
    "oppo": "OPPO",
    "vivo": "vivo",
    "nokia": "Nokia",
}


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


def _run_adb(args, timeout=15):
    """Roda um comando adb sem janela; erro de execução vira returncode != 0."""
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW no Windows
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(args, returncode=-1, stdout="", stderr=str(e))


@dataclass(frozen=True)
class AdbDevice:
    """Um aparelho visto pelo `adb devices`, com o nome legível para o usuário."""
    serial: str
    state: str = "device"          # device, unauthorized, offline, ...
    brand: str = ""
    manufacturer: str = ""
    model: str = ""
    device: str = ""               # nome de código (ro.product.device), reserva

    @property
    def ready(self) -> bool:
        """Só aparelho autorizado ("device") recebe áudio."""
        return self.state == "device"

    @property
    def label(self) -> str:
        """Nome para mostrar na lista, ex.: "Samsung SM-G991B", "Motorola moto g84 5G"."""
        brand = _BRAND_LABELS.get((self.brand or self.manufacturer).lower(),
                                  (self.brand or self.manufacturer).title())
        model = self.model or self.device
        if brand and model:
            # Evita "Motorola Motorola moto..." quando o modelo já traz a marca
            return model if model.lower().startswith((self.brand or "").lower()) \
                and (self.brand or self.manufacturer).lower() in model.lower()[:len(brand) + 1] \
                else f"{brand} {model}"
        return model or brand or self.serial

    @property
    def name(self) -> str:
        return self.label

    @property
    def short_serial(self) -> str:
        s = self.serial or ""
        return s if len(s) <= 10 else f"...{s[-4:]}"


def _infer_brand(model: str) -> str:
    """Marca pelo prefixo do modelo (para aparelhos ainda não autorizados,
    onde o `shell getprop` não responde mas o `adb devices -l` já entrega
    o modelo). Ex.: SM-* é Samsung, XT* é Motorola, Pixel é Google."""
    m = (model or "").upper()
    if m.startswith("SM-") or m.startswith("SM_"):
        return "samsung"
    if m.startswith("XT") and len(m) > 2 and m[2].isdigit():
        return "motorola"
    if m.startswith("PIXEL"):
        return "google"
    return ""


def parse_adb_devices(output: str):
    """Parseia `adb devices -l`: serial, estado e os campos extras da linha
    (product/model/device), ignorando o cabeçalho.

    O `-l` importa para aparelho ainda não autorizado/offline: o `shell`
    dele não responde `getprop`, mas a linha já traz o modelo — sem isso o
    segundo celular aparecia na lista só com o serial, irreconhecível.
    """
    devices = []
    for line in (output or "").splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        extras = {}
        for token in parts[2:]:
            if ":" in token:
                key, value = token.split(":", 1)
                extras[key] = value
        model = extras.get("model", "").replace("_", " ")
        if model.upper().startswith("SM "):   # SM_G991B no -l é o SM-G991B
            model = "SM-" + model[3:]
        devices.append(AdbDevice(
            serial=serial,
            state=state,
            brand=_infer_brand(model),
            model=model,
            device=extras.get("device", "") or extras.get("product", ""),
        ))
    return devices


_GETPROP_RE = re.compile(r"^\[(.+)\]:\s*\[(.*)\]\s*$")


def parse_getprops(output: str) -> dict:
    """Parseia `adb shell getprop`: "[chave]: [valor]" por linha."""
    props = {}
    for line in (output or "").splitlines():
        m = _GETPROP_RE.match(line.strip())
        if m:
            props[m.group(1)] = m.group(2)
    return props


def device_from_props(serial: str, state: str, props: dict) -> AdbDevice:
    return AdbDevice(
        serial=serial,
        state=state,
        brand=props.get("ro.product.brand", ""),
        manufacturer=props.get("ro.product.manufacturer", ""),
        model=(props.get("ro.product.model", "")
               or props.get("ro.product.market_model", "")
               or props.get("ro.product.name", "")),
        device=props.get("ro.product.device", ""),
    )


def list_devices(adb: str):
    """Todos os aparelhos do `adb devices -l`, com marca/modelo de cada um.

    Nos autorizados o nome bonito (ex.: "Motorola moto g84 5G") vem do
    `shell getprop`; nos demais (não autorizado/offline) o `shell` nem
    responde, então fica o modelo que o próprio `devices -l` já entrega.
    """
    if not adb:
        return []
    r = _run_adb([adb, "devices", "-l"], timeout=10)
    devices = parse_adb_devices(r.stdout if r.returncode == 0 else "")
    result = []
    for dev in devices:
        if dev.ready:
            g = _run_adb([adb, "-s", dev.serial, "shell", "getprop"], timeout=10)
            props = parse_getprops(g.stdout if g.returncode == 0 else "")
            by_props = device_from_props(dev.serial, dev.state, props)
            # getprop vazio (shell falhou) não apaga o que o -l já entregou
            result.append(AdbDevice(
                serial=dev.serial,
                state=dev.state,
                brand=by_props.brand or dev.brand,
                manufacturer=by_props.manufacturer or dev.manufacturer,
                model=by_props.model or dev.model,
                device=by_props.device or dev.device,
            ))
        else:
            result.append(dev)
    return result


def adb_forward(adb: str, serial=None, other_serials=()):
    """`adb -s <serial> forward tcp:47123 tcp:47123` para o aparelho escolhido.

    Sem `serial` mantém o comportamento antigo (só funciona com 1 aparelho).
    Antes de encaminhar, remove o encaminhamento anterior dessa porta nos
    aparelhos conhecidos: a porta local do PC só pode apontar para um celular
    por vez, então trocar de aparelho exige desfazer o forward antigo.
    """
    if serial:
        for s in dict.fromkeys([serial, *(other_serials or ())]):
            _run_adb([adb, "-s", s, "forward", "--remove", f"tcp:{PORT}"], timeout=5)
        r = _run_adb([adb, "-s", serial, "forward", f"tcp:{PORT}", f"tcp:{PORT}"], timeout=15)
    else:
        r = _run_adb([adb, "forward", f"tcp:{PORT}", f"tcp:{PORT}"], timeout=15)
    return r.returncode == 0, (r.stderr or r.stdout or "").strip()


class Engine(threading.Thread):
    """Captura o áudio (source) e envia ao celular, reconectando sozinho.

    Escolha do aparelho (com vários conectados):
      - `devices_provider`: callable -> lista de AdbDevice (o Controller passa a
        lista que ele mantém atualizada na bandeja);
      - `device_serial`: serial fixo ou callable -> serial escolhido;
      - sem nenhum dos dois e com adb: descobre sozinho e usa o 1º aparelho
        autorizado (comportamento usado pelo Assistente de Voz, que copia só
        este arquivo — por isso nada daqui importa outro módulo novo).
    """

    def __init__(self, source_factory, adb_path, on_state, on_stats,
                 device_serial=None, device_label=None, devices_provider=None):
        super().__init__(name="AudioBridge-Sender", daemon=True)
        self.source_factory = source_factory  # cria a captura dentro da thread
        self.source = None
        self.adb_path = adb_path
        self.on_state = on_state      # (state:int, message:str)
        self.on_stats = on_stats      # (bytes_sent:int, kbps:float)
        self._device_serial = device_serial        # str ou callable -> str|None
        self._device_label = device_label          # callable(serial) -> str|None
        self.devices_provider = devices_provider   # callable -> [AdbDevice]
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

    # -- escolha do aparelho -------------------------------------------------
    def _wanted_serial(self):
        v = self._device_serial
        return v() if callable(v) else v

    def _label_for(self, serial, devices):
        if self._device_label is not None:
            try:
                label = self._device_label(serial)
            except Exception:
                label = None
            if label:
                return label
        for d in devices or ():
            if d.serial == serial:
                return d.label
        return serial

    def _resolve_target(self):
        """(serial, rótulo, seriais conhecidos, seriais detectados) do aparelho alvo.

        O alvo é o aparelho escolhido pelo usuário; se ele sumiu (desconectou),
        cai para o primeiro autorizado da lista. Sem aparelho pronto, serial é None.
        """
        wanted = self._wanted_serial()
        devices = None
        if self.devices_provider is not None:
            try:
                devices = list(self.devices_provider() or [])
            except Exception:
                devices = []
        elif self.adb_path and self._device_serial is None:
            devices = list_devices(self.adb_path)

        if devices is not None:
            known = tuple(d.serial for d in devices)
            ready = [d for d in devices if d.ready]
            chosen = next((d for d in ready if d.serial == wanted), None) if wanted else None
            if chosen is None and ready:
                chosen = ready[0]
            if chosen is None:
                return None, None, known, known
            return chosen.serial, self._label_for(chosen.serial, devices), known, known

        if wanted:  # serial fixo/chamável sem lista de aparelhos
            return wanted, self._label_for(wanted, []), (wanted,), (wanted,)
        return None, None, (), ()

    # -- transmissão ---------------------------------------------------------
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
            serial, label, known, detected = self._resolve_target()

            if self.adb_path:
                if serial is None:
                    if detected:
                        self.on_state(STATE_WAITING,
                                      "Celular detectado, mas não autorizado/offline. "
                                      "Autorize a Depuração USB no aparelho.")
                    else:
                        self.on_state(STATE_WAITING,
                                      "Nenhum celular conectado. Conecte por USB e "
                                      "abra o AudioBridge no celular.")
                    self._stop_evt.wait(2)
                    continue
                ok, msg = adb_forward(self.adb_path, serial, known)
                if not ok:
                    self.on_state(STATE_WAITING, f"ADB ({label}): {msg or 'falha no adb forward'}")
                    self._stop_evt.wait(2)
                    continue

            self.on_state(STATE_WAITING, "Aguardando o celular..." if not self.adb_path
                          else f"Aguardando o AudioBridge em {label}...")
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
                self.on_state(STATE_PLAYING,
                              f"Enviando áudio para {label}" if label else "Enviando áudio do PC")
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
