"""Pop-up indicador do topo da tela.

Uma janela pequena, sempre visível (topmost), fixa no topo da tela, que
mostra o estado do Jarvis em tempo real:

    ●  Ouvindo...          (azul, pulsando)
    ●  Processando...      (âmbar)
    ●  Executando...       (verde)
    ●  Falando...          (ciano)
    ●  Erro                (vermelho)
    ●  Pronto              (cinza)

O desenho do Jarvis (círculo azul que acende) fica no centro, com o texto de
status à direita — é a referência visual clássica do JARVIS.
"""
import threading
import tkinter as tk

# Paleta (estilo "interface do Jarvis")
FUNDO = "#06121C"
BORDA = "#00E5FF"
TEXTO = "#E6F7FF"
TEXTO_SUAVE = "#7FA8BD"

COR_ESTADOS = {
    "idle": "#546E7A",
    "ouvindo": "#2196F3",
    "processando": "#FFA000",
    "executando": "#4CAF50",
    "falando": "#00E5FF",
    "erro": "#F44336",
    "conectado": "#4CAF50",
}

TEXTOS = {
    "idle": "Jarvis pronto",
    "ouvindo": "Ouvindo...",
    "processando": "Processando...",
    "executando": "Executando...",
    "falando": "Falando...",
    "erro": "Erro",
    "conectado": "Conectado",
}


class StatusOverlay:
    """Indicador flutuante no topo da tela."""

    LARGURA = 360
    ALTURA = 64

    def __init__(self, master: tk.Misc, posicao: str = "topo-centro"):
        self.master = master
        self.posicao = posicao
        self._lock = threading.RLock()
        self._estado = "idle"
        self._mensagem = TEXTOS["idle"]
        self._comando = ""
        self._visivel = True
        self._pulsando = False

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-alpha", 0.97)
        except Exception:
            pass
        if self.posicao == "topo-direita":
            self.win.title("Jarvis")

        self.win.configure(bg=BORDA)
        self.fundo = tk.Frame(self.win, bg=FUNDO)
        self.fundo.pack(fill="both", expand=True, padx=2, pady=2)

        # --- círculo do Jarvis -------------------------------------------
        self.canvas = tk.Canvas(self.fundo, width=40, height=40, bg=FUNDO,
                                highlightthickness=0)
        self.canvas.pack(side="left", padx=(14, 6), pady=10)
        self._anel = self.canvas.create_oval(8, 8, 32, 32, outline=BORDA, width=2)
        self._nucleo = self.canvas.create_oval(13, 13, 27, 27, fill=COR_ESTADOS["idle"],
                                               outline="")

        # --- textos ------------------------------------------------------
        self.texto = tk.Label(self.fundo, text=TEXTOS["idle"], bg=FUNDO, fg=TEXTO,
                              font=("Segoe UI", 11, "bold"), anchor="w")
        self.texto.pack(side="left", fill="both", expand=True)

        self.detalhe = tk.Label(self.fundo, text="", bg=FUNDO, fg=TEXTO_SUAVE,
                                font=("Segoe UI", 9), anchor="w")
        self.detalhe.pack(side="left", fill="both", expand=True, padx=(0, 14))

        self.posicionar()
        self.win.deiconify()

    # ------------------------------------------------------------ público
    def set_state(self, estado: str, mensagem: str = "", comando: str = "") -> None:
        """Atualiza o estado (seguro chamar de outra thread)."""
        with self._lock:
            self._estado = estado if estado in COR_ESTADOS else "idle"
            self._mensagem = mensagem or TEXTOS.get(self._estado, "")
            if comando:
                self._comando = comando

    def show(self) -> None:
        with self._lock:
            self._visivel = True

    def hide(self) -> None:
        with self._lock:
            self._visivel = False

    def toggle(self) -> bool:
        with self._lock:
            self._visivel = not self._visivel
            return self._visivel

    def set_visible(self, visivel: bool) -> None:
        """Mostra ou esconde o pop-up (chamado pela thread da UI)."""
        with self._lock:
            self._visivel = bool(visivel)

    @property
    def visivel(self) -> bool:
        with self._lock:
            return self._visivel

    # ------------------------------------------------------------ interno
    def refresh(self) -> None:
        """Aplica o estado pendente nos widgets (chamar da thread da UI)."""
        with self._lock:
            estado, mensagem, comando, visivel = (self._estado, self._mensagem,
                                                  self._comando, self._visivel)
        cor = COR_ESTADOS.get(estado, COR_ESTADOS["idle"])
        self.canvas.itemconfig(self._nucleo, fill=cor)
        self.texto.config(text=mensagem or TEXTOS.get(estado, ""))
        self.detalhe.config(text=comando[:46])
        if visivel and not self.win.winfo_ismapped():
            self.posicionar()
            self.win.deiconify()
        elif not visivel and self.win.winfo_ismapped():
            self.win.withdraw()
        if visivel:
            # Garante que o pop-up continue acima das outras janelas.
            try:
                self.win.attributes("-topmost", True)
                self.win.lift()
            except tk.TclError:
                pass

    def posicionar(self) -> None:
        """Fixa a janela no topo da tela (centro ou direita)."""
        try:
            tela = self.win.winfo_screenheight()
            largura = self.win.winfo_screenwidth()
        except Exception:
            return
        x = (largura - self.LARGURA) // 2
        if self.posicao == "topo-direita":
            x = largura - self.LARGURA - 24
        y = 6
        try:
            self.win.geometry(f"{self.LARGURA}x{self.ALTURA}+{x}+{y}")
        except Exception:
            pass

    def destruir(self) -> None:
        try:
            self.win.destroy()
        except Exception:
            pass
