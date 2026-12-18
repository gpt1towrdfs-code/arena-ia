"""Assistente de Voz (Janvis) — aplicativo para Windows.

Telas:
  Painel       — ligar/desligar a escuta, indicador do topo da tela, atalhos
  Inteligência — chave de API da IA (para o assistente ficar preciso), voz
  Ferramentas  — o que o Jarvis sabe fazer
  Atalhos      — aplicativos e sites que ele abre pelo nome
  Programas    — índice de programas e arquivos do computador
  Contas       — contas do Gmail, WhatsApp, Instagram, TikTok, YouTube...
  Notificações — recados recebidos e lembretes de resposta
  Registros    — histórico de tudo que foi falado e executado

Executável: python app.py
"""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from assistant import __version__  # noqa: E402
from assistant.accounts import info_servico, servicos_disponiveis  # noqa: E402
from assistant.config import EDGE_VOICES, PROVIDERS, Config, detectar_provedor  # noqa: E402
from assistant.core import Assistente  # noqa: E402
from assistant.hotkey import HotkeyGlobal  # noqa: E402
from assistant.overlay import StatusOverlay  # noqa: E402
from assistant.utils import truncate  # noqa: E402

CORES = {
    "idle": "#546E7A",
    "ouvindo": "#2196F3",
    "processando": "#FFA000",
    "executando": "#4CAF50",
    "falando": "#00E5FF",
    "erro": "#F44336",
}

