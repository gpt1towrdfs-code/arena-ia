"""AudioBridge para Windows — lado do PC.

Replica a tela do AudioBridge 1.0 (APK): indicador colorido, status,
contador de dados/taxa e botões Conectar / Desconectar.
"""
import os
import sys
import tkinter as tk
from tkinter import messagebox

import engine
from engine import STATE_ERROR, STATE_PLAYING, STATE_STOPPED, STATE_WAITING

# Cores do APK original (ARGB convertido para RGB)
COLOR_GRAY = "#9E9E9E"    # desconectado
COLOR_AMBER = "#FFA000"   # aguardando
COLOR_GREEN = "#4CAF50"   # enviando áudio
COLOR_RED = "#F44336"     # erro

APP_TITLE = "AudioBridge"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("360x300")
        self.resizable(False, False)
        self.configure(bg="#FAFAFA")

        self.engine = None
        self.shown_state = STATE_STOPPED
        self._stats = (0, 0.0)

        self.canvas = tk.Canvas(self, width=40, height=40, bg="#FAFAFA", highlightthickness=0)
        self.canvas.pack(pady=(28, 6))
        self.indicator = self.canvas.create_oval(4, 4, 36, 36, fill=COLOR_GRAY, outline="")

        self.status = tk.Label(self, text="Desconectado", font=("Segoe UI", 14, "bold"),
                               bg="#FAFAFA", fg="#212121")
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
        self._tick()

    # ---- callbacks vindos da thread do motor (repassados à thread da UI) ----
    def _on_state(self, state, message):
        self.after(0, self._apply_state, state, message)

    def _on_stats(self, sent, kbps):
        self._stats = (sent, kbps)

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
            self._set_buttons(connected=True)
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
        if self.engine is not None and self.engine.is_alive():
            sent, kbps = self._stats
            self.info.config(text=f"Enviado: {sent // 1024} KB  |  {kbps:.0f} kbps")
        self.after(2000, self._tick)

    # ---- ações ----
    def connect(self):
        if self.engine is not None and self.engine.is_alive():
            return
        try:
            from audio_sources import LoopbackSource
            source = LoopbackSource()
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"Não foi possível acessar o áudio do Windows:\n{e}")
            return
        self._stats = (0, 0.0)
        self._apply_state(STATE_WAITING, "Iniciando...")
        self.engine = engine.Engine(source, engine.find_adb(app_dir()),
                                    self._on_state, self._on_stats)
        self.engine.start()

    def disconnect(self):
        if self.engine is not None:
            self.engine.stop()

    def on_close(self):
        self.disconnect()
        self.after(300, self.destroy)


if __name__ == "__main__":
    App().mainloop()
