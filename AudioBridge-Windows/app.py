"""AudioBridge para Windows — lado do PC.

Roda em segundo plano, somente na bandeja do Windows (ao lado do relógio).
Não tem janela nem botão de fechar: o menu da bandeja controla tudo, e
"Sair" é a única forma de fechar. Liga sozinho com o Windows e fica
esperando o celular conectar.

Com mais de um celular conectado por USB, o menu da bandeja ganha o
submenu "Celular (USB)" com um item por aparelho (ex.: Samsung, Motorola),
marcado o que está recebendo o áudio — é só clicar para trocar o destino.
A escolha é lembrada entre reinícios do programa.
"""
import ctypes
import json
import logging
import os
import sys

import pystray
from PIL import Image, ImageDraw

import autostart
import engine
from controller import Controller
from engine import STATE_ERROR, STATE_PLAYING, STATE_STOPPED, STATE_WAITING

# Cores do APK original (ícone da bandeja)
COLORS = {
    STATE_STOPPED: (158, 158, 158, 255),   # cinza: desconectado
    STATE_WAITING: (255, 160, 0, 255),     # âmbar: aguardando
    STATE_PLAYING: (76, 175, 80, 255),     # verde: enviando áudio
    STATE_ERROR: (244, 67, 54, 255),       # vermelho: erro
}

APP_TITLE = "AudioBridge"
_mutex_handle = None  # mantém o mutex vivo enquanto o programa roda


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or app_dir()
    folder = os.path.join(base, "AudioBridge")
    os.makedirs(folder, exist_ok=True)
    return folder


def log_path() -> str:
    return os.path.join(data_dir(), "log.txt")


def config_path() -> str:
    return os.path.join(data_dir(), "config.json")


def load_selected_serial():
    """Celular escolhido na última vez (para lembrar entre reinícios), ou None."""
    try:
        with open(config_path(), encoding="utf-8") as f:
            return json.load(f).get("device_serial") or None
    except Exception:
        return None


def save_selected_serial(serial):
    try:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump({"device_serial": serial}, f)
    except Exception:
        logging.exception("Não foi possível salvar o celular escolhido")


def make_icon(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=color, outline=(255, 255, 255, 255), width=3)
    return img


def make_loopback_source():
    from audio_sources import LoopbackSource  # import aqui: erro vira status, não crash
    return LoopbackSource()


def single_instance() -> bool:
    """Retorna False se o AudioBridge já estiver rodando."""
    global _mutex_handle
    if os.name != "nt":
        return True
    kernel32 = ctypes.windll.kernel32
    _mutex_handle = kernel32.CreateMutexW(None, False, "Local\\AudioBridgeSingleInstance")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


class TrayApp:
    def __init__(self):
        self.ctrl = Controller(
            make_loopback_source, engine.find_adb(app_dir()), self._on_change,
            initial_device_serial=load_selected_serial(),
            on_device_change=self._on_devices_change,
        )
        self.icon = pystray.Icon(
            APP_TITLE,
            make_icon(COLORS[STATE_STOPPED]),
            f"{APP_TITLE}: Desconectado",
            menu=self._build_menu(),
        )

    # -- menu da bandeja ---------------------------------------------------------
    def _device_items(self):
        """Um item por celular conectado, marcado o que recebe o áudio."""
        devices = list(self.ctrl.devices)
        if not devices:
            return [pystray.MenuItem("Nenhum celular detectado", None, enabled=False)]

        # Dois aparelhos iguais (ex.: dois Samsung) ganham o final do serial
        labels = {}
        for d in devices:
            labels.setdefault(d.label, []).append(d)

        items = []
        for d in devices:
            label = d.label
            if len(labels.get(label, [])) > 1:
                label = f"{label} ({d.short_serial})"
            if not d.ready:
                hint = {"unauthorized": "não autorizado — autorize a Depuração USB",
                        "offline": "offline"}.get(d.state, d.state)
                items.append(pystray.MenuItem(f"{label} ({hint})", None, enabled=False))
            else:
                items.append(pystray.MenuItem(
                    label,
                    self._device_action(d.serial),
                    checked=self._device_checked(d.serial),
                    radio=True,
                ))
        ready = sum(1 for d in devices if d.ready)
        if ready > 1:
            items.append(pystray.Menu.SEPARATOR)
            items.append(pystray.MenuItem(
                f"{ready} celulares — o áudio vai para o marcado", None, enabled=False))
        return items

    # O serial vai pela closure, não por argumento padrão: o pystray só
    # aceita ação de menu com 0, 1 ou 2 parâmetros e um
    # `lambda icon, item, serial=...` (3, mesmo com default) levanta
    # ValueError — era isso que derrubava a montagem do menu.
    def _device_action(self, serial):
        def action(icon, item):
            self._select_device(serial)
        return action

    def _device_checked(self, serial):
        def checked(item):
            return self.ctrl.selected_serial == serial
        return checked

    def _build_menu(self):
        return pystray.Menu(
            pystray.MenuItem(lambda item: self.ctrl.message, None, enabled=False),
            pystray.Menu.SEPARATOR,
            # Submenu DINÂMICO: Menu(callable) é reavaliado a cada
            # update_menu(), então a lista mostra os aparelhos atuais mesmo
            # que o segundo celular tenha sido plugado depois que o ícone
            # subiu (com Menu(*items) a lista ficava congelada na abertura).
            pystray.MenuItem("Celular (USB)", pystray.Menu(self._device_items)),
            pystray.MenuItem("Conectar", lambda icon, item: self.ctrl.connect(),
                             enabled=lambda item: not self.ctrl.is_connected()),
            pystray.MenuItem("Desconectar", lambda icon, item: self.ctrl.disconnect(),
                             enabled=lambda item: self.ctrl.is_connected()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Iniciar com o Windows", self._toggle_autostart,
                             checked=lambda item: autostart.is_enabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", self._quit),
        )

    def _select_device(self, serial):
        self.ctrl.select_device(serial)
        self.icon.update_menu()

    def _on_devices_change(self, devices, selected_serial):
        # Aparelho plugado/desplugado ou troca de seleção: lembra a escolha e
        # atualiza o menu (o submenu é dinâmico e relê a lista atual).
        save_selected_serial(selected_serial)
        icon = getattr(self, "icon", None)
        if icon is not None:
            try:
                icon.update_menu()
            except Exception:
                logging.exception("Erro ao atualizar o menu de dispositivos")

    def _on_change(self, state, message):
        self.icon.icon = make_icon(COLORS.get(state, COLORS[STATE_STOPPED]))
        self.icon.title = f"{APP_TITLE}: {message}"
        self.icon.update_menu()

    def _toggle_autostart(self, icon, item):
        autostart.set_enabled(not autostart.is_enabled())
        icon.update_menu()

    def _quit(self, icon, item):
        self.ctrl.shutdown()
        icon.stop()

    def _setup(self, icon):
        icon.visible = True
        self.ctrl.connect()   # liga sozinho e espera o celular

    def run(self):
        if autostart.is_enabled():
            autostart.set_enabled(True)   # atualiza o caminho do .exe se ele mudou
        self.icon.run(self._setup)


def main():
    logging.basicConfig(filename=log_path(), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if not single_instance():
        logging.info("Já está em execução; saindo.")
        return
    try:
        TrayApp().run()
    except Exception:
        logging.exception("Erro fatal")
        raise


if __name__ == "__main__":
    main()
