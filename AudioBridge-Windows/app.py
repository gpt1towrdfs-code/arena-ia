"""AudioBridge para Windows — lado do PC.

Roda em segundo plano, somente na bandeja do Windows (ao lado do relógio).
Não tem janela nem botão de fechar: o menu da bandeja controla tudo, e
"Sair" é a única forma de fechar. Liga sozinho com o Windows e fica
esperando o celular conectar.
"""
import ctypes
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


def log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or app_dir()
    folder = os.path.join(base, "AudioBridge")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "log.txt")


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
        self.ctrl = Controller(make_loopback_source, engine.find_adb(app_dir()), self._on_change)
        self.icon = pystray.Icon(
            APP_TITLE,
            make_icon(COLORS[STATE_STOPPED]),
            f"{APP_TITLE}: Desconectado",
            menu=self._build_menu(),
        )

    def _build_menu(self):
        return pystray.Menu(
            pystray.MenuItem(lambda item: self.ctrl.message, None, enabled=False),
            pystray.Menu.SEPARATOR,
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
