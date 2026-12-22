"""Hotkey global (funciona mesmo com o jogo em foco).

Usa o `pynput` para registrar, por exemplo, `Ctrl+Alt+J` globalmente no
Windows. Ao pressionar, o assistente começa a gravar o comando na hora.
"""
import threading
from typing import Callable, Optional

MODIFICADORES = {"ctrl", "control", "alt", "shift", "cmd", "win", "super"}


def para_formato_pynput(combo: str) -> str:
    """'ctrl+alt+j' -> '<ctrl>+<alt>+j'."""
    partes = [p.strip().lower() for p in (combo or "").split("+") if p.strip()]
    if not partes:
        return ""
    saida = []
    for parte in partes:
        if parte in MODIFICADORES:
            saida.append(f"<{parte}>")
        else:
            saida.append(f"<{parte}>")
    return "+".join(saida)


class HotkeyGlobal:
    """Registra uma combinação global de teclado."""

    def __init__(self, combo: str, callback: Callable[[], None]):
        self.combo = combo
        self.callback = callback
        self._listener = None
        self._erro = ""

    @property
    def erro(self) -> str:
        return self._erro

    def start(self) -> bool:
        if self._listener is not None:
            return True
        try:
            from pynput import keyboard
        except Exception as exc:
            self._erro = f"pynput indisponível: {exc}"
            return False
        combo = para_formato_pynput(self.combo)
        if not combo:
            self._erro = "Hotkey inválida"
            return False
        try:
            def _pressionado():
                try:
                    self.callback()
                except Exception:
                    pass

            self._listener = keyboard.GlobalHotKeys({combo: _pressionado})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception as exc:
            self._erro = f"Não consegui registrar {self.combo}: {exc}"
            self._listener = None
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