TITULO = "Assistente de Voz — Jarvis"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITULO)
        self.geometry("940x660")
        self.minsize(860, 600)
        self.configure(bg="#0E1A24")

        self.config = Config()
        self._logs: list = []
        self._closing = False
        # Fila para ações que precisam rodar na thread principal do Tk
        # (o Tk não aceita ser chamado de outras threads).
        self._fila_ui: "queue.Queue[str]" = queue.Queue()

        self.assistente = Assistente(self.config, logger=self._log)
        self.overlay = StatusOverlay(self, posicao="topo-centro")
        self.hotkey = HotkeyGlobal(self.config.hotkey, self._hotkey_pressionada)

        self._montar_estilo()
        self._montar_widgets()
        self._carregar_config_ui()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self._poll)
        self.after(500, self._iniciar)

    # ------------------------------------------------------------- acessos
    @property
    def contas(self):
        return self.assistente.contas

    @property
    def lembretes(self):
        return self.assistente.lembretes
    # ------------------------------------------------------------ estilo
    def _montar_estilo(self) -> None:
        estilo = ttk.Style(self)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass
        estilo.configure("TFrame", background="#0E1A24")
        estilo.configure("TLabel", background="#0E1A24", foreground="#E6F7FF")
        estilo.configure("TLabelframe", background="#0E1A24", foreground="#00E5FF")
        estilo.configure("TLabelframe.Label", background="#0E1A24", foreground="#00E5FF")
        estilo.configure("TButton", background="#12303F", foreground="#E6F7FF", padding=6)
        estilo.map("TButton", background=[("active", "#1B4A61")])
        estilo.configure("TCheckbutton", background="#0E1A24", foreground="#E6F7FF")
        estilo.configure("TEntry", fieldbackground="#0A1B26", foreground="#E6F7FF")
        estilo.configure("TCombobox", fieldbackground="#0A1B26", foreground="#E6F7FF")
        estilo.configure("Treeview", background="#0A1B26", fieldbackground="#0A1B26",
                         foreground="#E6F7FF")
        estilo.configure("Treeview.Heading", background="#12303F", foreground="#00E5FF")
        estilo.configure("TNotebook", background="#0E1A24", borderwidth=0)
        estilo.configure("TNotebook.Tab", background="#12303F", foreground="#E6F7FF", padding=8)
        estilo.map("TNotebook.Tab", background=[("selected", "#0E1A24")])

    # ----------------------------------------------------------- widgets
    def _montar_widgets(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self._tab_painel()
        self._tab_inteligencia()
        self._tab_ferramentas()
        self._tab_atalhos()
        self._tab_programas()
        self._tab_contas()
        self._tab_notificacoes()
        self._tab_registros()

    # -- Painel ---------------------------------------------------------
    def _tab_painel(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Painel")

        topo = ttk.Frame(aba)
        topo.pack(fill="x", padx=18, pady=(18, 6))

        self.canvas = tk.Canvas(topo, width=56, height=56, bg="#0E1A24", highlightthickness=0)
        self.canvas.pack(side="left")
        self._anel = self.canvas.create_oval(6, 6, 50, 50, outline="#00E5FF", width=2)
        self._nucleo = self.canvas.create_oval(14, 14, 42, 42, fill=CORES["idle"], outline="")

        textos = ttk.Frame(topo)
        textos.pack(side="left", fill="x", expand=True, padx=14)
        self.lbl_estado = tk.Label(textos, text="Parado", bg="#0E1A24", fg="#E6F7FF",
                                   font=("Segoe UI", 16, "bold"), anchor="w")
        self.lbl_estado.pack(fill="x")
        self.lbl_detalhe = tk.Label(textos, text="", bg="#0E1A24", fg="#7FA8BD",
                                    font=("Segoe UI", 10), anchor="w")
        self.lbl_detalhe.pack(fill="x")

        botoes = ttk.Frame(aba)
        botoes.pack(fill="x", padx=18, pady=10)
        self.btn_iniciar = ttk.Button(botoes, text="▶  Iniciar escuta", width=18,
                                      command=self._alternar_escuta)
        self.btn_iniciar.pack(side="left", padx=(0, 8))
        self.btn_ouvir = ttk.Button(botoes, text="🎤  Ouvir agora", width=16,
                                     command=self._ouvir_agora)
        self.btn_ouvir.pack(side="left", padx=(0, 8))
        self.btn_testar_voz = ttk.Button(botoes, text="🔊  Testar voz", width=16,
                                         command=self._testar_voz)
        self.btn_testar_voz.pack(side="left", padx=(0, 8))
        self.btn_arena = ttk.Button(botoes, text="Abrir Arena", width=14,
                                    command=lambda: self._comando_direto("abrir_app", {"alvo": "arena"}))
        self.btn_arena.pack(side="left")

        # indicadores
        info = ttk.LabelFrame(aba, text="Status")
        info.pack(fill="x", padx=18, pady=6)
        self.lbl_stt = ttk.Label(info, text="", anchor="w")
        self.lbl_stt.grid(row=0, column=0, sticky="w", padx=10, pady=4)
        self.lbl_tts = ttk.Label(info, text="", anchor="w")
        self.lbl_tts.grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.lbl_hotkey = ttk.Label(info, text="", anchor="w")
        self.lbl_hotkey.grid(row=2, column=0, sticky="w", padx=10, pady=4)
        self.lbl_ia = ttk.Label(info, text="", anchor="w")
        self.lbl_ia.grid(row=3, column=0, sticky="w", padx=10, pady=4)

        opcoes = ttk.LabelFrame(aba, text="Opções")
        opcoes.pack(fill="x", padx=18, pady=6)
        self.var_overlay = tk.BooleanVar(value=True)
        self.chk_overlay = ttk.Checkbutton(opcoes, text="Mostrar o indicador no topo da tela",
                                            variable=self.var_overlay,
                                            command=self._alternar_overlay)
        self.chk_overlay.grid(row=0, column=0, sticky="w", padx=10, pady=4)
        ttk.Label(opcoes, text="Pop-up:").grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.cmb_overlay = ttk.Combobox(opcoes, state="readonly", width=22,
                                        values=["ao_ativar", "sempre"])
        self.cmb_overlay.current(0)
        self.cmb_overlay.grid(row=1, column=1, sticky="w", padx=6)
        self.lbl_overlay_dica = ttk.Label(
            opcoes, text="Só aparece quando você chama o Jarvis (ou chega recado).",
            anchor="w")
        self.lbl_overlay_dica.grid(row=1, column=2, sticky="w", padx=6)
        self.var_audiobridge = tk.BooleanVar(value=False)
        self.chk_audiobridge = ttk.Checkbutton(
            opcoes, text="Mandar a voz para o celular (AudioBridge)",
            variable=self.var_audiobridge, command=self._salvar_config)
        self.chk_audiobridge.grid(row=2, column=0, sticky="w", padx=10, pady=4)
        self.lbl_dica = ttk.Label(
            opcoes,
            text='Diga "Jarvis, abrir arena" — o Jarvis responde "Sim senhor, '
                 'estou abrindo o aplicativo Arena."',
            anchor="w")
        self.lbl_dica.grid(row=3, column=0, sticky="w", padx=10, pady=(6, 8))

    # -- Inteligência ---------------------------------------------------
    def _tab_inteligencia(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Inteligência")

        quadro = ttk.LabelFrame(aba, text="Chave de API da IA (deixa o assistente preciso)")
        quadro.pack(fill="x", padx=18, pady=(18, 8))

        ttk.Label(quadro, text="Provedor:").grid(row=0, column=0, sticky="w", padx=10, pady=6)
        self.cmb_provedor = ttk.Combobox(quadro, state="readonly", width=34,
                                         values=[PROVIDERS[k]["label"] for k in PROVIDERS])
        self.cmb_provedor.bind("<<ComboboxSelected>>", lambda _e: self._provedor_mudou())
        self.cmb_provedor.grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(quadro, text="Chave da API:").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        self.ent_chave = ttk.Entry(quadro, width=42, show="•")
        self.ent_chave.grid(row=1, column=1, sticky="w", padx=6)
        self.ent_chave.bind("<KeyRelease>", self._chave_digitada)
        self.btn_ver_chave = ttk.Button(quadro, text="Mostrar", width=9,
                                        command=self._alternar_visibilidade_chave)
        self.btn_ver_chave.grid(row=1, column=2, padx=6)
        self.lbl_dica_chave = ttk.Label(quadro, text="", anchor="w")
        self.lbl_dica_chave.grid(row=2, column=1, sticky="w", padx=6, pady=(0, 6))

        ttk.Label(quadro, text="URL base:").grid(row=3, column=0, sticky="w", padx=10, pady=6)
        self.ent_base = ttk.Entry(quadro, width=42)
        self.ent_base.grid(row=3, column=1, sticky="w", padx=6)
        ttk.Label(quadro, text="Modelo:").grid(row=4, column=0, sticky="w", padx=10, pady=6)
        self.ent_modelo = ttk.Entry(quadro, width=42)
        self.ent_modelo.grid(row=4, column=1, sticky="w", padx=6)
        ttk.Label(quadro, text="Modelo de transcrição:").grid(row=5, column=0, sticky="w",
                                                              padx=10, pady=6)
        self.ent_whisper = ttk.Entry(quadro, width=42)
        self.ent_whisper.grid(row=5, column=1, sticky="w", padx=6)

        acoes = ttk.Frame(quadro)
        acoes.grid(row=6, column=0, columnspan=3, sticky="w", padx=10, pady=(4, 10))
        ttk.Button(acoes, text="💾  Salvar", command=self._salvar_config).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="🔌  Testar conexão", command=self._testar_ia).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="📋  Listar modelos", command=self._listar_modelos).pack(side="left",
                                                                                      padx=(0, 8))
        ttk.Button(acoes, text="🗑  Apagar chave", command=self._apagar_chave).pack(side="left")

        voz = ttk.LabelFrame(aba, text="Voz e reconhecimento")
        voz.pack(fill="x", padx=18, pady=8)
        ttk.Label(voz, text="Voz:").grid(row=0, column=0, sticky="w", padx=10, pady=6)
        self.cmb_voz = ttk.Combobox(voz, state="readonly", width=34,
                                    values=[rotulo for _id, rotulo in EDGE_VOICES])
        self.cmb_voz.grid(row=0, column=1, sticky="w", padx=6)
        self.btn_ouvir_voz = ttk.Button(voz, text="🔊 Ouvir", width=10,
                                        command=self._testar_voz)
        self.btn_ouvir_voz.grid(row=0, column=2, padx=6)

        ttk.Label(voz, text="Transcrição:").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        self.cmb_stt = ttk.Combobox(voz, state="readonly", width=16,
                                    values=["auto", "whisper", "google", "vosk"])
        self.cmb_stt.grid(row=1, column=1, sticky="w", padx=6)

        ttk.Label(voz, text="Fala:").grid(row=2, column=0, sticky="w", padx=10, pady=6)
        self.cmb_tts = ttk.Combobox(voz, state="readonly", width=16,
                                    values=["auto", "edge", "openai", "sapi"])
        self.cmb_tts.grid(row=2, column=1, sticky="w", padx=6)

        ttk.Label(voz, text="Palavra de ativação:").grid(row=3, column=0, sticky="w",
                                                          padx=10, pady=6)
        self.ent_wake = ttk.Entry(voz, width=16)
        self.ent_wake.grid(row=3, column=1, sticky="w", padx=6)

        ttk.Label(voz, text="Hotkey global:").grid(row=4, column=0, sticky="w", padx=10, pady=6)
        self.ent_hotkey = ttk.Entry(voz, width=16)
        self.ent_hotkey.grid(row=4, column=1, sticky="w", padx=6)

        self.var_ia_comandos = tk.BooleanVar(value=True)
        ttk.Checkbutton(voz, text="Usar a IA para entender os comandos",
                        variable=self.var_ia_comandos).grid(row=5, column=0, sticky="w",
                                                           padx=10, pady=4)
        self.var_falar = tk.BooleanVar(value=True)
        ttk.Checkbutton(voz, text="Falar as confirmações em voz",
                        variable=self.var_falar).grid(row=6, column=0, sticky="w",
                                                     padx=10, pady=(4, 10))

    # -- Ferramentas ----------------------------------------------------
    def _tab_ferramentas(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Ferramentas")
        ttk.Label(aba, text="Estas são as ferramentas que o Jarvis sabe usar:",
                  anchor="w").pack(fill="x", padx=18, pady=(18, 6))
        colunas = ("id", "Título", "Descrição")
        self.tree_ferramentas = ttk.Treeview(aba, columns=colunas, show="headings", height=12)
        for col, titulo, largura in (("id", "ID", 150), ("Título", "Título", 160),
                                     ("Descrição", "Descrição", 560)):
            self.tree_ferramentas.heading(col, text=titulo)
            self.tree_ferramentas.column(col, width=largura, anchor="w")
        self.tree_ferramentas.pack(fill="both", expand=True, padx=18, pady=6)
        self._preencher_ferramentas()

        self.var_comandos = tk.BooleanVar(value=False)
        ttk.Checkbutton(aba, text="Permitir executar comandos do sistema pela voz "
                                   "(ex.: 'executar ipconfig')",
                        variable=self.var_comandos,
                        command=self._salvar_config).pack(anchor="w", padx=18, pady=(4, 12))

    def _preencher_ferramentas(self) -> None:
        for item in self.tree_ferramentas.get_children():
            self.tree_ferramentas.delete(item)
        for ferramenta in self.assistente.ferramentas.todas():
            self.tree_ferramentas.insert("", "end", values=(ferramenta["id"], ferramenta["titulo"],
                                                           ferramenta["descricao"]))

    # -- Atalhos --------------------------------------------------------
    def _tab_atalhos(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Atalhos")
        ttk.Label(aba, text="Nome falado  ->  aplicativo, caminho ou site",
                  anchor="w").pack(fill="x", padx=18, pady=(18, 6))
        colunas = ("nome", "alvo")
        self.tree_atalhos = ttk.Treeview(aba, columns=colunas, show="headings", height=11)
        self.tree_atalhos.heading("nome", text="Nome falado")
        self.tree_atalhos.heading("alvo", text="Aplicativo / caminho / site")
        self.tree_atalhos.column("nome", width=220, anchor="w")
        self.tree_atalhos.column("alvo", width=560, anchor="w")
        self.tree_atalhos.pack(fill="both", expand=True, padx=18, pady=6)

        formulario = ttk.Frame(aba)
        formulario.pack(fill="x", padx=18, pady=(4, 14))
        ttk.Label(formulario, text="Nome:").pack(side="left")
        self.ent_nome_app = ttk.Entry(formulario, width=20)
        self.ent_nome_app.pack(side="left", padx=6)
        ttk.Label(formulario, text="Alvo:").pack(side="left", padx=(10, 0))
        self.ent_alvo_app = ttk.Entry(formulario, width=44)
        self.ent_alvo_app.pack(side="left", padx=6)
        ttk.Button(formulario, text="Adicionar", command=self._adicionar_atalho).pack(side="left", padx=6)
        ttk.Button(formulario, text="Remover", command=self._remover_atalho).pack(side="left")

    # -- Programas (índice do computador) --------------------------------
    def _tab_programas(self) -> None:
        """Índice de programas e arquivos (como o painel do app original)."""
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Programas")
        barra = ttk.Frame(aba)
        barra.pack(fill="x", padx=18, pady=(18, 6))
        ttk.Label(barra, text="Programas e arquivos instalados no computador",
                  anchor="w").pack(side="left")
        ttk.Button(barra, text="Atualizar índice",
                   command=self._atualizar_indice_ui).pack(side="right")
        self.lbl_indice = ttk.Label(barra, text="", anchor="w")
        self.lbl_indice.pack(side="left", padx=10)

        colunas = ("tipo", "nome", "caminho")
        self.tree_programas = ttk.Treeview(aba, columns=colunas, show="headings", height=16)
        self.tree_programas.heading("tipo", text="Tipo")
        self.tree_programas.heading("nome", text="Nome")
        self.tree_programas.heading("caminho", text="Caminho")
        self.tree_programas.column("tipo", width=90, anchor="center")
        self.tree_programas.column("nome", width=260, anchor="w")
        self.tree_programas.column("caminho", width=520, anchor="w")
        self.tree_programas.pack(fill="both", expand=True, padx=18, pady=6)

        rodape = ttk.Frame(aba)
        rodape.pack(fill="x", padx=18, pady=(4, 14))
        ttk.Label(rodape, text="Dica: fale “Jarvis, abra o <programa>” — o assistente "
                               "acha o ícone na tela e clica.").pack(side="left")
        ttk.Button(rodape, text="Abrir o selecionado",
                   command=self._abrir_programo_ui).pack(side="right")

    def _preencher_programas(self) -> None:
        for item in self.tree_programas.get_children():
            self.tree_programas.delete(item)
        indice = self.assistente.indice if self.assistente else None
        if indice is None:
            return
        for nome, caminho in sorted(indice.programas.items())[:400]:
            self.tree_programas.insert("", "end", values=("Programa", nome, caminho))
        for nome, caminho in sorted(indice.arquivos.items())[:200]:
            self.tree_programas.insert("", "end", values=("Arquivo", nome, caminho))
        total = len(indice.programas) + len(indice.arquivos)
        self.lbl_indice.configure(text=f"{len(indice.programas)} programas, "
                                       f"{len(indice.arquivos)} arquivos")

    def _atualizar_indice_ui(self) -> None:
        indice = self.assistente.indice if self.assistente else None
        if indice is None:
            return
        self._log("Atualizando o índice de programas...")

        def _tarefa():
            indice.atualizar(em_segundo_plano=False)
            self._fila_ui.put("__atualizar_programas__")

        threading.Thread(target=_tarefa, daemon=True).start()

    def _abrir_programo_ui(self) -> None:
        selecao = self.tree_programas.selection()
        if not selecao:
            return
        valores = self.tree_programas.item(selecao[0], "values")
        nome, caminho = valores[1], valores[2]
        try:
            if os.name == "nt":
                os.startfile(caminho)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", caminho])
            self._log(f"Abrindo {nome}.")
        except Exception as exc:
            messagebox.showerror("Programas", f"Não consegui abrir {nome}: {exc}")

    # -- Contas ----------------------------------------------------------
    def _tab_contas(self) -> None:
        """Cadastro das contas do usuário e dos contatos."""
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Contas")

        ttk.Label(aba, text="Suas contas — o Jarvis avisa quando chega recado nelas",
                  anchor="w").pack(fill="x", padx=18, pady=(18, 4))

        colunas = ("servico", "identificador", "monitor")
        self.tree_contas = ttk.Treeview(aba, columns=colunas, show="headings", height=6)
        for col, titulo, largura in (("servico", "Serviço", 150),
                                     ("identificador", "Conta / identificador", 330),
                                     ("monitor", "Monitorando", 110)):
            self.tree_contas.heading(col, text=titulo)
            self.tree_contas.column(col, width=largura, anchor="w")
        self.tree_contas.pack(fill="x", padx=18, pady=4)

        formulario = ttk.LabelFrame(aba, text="Adicionar / atualizar conta")
        formulario.pack(fill="x", padx=18, pady=8)
        ttk.Label(formulario, text="Serviço:").grid(row=0, column=0, sticky="w", padx=10, pady=5)
        servicos = [s["label"] for s in servicos_disponiveis()]
        self.cmb_servico = ttk.Combobox(formulario, state="readonly", width=18, values=servicos)
        self.cmb_servico.current(0)
        self.cmb_servico.grid(row=0, column=1, sticky="w", padx=6)
        self.cmb_servico.bind("<<ComboboxSelected>>", lambda _e: self._servico_mudou())

        ttk.Label(formulario, text="Identificador:").grid(row=1, column=0, sticky="w", padx=10, pady=5)
        self.ent_ident = ttk.Entry(formulario, width=38)
        self.ent_ident.grid(row=1, column=1, sticky="w", padx=6)
        self.lbl_ident_dica = ttk.Label(formulario, text="", anchor="w")
        self.lbl_ident_dica.grid(row=2, column=1, sticky="w", padx=6)

        ttk.Label(formulario, text="Senha de app (Gmail / YouTube por e-mail):").grid(
            row=3, column=0, sticky="w", padx=10, pady=5)
        self.ent_senha = ttk.Entry(formulario, width=38, show="•")
        self.ent_senha.grid(row=3, column=1, sticky="w", padx=6)

        self.var_monitor = tk.BooleanVar(value=True)
        ttk.Checkbutton(formulario, text="Avisar quando chegar mensagem nesta conta",
                        variable=self.var_monitor).grid(row=4, column=0, columnspan=2,
                                                        sticky="w", padx=10, pady=(2, 8))
        acoes = ttk.Frame(formulario)
        acoes.grid(row=5, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 10))
        ttk.Button(acoes, text="💾  Salvar conta", command=self._salvar_conta).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="🗑  Remover conta", command=self._remover_conta).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="🔌  Testar conexão",
                   command=self._testar_conta).pack(side="left")

        ttk.Label(aba, text="Contatos — 'manda mensagem pra minha mãe'",
                  anchor="w").pack(fill="x", padx=18, pady=(10, 4))
        colunas_c = ("nome", "servico", "identificador")
        self.tree_contatos = ttk.Treeview(aba, columns=colunas_c, show="headings", height=6)
        for col, titulo, largura in (("nome", "Nome falado", 170),
                                     ("servico", "Serviço", 130),
                                     ("identificador", "Telefone / e-mail / @", 290)):
            self.tree_contatos.heading(col, text=titulo)
            self.tree_contatos.column(col, width=largura, anchor="w")
        self.tree_contatos.pack(fill="x", padx=18, pady=4)

        formulario_c = ttk.Frame(aba)
        formulario_c.pack(fill="x", padx=18, pady=(4, 8))
        ttk.Label(formulario_c, text="Nome:").pack(side="left")
        self.ent_contato_nome = ttk.Entry(formulario_c, width=18)
        self.ent_contato_nome.pack(side="left", padx=6)
        ttk.Label(formulario_c, text="Serviço:").pack(side="left", padx=(10, 0))
        self.cmb_contato_servico = ttk.Combobox(formulario_c, state="readonly", width=14, values=servicos)
        self.cmb_contato_servico.current(0)
        self.cmb_contato_servico.pack(side="left", padx=6)
        ttk.Label(formulario_c, text="Identificador:").pack(side="left", padx=(10, 0))
        self.ent_contato_id = ttk.Entry(formulario_c, width=22)
        self.ent_contato_id.pack(side="left", padx=6)
        ttk.Button(formulario_c, text="Adicionar", command=self._adicionar_contato).pack(side="left", padx=6)
        ttk.Button(formulario_c, text="Remover", command=self._remover_contato).pack(side="left")

        ttk.Label(aba, text="Ponte local: solte um arquivo .json em "
                            "%APPDATA%\\AssistenteVoz\\inbox ou envie um POST para "
                            "http://127.0.0.1:8765/notificar "
                            '{"servico":"whatsapp","remetente":"Maria","texto":"oi"}',
                  anchor="w", wraplength=880).pack(fill="x", padx=18, pady=(6, 14))

    def _servico_mudou(self) -> None:
        """Atualiza a dica do campo conforme o serviço escolhido."""
        indice = self.cmb_servico.current()
        lista = servicos_disponiveis()
        if not (0 <= indice < len(lista)):
            return
        dados = lista[indice]
        self.lbl_ident_dica.configure(text=f"Ex.: {dados['identificador']}")
        if dados["id"] == "youtube":
            self.lbl_ident_dica.configure(
                text="Coloque o e-mail usado na conta do YouTube (para avisos de "
                     "comentários) ou o @canal (para vídeos novos).")
        elif dados["id"] == "gmail":
            self.lbl_ident_dica.configure(
                text="Seu e-mail do Gmail. A senha abaixo é a senha de app.")
        elif dados["id"] == "whatsapp":
            self.lbl_ident_dica.configure(text="Ex.: +55 11 99999-8888")

    def _salvar_conta(self) -> None:
        lista = servicos_disponiveis()
        indice = self.cmb_servico.current()
        if not (0 <= indice < len(lista)):
            return
        servico = lista[indice]["id"]
        identificador = self.ent_ident.get().strip()
        if not identificador:
            messagebox.showinfo("Contas", "Informe o identificador da conta.")
            return
        conta = self.contas.cadastrar_conta(servico, identificador,
                                            nome=lista[indice]["label"])
        conta["senha"] = self.ent_senha.get().strip()
        conta["monitor"] = bool(self.var_monitor.get())
        self.contas.cadastrar_conta(servico, identificador, nome=lista[indice]["label"],
                                    extra=dict(conta.get("extra") or {}))
        # refaz a conta preservando os campos que a interface controla
        contas = [c for c in self.contas.contas()
                  if str(c.get("servico", "")).lower() != servico]
        conta["servico"] = servico
        contas.append(conta)
        self.config.set("accounts", contas)
        self.config.save()
        self._preencher_contas()
        self._log(f"Conta {lista[indice]['label']} salva.")
        if servico == "youtube" and "@" in identificador:
            self._log("YouTube conectado pelo e-mail: o Jarvis vai avisar de novos "
                      "comentários, respostas e inscritos.")

    def _remover_conta(self) -> None:
        selecao = self.tree_contas.selection()
        if not selecao:
            return
        servico = self.tree_contas.item(selecao[0], "values")[0]
        self.contas.remover_conta(str(servico))
        self._preencher_contas()

    def _testar_conta(self) -> None:
        conta = self.contas.conta(self._servico_atual())
        if not conta:
            messagebox.showinfo("Contas", "Salve a conta antes de testar.")
            return
        if conta.get("servico") == "gmail":
            if not conta.get("senha"):
                messagebox.showwarning("Gmail", "Informe a senha de app do Gmail.")
                return

            def _tarefa():
                from assistant.notify import MonitorGmail
                monitor = MonitorGmail(self.config, conta)
                try:
                    import imaplib
                    caixa = imaplib.IMAP4_SSL("imap.gmail.com", 993)
                    caixa.login(conta.get("identificador"), conta.get("senha"))
                    caixa.logout()
                    ok, msg = True, "Conexão com o Gmail OK!"
                except Exception as exc:
                    ok, msg = False, f"Falha: {exc}"
                self.after(0, lambda: messagebox.showinfo("Teste de conexão", msg))

            threading.Thread(target=_tarefa, daemon=True).start()
        else:
            messagebox.showinfo("Teste de conexão",
                                f"Conta {info_servico(conta.get('servico'))['label']} salva.")

    def _servico_atual(self) -> str:
        indice = self.cmb_servico.current()
        lista = servicos_disponiveis()
        return lista[indice]["id"] if 0 <= indice < len(lista) else ""

    def _adicionar_contato(self) -> None:
        nome = self.ent_contato_nome.get().strip()
        identificador = self.ent_contato_id.get().strip()
        if not nome or not identificador:
            messagebox.showinfo("Contatos", "Preencha o nome e o identificador.")
            return
        lista = servicos_disponiveis()
        indice = self.cmb_contato_servico.current()
        servico = lista[indice]["id"] if 0 <= indice < len(lista) else ""
        self.contas.cadastrar_contato(nome, servico, identificador)
        self.ent_contato_nome.delete(0, "end")
        self.ent_contato_id.delete(0, "end")
        self._preencher_contatos()

    def _remover_contato(self) -> None:
        selecao = self.tree_contatos.selection()
        if not selecao:
            return
        nome = self.tree_contatos.item(selecao[0], "values")[0]
        self.contas.remover_contato(nome)
        self._preencher_contatos()

    def _preencher_contas(self) -> None:
        for item in self.tree_contas.get_children():
            self.tree_contas.delete(item)
        for conta in self.contas.contas():
            self.tree_contas.insert("", "end", values=(
                info_servico(conta.get("servico"))["label"],
                conta.get("identificador", ""),
                "sim" if conta.get("monitor") else "não"))

    def _preencher_contatos(self) -> None:
        for item in self.tree_contatos.get_children():
            self.tree_contatos.delete(item)
        for nome, dados in sorted(self.contas.contatos().items()):
            self.tree_contatos.insert("", "end", values=(
                nome, info_servico(dados.get("servico"))["label"], dados.get("identificador", "")))

    # -- Notificações ----------------------------------------------------
    def _tab_notificacoes(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Notificações")

        # --- status da ponte (WhatsApp / Instagram / TikTok) ---------------
        quadro_ponte = ttk.LabelFrame(aba, text="Ponte do navegador "
                                                "(WhatsApp, Instagram, TikTok)")
        quadro_ponte.pack(fill="x", padx=18, pady=(18, 8))
        self.lbl_status_ponte = ttk.Label(quadro_ponte, text="Verificando…", anchor="w")
        self.lbl_status_ponte.grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 2))
        ttk.Label(quadro_ponte,
                  text="Instale a extensão 'Assistente de Voz — Ponte' no Chrome/Edge "
                       "(abra chrome://extensions, ative o Modo do desenvolvedor e "
                       "carregue a pasta 'ponte' do programa).",
                  wraplength=860, foreground="#90A4AE").grid(row=1, column=0, columnspan=2,
                                                              sticky="w", padx=10, pady=(0, 6))
        acoes_ponte = ttk.Frame(quadro_ponte)
        acoes_ponte.grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 10))
        ttk.Button(acoes_ponte, text="🔄 Verificar ponte",
                   command=self._verificar_ponte).pack(side="left", padx=(0, 8))
        ttk.Button(acoes_ponte, text="📂 Abrir pasta da ponte",
                   command=self._abrir_pasta_ponte).pack(side="left", padx=(0, 8))
        ttk.Button(acoes_ponte, text="🧪 Testar recado",
                   command=self._testar_recado).pack(side="left")

        # campos do teste manual
        teste = ttk.Frame(quadro_ponte)
        teste.grid(row=3, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 10))
        ttk.Label(teste, text="Remetente:").pack(side="left")
        self.ent_teste = ttk.Entry(teste, width=20)
        self.ent_teste.insert(0, "Maria Silva")
        self.ent_teste.pack(side="left", padx=6)
        ttk.Label(teste, text="Canal:").pack(side="left", padx=(10, 0))
        self.cmb_teste_servico = ttk.Combobox(teste, state="readonly", width=14,
                                              values=["whatsapp", "instagram", "tiktok",
                                                      "gmail", "youtube"])
        self.cmb_teste_servico.current(0)
        self.cmb_teste_servico.pack(side="left", padx=6)

        ttk.Label(aba, text="Recados recebidos", anchor="w").pack(fill="x", padx=18, pady=(10, 4))
        colunas = ("hora", "servico", "remetente", "texto")
        self.tree_notificacoes = ttk.Treeview(aba, columns=colunas, show="headings", height=8)
        for col, titulo, largura in (("hora", "Hora", 80), ("servico", "Serviço", 110),
                                     ("remetente", "Quem mandou", 160),
                                     ("texto", "Mensagem", 470)):
            self.tree_notificacoes.heading(col, text=titulo)
            self.tree_notificacoes.column(col, width=largura, anchor="w")
        self.tree_notificacoes.pack(fill="x", padx=18, pady=4)

        acoes = ttk.Frame(aba)
        acoes.pack(fill="x", padx=18, pady=4)
        ttk.Button(acoes, text="💬 Abrir conversa", command=self._abrir_conversa_ui).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="⏰ Criar lembrete", command=self._criar_lembrete_ui).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="🔊 Ler em voz alta", command=self._ler_mensagem_ui).pack(side="left", padx=(0, 8))
        ttk.Button(acoes, text="🗑 Limpar lista", command=self._limpar_notificacoes).pack(side="left")

        ttk.Label(aba, text="Lembretes", anchor="w").pack(fill="x", padx=18, pady=(12, 4))
        colunas_l = ("quando", "texto", "origem")
        self.tree_lembretes = ttk.Treeview(aba, columns=colunas_l, show="headings", height=6)
        for col, titulo, largura in (("quando", "Quando", 160), ("texto", "O que lembrar", 300),
                                     ("origem", "Origem", 360)):
            self.tree_lembretes.heading(col, text=titulo)
            self.tree_lembretes.column(col, width=largura, anchor="w")
        self.tree_lembretes.pack(fill="x", padx=18, pady=4)
        acoes_l = ttk.Frame(aba)
        acoes_l.pack(fill="x", padx=18, pady=(4, 14))
        ttk.Button(acoes_l, text="🗑 Remover lembrete",
                   command=self._remover_lembrete).pack(side="left", padx=(0, 8))
        ttk.Button(acoes_l, text="🔄 Atualizar",
                   command=self._preencher_lembretes).pack(side="left")

        self._notificacoes: List[Dict[str, Any]] = []

    def _verificar_ponte(self) -> None:
        """Consulta o status da ponte do navegador."""
        ponte = self.assistente.monitores.ponte
        ponte.iniciar()
        status = ponte.status()
        if status["conectado"]:
            canais = ", ".join(status["canais"]) or "todos"
            self.lbl_status_ponte.configure(
                text=f"✅ Ponte conectada — canais: {canais}", foreground="#4CAF50")
        else:
            self.lbl_status_ponte.configure(
                text="⚠️ Ponte sem resposta. A extensão não está instalada/ligada "
                     "— o WhatsApp, Instagram e TikTok não vão avisar.",
                foreground="#FFA000")

    def _abrir_pasta_ponte(self) -> None:
        pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ponte")
        if not os.path.isdir(pasta):
            messagebox.showinfo("Ponte", f"Pasta não encontrada:\n{pasta}")
            return
        try:
            if os.name == "nt":
                os.startfile(pasta)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", pasta])
        except Exception as exc:
            messagebox.showerror("Ponte", f"Não consegui abrir a pasta:\n{exc}")

    def _testar_recado(self) -> None:
        """Simula uma mensagem chegando, para testar o fluxo inteiro."""
        from assistant.notify import Notificacao
        nome = self.ent_teste.get().strip() or "Maria Silva"
        servico = self.cmb_teste_servico.get().strip() or "whatsapp"
        notificacao = Notificacao(servico, nome, "Oi Jarvis, tudo bem?",
                                  identificador=nome, origem="Teste manual")
        self.assistente._ao_receber_mensagem(notificacao)
        self._log(f"🧪 Recado de teste de {nome} ({servico}).")

    def _preencher_notificacoes(self) -> None:
        for item in self.tree_notificacoes.get_children():
            self.tree_notificacoes.delete(item)
        for dados in reversed(self._notificacoes):
            self.tree_notificacoes.insert("", "end", values=(
                dados.get("hora", ""), dados.get("servico", ""),
                dados.get("remetente", ""), (dados.get("texto") or "")[:80]))

    def _preencher_lembretes(self) -> None:
        for item in self.tree_lembretes.get_children():
            self.tree_lembretes.delete(item)
        for lembrete in self.lembretes.todos():
            self.tree_lembretes.insert("", "end", values=(
                lembrete.quando.strftime("%d/%m %H:%M"), lembrete.texto, lembrete.origem))

    def _notificacao_selecionada(self) -> Optional[Dict[str, Any]]:
        selecao = self.tree_notificacoes.selection()
        if not selecao:
            return None
        indice = self.tree_notificacoes.index(selecao[0])
        lista = list(reversed(self._notificacoes))
        if 0 <= indice < len(lista):
            return lista[indice]
        return None

    def _abrir_conversa_ui(self) -> None:
        dados = self._notificacao_selecionada()
        if not dados:
            return
        from assistant.accounts import link_conversa
        link = link_conversa(dados.get("servico", ""), dados.get("identificador", "")
                              or dados.get("remetente", ""))
        if link:
            import webbrowser
            webbrowser.open(link)
            self._log(f"Conversa aberta: {dados.get('remetente')}")

    def _criar_lembrete_ui(self) -> None:
        dados = self._notificacao_selecionada()
        if not dados:
            return
        resposta = messagebox.askstring("Lembrete", "Quando devo lembrar? (ex.: daqui 2 horas)")
        if not resposta:
            return
        from assistant.reminders import descrever_quando, parse_quando
        momento = parse_quando(resposta)
        if momento is None:
            messagebox.showwarning("Lembrete", "Não entendi o horário.")
            return
        texto = f"mandar mensagem para {dados.get('remetente')}"
        self.lembretes.criar(texto, momento, origem=dados.get("texto", ""),
                             canal=dados.get("servico", ""), pessoa=dados.get("remetente", ""))
        self._preencher_lembretes()
        messagebox.showinfo("Lembrete", f"Combinado: {descrever_quando(momento)}.")

    def _ler_mensagem_ui(self) -> None:
        dados = self._notificacao_selecionada()
        if not dados:
            return
        texto = dados.get("texto") or ""
        self.assistente.falante.speak_async(f"Mensagem de {dados.get('remetente')}: {texto}")

    def _limpar_notificacoes(self) -> None:
        self._notificacoes = []
        self._preencher_notificacoes()

    def _remover_lembrete(self) -> None:
        selecao = self.tree_lembretes.selection()
        if not selecao:
            return
        lembretes = self.lembretes.todos()
        indice = self.tree_lembretes.index(selecao[0])
        if 0 <= indice < len(lembretes):
            self.lembretes.remover(lembretes[indice].id)
        self._preencher_lembretes()

    # -- Registros ------------------------------------------------------
    def _tab_registros(self) -> None:
        aba = ttk.Frame(self.notebook)
        self.notebook.add(aba, text="Registros")
        self.txt_logs = tk.Text(aba, height=20, bg="#08161F", fg="#B8E6F0",
                                insertbackground="#00E5FF", relief="flat", wrap="word")
        self.txt_logs.pack(fill="both", expand=True, padx=18, pady=(18, 8))
        self.txt_logs.configure(state="disabled")
        ttk.Button(aba, text="Limpar registros", command=self._limpar_logs).pack(anchor="w",
                                                                                padx=18, pady=(0, 12))

    # ---------------------------------------------------------- config UI
    def _carregar_config_ui(self) -> None:
        cfg = self.config
        provedores = list(PROVIDERS.keys())
        indice = provedores.index(cfg.provider) if cfg.provider in provedores else 0
        self.cmb_provedor.current(indice)
        self.ent_chave.insert(0, cfg.get("api_key") or "")
        self.ent_base.insert(0, cfg.get("base_url") or "")
        self.ent_modelo.insert(0, cfg.get("model") or "")
        self.ent_whisper.insert(0, cfg.get("whisper_model") or "")
        vozes = [rotulo for _id, rotulo in EDGE_VOICES]
        rotulo_voz = dict((v, k) for k, v in EDGE_VOICES).get(cfg.voice, "Jarvis (pt-BR, masculino)")
        self.cmb_voz.current(vozes.index(rotulo_voz) if rotulo_voz in vozes else 0)
        self.cmb_stt.set(cfg.get("stt_backend") or "auto")
        self.cmb_tts.set(cfg.get("tts_backend") or "auto")
        self.ent_wake.insert(0, cfg.get("wake_word") or "jarvis")
        self.ent_hotkey.insert(0, cfg.get("hotkey") or "ctrl+alt+j")
        self.var_ia_comandos.set(bool(cfg.get("use_ai_for_commands", True)))
        self.var_falar.set(bool(cfg.get("speak_confirmations", True)))
        self.var_comandos.set(bool(cfg.get("allow_system_commands", False)))
        self.var_overlay.set(bool(cfg.get("show_overlay", True)))
        self.var_audiobridge.set(bool(cfg.get("audiobridge_to_phone", False)))
        modo = str(cfg.get("overlay_mode") or "ao_ativar")
        self.cmb_overlay.set(modo if modo in ("ao_ativar", "sempre") else "ao_ativar")
        self._preencher_atalhos()
        self._preencher_contas()
        self._preencher_contatos()
        self._preencher_lembretes()
        self._preencher_notificacoes()
        self._atualizar_infos()
        if not self.config.get("show_overlay", True):
            self.overlay.hide()

    def _salvar_config(self) -> None:
        provedores = list(PROVIDERS.keys())
        sel = self.cmb_provedor.current()
        prov = provedores[sel] if 0 <= sel < len(provedores) else "openai"
        vozes = [rotulo for _id, rotulo in EDGE_VOICES]
        sel_voz = self.cmb_voz.current()
        voz = dict((v, k) for k, v in EDGE_VOICES).get(vozes[sel_voz]) if 0 <= sel_voz < len(vozes) else None

        self.config.update({
            "provider": prov,
            "api_key": self.ent_chave.get().strip(),
            "base_url": self.ent_base.get().strip(),
            "model": self.ent_modelo.get().strip(),
            "whisper_model": self.ent_whisper.get().strip(),
            "voice": voz or self.config.voice,
            "stt_backend": self.cmb_stt.get().strip() or "auto",
            "tts_backend": self.cmb_tts.get().strip() or "auto",
            "wake_word": self.ent_wake.get().strip() or "jarvis",
            "hotkey": self.ent_hotkey.get().strip() or "ctrl+alt+j",
            "use_ai_for_commands": bool(self.var_ia_comandos.get()),
            "speak_confirmations": bool(self.var_falar.get()),
            "allow_system_commands": bool(self.var_comandos.get()),
            "show_overlay": bool(self.var_overlay.get()),
            "overlay_mode": self.cmb_overlay.get().strip() or "ao_ativar",
            "audiobridge_to_phone": bool(self.var_audiobridge.get()),
        })
        self.config.save()
        self._atualizar_infos()
        self._log("Configuração salva.")

    def _provedor_mudou(self) -> None:
        provedores = list(PROVIDERS.keys())
        sel = self.cmb_provedor.current()
        prov = provedores[sel] if 0 <= sel < len(provedores) else "openai"
        info = PROVIDERS[prov]
        self.ent_base.delete(0, "end")
        self.ent_modelo.delete(0, "end")
        self.ent_whisper.delete(0, "end")
        if prov != "custom":
            self.ent_base.insert(0, info["base_url"])
            self.ent_modelo.insert(0, info["model"])
            if info["whisper_model"]:
                self.ent_whisper.insert(0, info["whisper_model"])
        self.lbl_dica_chave.config(text=f"Chave em: {info['hint']}")

    def _alternar_visibilidade_chave(self) -> None:
        if str(self.ent_chave.cget("show")) == "•":
            self.ent_chave.config(show="")
            self.btn_ver_chave.config(text="Ocultar")
        else:
            self.ent_chave.config(show="•")
            self.btn_ver_chave.config(text="Mostrar")

    def _apagar_chave(self) -> None:
        self.ent_chave.delete(0, "end")
        self._salvar_config()
        self._log("Chave de API apagada.")

    # ------------------------------------------------------------ ações
    def _iniciar(self) -> None:
        self._atualizar_infos()
        if self.hotkey.start():
            self._log(f"Hotkey global ativa: {self.config.hotkey}")
        else:
            self._log(f"Hotkey global indisponível: {self.hotkey.erro}")
        if self.assistente.iniciar():
            self._set_estado("ouvindo", "Jarvis pronto")
            self.btn_iniciar.config(text="⏹  Parar escuta")
        else:
            self._set_estado("erro", "Microfone indisponível")

    def _alternar_escuta(self) -> None:
        if self.assistente.rodando:
            self.assistente.parar()
            self.btn_iniciar.config(text="▶  Iniciar escuta")
            self._set_estado("idle", "Assistente parado")
        else:
            if self.assistente.iniciar():
                self.btn_iniciar.config(text="⏹  Parar escuta")
                self._set_estado("ouvindo", "Jarvis pronto")
            else:
                self._set_estado("erro", "Microfone indisponível")

    def _ouvir_agora(self) -> None:
        self.assistente.ouvir_agora()

    def _hotkey_pressionada(self) -> None:
        self.after(0, self._ouvir_agora)

    def _testar_voz(self) -> None:
        texto = "Sim senhor, estou pronto para seus comandos."
        self._set_estado("falando", "Jarvis falando...")
        def _fim():
            self._set_estado("ouvindo" if self.assistente.rodando else "idle", "")
        self.assistente.falante.speak_async(texto, on_end=_fim)

    def _testar_ia(self) -> None:
        self._salvar_config()
        if not self.config.has_ai:
            messagebox.showinfo("Inteligência artificial",
                                "Informe uma chave de API para conectar a IA.")
            return

        def _tarefa():
            from assistant import llm
            ok, mensagem = llm.testar_conexao(self.config)
            self.after(0, lambda: self._resultado_teste_ia(ok, mensagem))

        threading.Thread(target=_tarefa, daemon=True).start()

    def _resultado_teste_ia(self, ok: bool, mensagem: str) -> None:
        if ok:
            messagebox.showinfo("Inteligência artificial", mensagem)
        else:
            messagebox.showerror("Inteligência artificial", mensagem)

    def _listar_modelos(self) -> None:
        """Pergunta ao provedor quais modelos ele serve hoje."""
        self._salvar_config()
        if not self.config.has_ai:
            messagebox.showinfo("Inteligência artificial",
                                "Informe uma chave de API para listar os modelos.")
            return

        def _tarefa():
            from assistant import llm
            modelos, erro = llm.listar_modelos(self.config)
            self._fila_ui.put("__modelos__:" + ("|".join(modelos) if not erro else "ERRO:" + erro))

        threading.Thread(target=_tarefa, daemon=True).start()

    def _resultado_modelos(self, modelos: List[str], erro: str) -> None:
        if erro:
            messagebox.showerror("Inteligência artificial", erro)
            return
        if not modelos:
            messagebox.showinfo("Inteligência artificial",
                                "O provedor não devolveu nenhum modelo.")
            return
        janela = tk.Toplevel(self)
        janela.title("Modelos disponíveis")
        janela.geometry("520x420")
        janela.configure(bg="#0E1A24")
        ttk.Label(janela, text="Escolha o modelo que o Jarvis deve usar:",
                  foreground="#E6F7FF").pack(anchor="w", padx=16, pady=(14, 6))
        lista = tk.Listbox(janela, font=("Consolas", 10), bg="#12303F", fg="#E6F7FF",
                           selectbackground="#2196F3", highlightthickness=0)
        lista.pack(fill="both", expand=True, padx=16, pady=6)
        for modelo in modelos:
            lista.insert("end", modelo)
        # já seleciona o modelo configurado
        atual = self.config.model
        for i, modelo in enumerate(modelos):
            if modelo == atual:
                lista.selection_set(i)
                lista.see(i)
                break

        def _usar():
            selecao = lista.curselection()
            if not selecao:
                messagebox.showinfo("Modelos", "Escolha um modelo primeiro.")
                return
            self.ent_modelo.delete(0, "end")
            self.ent_modelo.insert(0, modelos[selecao[0]])
            self.config.set("model", modelos[selecao[0]])
            self.config.save()
            janela.destroy()
            self._log(f"Modelo escolhido: {modelos[selecao[0]]}")

        botoes = ttk.Frame(janela)
        botoes.pack(fill="x", padx=16, pady=(4, 14))
        ttk.Button(botoes, text="Usar este modelo", command=_usar).pack(side="left")
        ttk.Button(botoes, text="Fechar", command=janela.destroy).pack(side="left", padx=8)

    def _chave_digitada(self, _evento=None) -> None:
        """Detecta o provedor pelo prefixo da chave enquanto o usuário digita."""
        chave = self.ent_chave.get().strip()
        if not chave:
            return
        provedor = detectar_provedor(chave)
        if not provedor:
            return
        provedores = list(PROVIDERS.keys())
        atual = self.cmb_provedor.current()
        atual_id = provedores[atual] if 0 <= atual < len(provedores) else "openai"
        if atual_id == provedor:
            return
        # Só troca se o usuário não tiver escolhido outro provedor de propósito.
        if str(self.config.get("provider") or "openai") in ("", "openai", provedor):
            self.cmb_provedor.current(provedores.index(provedor))
            self._provedor_mudou()
        self.lbl_dica_chave.config(
            text=f"Provedor detectado: {PROVIDERS[provedor]['label']} — "
                 f"chaves em {PROVIDERS[provedor]['hint']}")

    def _comando_direto(self, ferramenta: str, argumentos: dict) -> None:
        """Executa uma ferramenta sem falar (teste pelos botões)."""
        resultado = self.assistente.ferramentas.executar(ferramenta, argumentos)
        self._log(f"[{ferramenta}] {'OK' if resultado.ok else 'ERRO'}: {resultado.mensagem}")
        if not resultado.ok:
            messagebox.showwarning("Falha", resultado.mensagem)

    # --------------------------------------------------------- atalhos
    def _preencher_atalhos(self) -> None:
        for item in self.tree_atalhos.get_children():
            self.tree_atalhos.delete(item)
        apps = self.config.get("apps") or {}
        for nome, alvo in sorted(apps.items()):
            self.tree_atalhos.insert("", "end", values=(nome, alvo))

    def _adicionar_atalho(self) -> None:
        nome = self.ent_nome_app.get().strip()
        alvo = self.ent_alvo_app.get().strip()
        if not nome or not alvo:
            messagebox.showinfo("Atalhos", "Preencha o nome e o alvo.")
            return
        self.config.set_app(nome, alvo)
        self.config.save()
        self.ent_nome_app.delete(0, "end")
        self.ent_alvo_app.delete(0, "end")
        self._preencher_atalhos()

    def _remover_atalho(self) -> None:
        selecao = self.tree_atalhos.selection()
        if not selecao:
            return
        nome = self.tree_atalhos.item(selecao[0], "values")[0]
        self.config.remove_app(nome)
        self.config.save()
        self._preencher_atalhos()

    # ------------------------------------------------------------ logs
    def _log(self, texto: str) -> None:
        if threading.current_thread() is not threading.main_thread():
            # Chamado de thread de fundo: enfileira para a thread principal.
            self._fila_ui.put(texto)
            return
        self._logs.append(texto)
        if len(self._logs) > 500:
            self._logs = self._logs[-500:]
        if not hasattr(self, "txt_logs"):
            return
        try:
            self.txt_logs.configure(state="normal")
            self.txt_logs.insert("end", texto + "\n")
            self.txt_logs.see("end")
            self.txt_logs.configure(state="disabled")
        except tk.TclError:
            pass

    def _limpar_logs(self) -> None:
        self._logs = []
        try:
            self.txt_logs.configure(state="normal")
            self.txt_logs.delete("1.0", "end")
            self.txt_logs.configure(state="disabled")
        except tk.TclError:
            pass

    # --------------------------------------------------------- estado UI
    def _set_estado(self, estado: str, mensagem: str = "") -> None:
        cor = CORES.get(estado, CORES["idle"])
        try:
            self.canvas.itemconfig(self._nucleo, fill=cor)
        except tk.TclError:
            return
        rotulos = {
            "idle": "Parado",
            "ouvindo": "Ouvindo",
            "processando": "Processando",
            "executando": "Executando",
            "falando": "Falando",
            "erro": "Erro",
        }
        self.lbl_estado.config(text=rotulos.get(estado, estado))
        self.lbl_detalhe.config(text=mensagem or "")
        self.overlay.set_state(estado, mensagem)

    def _atualizar_infos(self) -> None:
        self.lbl_stt.config(text=f"Transcrição: {self.assistente.transcritor.active_name}")
        self.lbl_tts.config(text=f"Voz: {self.config.voice}")
        self.lbl_hotkey.config(text=f"Hotkey global: {self.config.hotkey}")
        chave = self.config.api_key
        self.lbl_ia.config(text=f"IA: {self.config.provider_info['label']} — "
                                f"{'chave configurada' if chave else 'sem chave (modo regras)'}")

    def _alternar_overlay(self) -> None:
        """Liga/desliga o indicador do topo da tela."""
        self._salvar_config()

    # ------------------------------------------------------------- loop
    def _poll(self) -> None:
        if self._closing:
            return
        # Status da ponte (WhatsApp/Instagram/TikTok) — atualiza 1x por segundo
        agora = time.monotonic()
        if agora - getattr(self, "_ultimo_status_ponte", 0) > 5:
            self._ultimo_status_ponte = agora
            try:
                self._verificar_ponte()
            except Exception:
                pass
        # Logs e ações enfileirados pelas threads de fundo
        while True:
            try:
                item = self._fila_ui.get_nowait()
            except queue.Empty:
                break
            if item == "__atualizar_programas__":
                self._preencher_programas()
            elif item.startswith("__modelos__:"):
                carga = item[len("__modelos__:"):]
                if carga.startswith("ERRO:"):
                    self._resultado_modelos([], carga[5:])
                else:
                    self._resultado_modelos([m for m in carga.split("|") if m], "")
            else:
                self._log(item)
        for evento in self.assistente.drenar():
            tipo = evento.get("tipo")
            if tipo == "estado":
                self._set_estado(evento.get("estado", "idle"), evento.get("mensagem", ""))
            elif tipo == "texto":
                self.overlay.set_state(self.assistente.estado, "", evento.get("texto", ""))
                self._log(f"🎙 {evento.get('texto', '')}")
            elif tipo == "resultado":
                self._log(f"→ {evento.get('texto', '')}")
            elif tipo == "overlay":
                self.overlay.set_visible(bool(evento.get("visivel", True)))
            elif tipo == "notificacao":
                dados = dict(evento.get("dados") or {})
                import time as _t
                dados["hora"] = _t.strftime("%H:%M:%S")
                dados["servico"] = info_servico(dados.get("servico"))["label"]
                self._notificacoes.append(dados)
                self._preencher_notificacoes()
                self._log(f"🔔 {dados.get('servico')} — {dados.get('remetente')}: "
                          f"{dados.get('texto', '')}")
            elif tipo == "lembrete":
                self._preencher_lembretes()
                self._log(f"⏰ {evento.get('dados', {}).get('texto', '')}")
            elif tipo == "log":
                self._log(evento.get("texto", ""))
            elif tipo == "indice":
                self._preencher_programas()
        if str(self.config.get("overlay_mode") or "ao_ativar") == "sempre":
            self.overlay.set_visible(True)
        self.overlay.refresh()
        self.after(150, self._poll)

    # ------------------------------------------------------------ fechar
    def on_close(self) -> None:
        self._closing = True
        try:
            self.assistente.parar()
        except Exception:
            pass
        try:
            self.hotkey.stop()
        except Exception:
            pass
        try:
            self.overlay.destruir()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
