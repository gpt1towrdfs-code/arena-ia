"""Controlador do AudioBridge: liga/desliga a transmissão e tenta de novo sozinho após erros.
Não depende de interface gráfica, por isso pode ser testado em qualquer sistema.

Vários celulares: mantém a lista de aparelhos USB (`adb devices`) atualizada
numa thread própria e guarda qual deles recebe o áudio. Com um aparelho só,
ele é escolhido sozinho; com dois ou mais (ex.: um Samsung e um Motorola), a
bandeja mostra todos e `select_device()` troca o destino na hora — inclusive
no meio da transmissão, reiniciando o envio para o aparelho escolhido.
"""
import logging
import threading

import engine
from engine import STATE_ERROR, STATE_STOPPED, STATE_WAITING


class Controller:
    def __init__(self, source_factory, adb_path, on_change, retry_seconds=5.0,
                 initial_device_serial=None, on_device_change=None,
                 devices_provider=None, device_poll_seconds=3.0):
        self._source_factory = source_factory
        self._adb_path = adb_path
        self._on_change = on_change          # (state:int, message:str)
        self._retry_seconds = retry_seconds
        self._on_device_change = on_device_change  # (devices, selected_serial) ou None
        self._devices_provider = devices_provider  # callable -> [AdbDevice] (testes)
        self._device_poll_seconds = device_poll_seconds
        self._engine = None
        self._lock = threading.RLock()
        self._closing = False
        self._close_evt = threading.Event()
        self._want_connected = False
        self._watcher_started = False
        self.state = STATE_STOPPED
        self.message = "Desconectado"
        self.sent = 0
        self.kbps = 0.0
        # Aparelhos USB e o escolhido para receber o áudio
        self.devices = []
        self._selected_serial = initial_device_serial

    # -- aparelhos ------------------------------------------------------------
    @property
    def selected_serial(self):
        return self._selected_serial

    @property
    def selected_device(self):
        for d in self.devices:
            if d.serial == self._selected_serial:
                return d
        return None

    def device_label(self, serial=None):
        """Nome legível do aparelho (ex.: "Samsung SM-G991B"), ou o próprio serial."""
        target = serial or self._selected_serial
        for d in self.devices:
            if d.serial == target:
                return d.label
        return target

    def _device_signature(self, devices, selected):
        return (tuple((d.serial, d.state, d.label) for d in devices), selected)

    def refresh_devices(self):
        """Atualiza a lista de aparelhos; escolhe sozinho se o escolhido sumiu.

        Retorna a lista atual. Se nenhum aparelho estiver pronto, a escolha
        anterior é MANTIDA (não apaga a preferência salva): ela só é trocada
        quando outro aparelho pronto aparece.
        """
        old_signature = self._device_signature(self.devices, self._selected_serial)
        try:
            if self._devices_provider is not None:
                devices = list(self._devices_provider() or [])
            elif self._adb_path:
                devices = engine.list_devices(self._adb_path)
            else:
                devices = []
        except Exception:
            logging.exception("Erro ao listar os aparelhos USB")
            return list(self.devices)

        with self._lock:
            self.devices = devices
            ready = [d for d in devices if d.ready]
            selection_changed = False
            if ready and self._selected_serial not in {d.serial for d in ready}:
                self._selected_serial = ready[0].serial
                selection_changed = True
            selected = self._selected_serial

        if selection_changed or self._device_signature(devices, selected) != old_signature:
            logging.info("Aparelhos USB: %s | selecionado: %s",
                         [(d.label, d.state, d.serial) for d in devices], selected)
            self._notify_devices_changed(devices, selected)
        return list(devices)

    def _notify_devices_changed(self, devices, selected):
        if self._on_device_change is None:
            return
        try:
            self._on_device_change(list(devices), selected)
        except Exception:
            pass  # a interface nunca deve derrubar a transmissão

    def select_device(self, serial):
        """Escolhe qual celular recebe o áudio; troca na hora se estiver transmitindo."""
        if not serial:
            return
        with self._lock:
            if serial == self._selected_serial:
                return
            self._selected_serial = serial
            devices = list(self.devices)
            want = self._want_connected
            eng = self._engine
        self._notify_devices_changed(devices, serial)
        label = self.device_label(serial)
        if want and eng is not None and eng.is_alive():
            # Reinicia o envio já apontando para o novo aparelho. Espera o
            # motor antigo terminar: senão o connect() o veria "vivo" (ainda
            # encerrando) e desistiria de abrir a nova conexão.
            logging.info("Trocando o áudio para %s (%s)", label, serial)
            self._stop_engine()
            eng.join(timeout=5)
            self.connect()
        elif not want:
            self._emit(self.state, f"Selecionado: {label}")
        # Se quer conectado mas o engine morreu (ex.: em nova tentativa), a
        # próxima conexão já usa o novo aparelho via device_serial.

    def _ensure_watcher(self):
        if self._watcher_started or self._closing:
            return
        if self._adb_path is None and self._devices_provider is None:
            return  # modo sem adb (testes): nada para varrer
        self.refresh_devices()   # synchro: a lista já existe quando o menu abre
        self._watcher_started = True
        t = threading.Thread(target=self._watch_loop, name="AudioBridge-Devices", daemon=True)
        t.start()

    def _watch_loop(self):
        while not self._close_evt.is_set():
            self._close_evt.wait(self._device_poll_seconds)
            if self._close_evt.is_set() or self._closing:
                break
            self.refresh_devices()

    # -- conexão ---------------------------------------------------------------
    def is_connected(self):
        eng = self._engine
        return eng is not None and eng.is_alive()

    def connect(self):
        with self._lock:
            if self._closing or self.is_connected():
                return
            self._want_connected = True
        self._ensure_watcher()
        with self._lock:
            if self._closing or self.is_connected():
                return
            self._engine = engine.Engine(
                self._source_factory, self._adb_path,
                self._on_engine_state, self._on_engine_stats,
                device_serial=self._selected_serial_now,
                device_label=self.device_label,
                devices_provider=self._devices_snapshot,
            )
            self._engine.start()
        self._emit(STATE_WAITING, "Iniciando...")

    def _selected_serial_now(self):
        return self._selected_serial

    def _devices_snapshot(self):
        return list(self.devices)

    def _stop_engine(self):
        with self._lock:
            eng = self._engine
        if eng is not None:
            eng.stop()

    def disconnect(self):
        with self._lock:
            self._want_connected = False
            eng = self._engine
        if eng is not None:
            eng.stop()

    def shutdown(self):
        self._closing = True
        self._close_evt.set()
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
