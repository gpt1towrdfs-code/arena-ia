"""AudioBridge para Windows — lado do PC.

Replica a tela do AudioBridge 1.0 (APK): indicador colorido, status,
contador de dados/taxa e botões Conectar / Desconectar.
"""
import os
import queue
import sys
import tkinter as tk

import engine
from engine import STATE_ERROR, STATE_PLAYING, STATE_STOPPED, STATE_WAITING

# Cores do APK original
COLOR_GRAY = "#9E9E9E"    # desconectado
COLOR_AMBER = "#FFA000"   # aguardando
COLOR_GREEN = "#4CAF50"   # enviando áudio
COLOR_RED = "#F44336"     # erro

APP_TITLE = "AudioBridge"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def make_loopback_source():
    from audio_sources import LoopbackSource  # import dentro da thread: erros viram status
    return LoopbackSource()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("380x310")
        self.resizable(False, False)
        self.configure(bg="#FAFAFA")

        self.engine = None
        self._closing = False
        self.shown_state = STATE_STOPPED
        self._stats = (0, 0.0)
        self._events = queue.Queue()   # mensagens da thread do motor para a UI

        self.canvas = tk.Canvas(self, width=40, height=40, bg="#FAFAFA", highlightthickness=0)
        self.canvas.pack(pady=(28, 6))
        self.indicator = self.canvas.create_oval(4, 4, 36, 36, fill=COLOR_GRAY, outline="")

        self.status = tk.Label(self, text="Desconectado", font=("Segoe UI", 13, "bold"),
                               bg="#FAFAFA", fg="#212121", wraplength=350)
        self.status.pack()
        self.info = tk.Label(self, text="", font=("Segoe UI", 10), bg="#FAFAFA", fg="#616161")
        self.info.pack(pady=(6, 18))

        row = tk.Frame(self, bg="#FAFAFA")
        row.pack()
        self.btn_connect = tk.Button(row, text="Conectar", width=12, command=self.connect)
        self.btn_connect.pack(side="left", padx=8)
        self.btn_disconnect = tk.Button(row, text="Desconectar", width=12,
                                        command=self.disconnect, state="disabled")
        self.btn_disconnect.pack(side="left", padx=8)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self._poll)
        self.after(2000, self._tick)

    # ---- thread do motor -> fila (nunca mexe no Tk direto) ----
    def _on_state(self, state, message):
        self._events.put(("state", state, message))

    def _on_stats(self, sent, kbps):
        self._events.put(("stats", sent, kbps))

    # ---- thread da UI ----
    def _poll(self):
        if self._closing:
            return
        try:
            while True:
                ev = self._events.get_nowait()
                if ev[0] == "state":
                    self._apply_state(ev[1], ev[2])
                else:
                    self._stats = (ev[1], ev[2])
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _apply_state(self, state, message):
        self.shown_state = state
        self.status.config(text=message)
        if state == STATE_WAITING:
            self._set_color(COLOR_AMBER)
            self._set_buttons(connected=True)
        elif state == STATE_PLAYING:
            self._set_color(COLOR_GREEN)
            self._set_buttons(connected=True)
        elif state == STATE_ERROR:
            self._set_color(COLOR_RED)
            self._set_buttons(connected=False)  # permite tentar de novo
        else:
            self._set_color(COLOR_GRAY)
            self.info.config(text="")
            self._set_buttons(connected=False)

    def _set_color(self, color):
        self.canvas.itemconfig(self.indicator, fill=color)

    def _set_buttons(self, connected):
        self.btn_connect.config(state="disabled" if connected else "normal")
        self.btn_disconnect.config(state="normal" if connected else "disabled")

    def _tick(self):
        """A cada 2 s atualiza o contador, como o ticker do APK."""
        if self._closing:
            return
        if self.engine is not None and self.engine.is_alive():
            sent, kbps = self._stats
            self.info.config(text=f"Enviado: {sent // 1024} KB  |  {kbps:.0f} kbps")
        self.after(2000, self._tick)

    # ---- ações ----
    def connect(self):
        if self.engine is not None and self.engine.is_alive():
            return
        self._stats = (0, 0.0)
        self._apply_state(STATE_WAITING, "Iniciando...")   # resposta imediata ao clique
        self.engine = engine.Engine(make_loopback_source, engine.find_adb(app_dir()),
                                    self._on_state, self._on_stats)
        self.engine.start()

    def disconnect(self):
        if self.engine is not None:
            self.engine.stop()
            self._apply_state(STATE_STOPPED, "Desconectando...")

    def on_close(self):
        self._closing = True
        self.disconnect()
        self.after(300, self.destroy)


if __name__ == "__main__":
    App().mainloop()
