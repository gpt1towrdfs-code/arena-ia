"""Assistente de Voz (Janvis) — aplicativo para Windows.

Telas:
  Painel       — ligar/desligar a escuta, indicador do topo da tela, atalhos
  Inteligência — chave de API da IA (para o assistente ficar preciso), voz
  Ferramentas  — o que o Jarvis sabe fazer
  Atalhos      — aplicativos e sites que ele abre pelo nome
  Registros    — histórico de tudo que foi falado e executado

Executável: python app.py
"""
import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from assistant import __version__  # noqa: E402
from assistant.config import EDGE_VOICES, PROVIDERS, Config  # noqa: E402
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

        self.assistente = Assistente(self.config, logger=self._log)
        self.overlay = StatusOverlay(self, posicao="topo-centro")
        self.hotkey = HotkeyGlobal(self.config.hotkey, self._hotkey_pressionada)

        self._montar_estilo()
        self._montar_widgets()
        self._carregar_config_ui()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self._poll)
        self.after(500, self._iniciar)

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
        self.var_audiobridge = tk.BooleanVar(value=False)
        self.chk_audiobridge = ttk.Checkbutton(
            opcoes, text="Mandar a voz para o celular (AudioBridge)",
            variable=self.var_audiobridge, command=self._salvar_config)
        self.chk_audiobridge.grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.lbl_dica = ttk.Label(
            opcoes,
            text='Diga "Jarvis, abrir arena" — o Jarvis responde "Sim senhor, '
                 'estou abrindo o aplicativo Arena."',
            anchor="w")
        self.lbl_dica.grid(row=2, column=0, sticky="w", padx=10, pady=(6, 8))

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
        self._preencher_atalhos()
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
            resposta = llm.chat(
                [{"role": "system", "content": "Responda apenas com a palavra OK."},
                 {"role": "user", "content": "teste"}],
                self.config, max_tokens=10)
            ok = bool(resposta and "ok" in resposta.lower())
            self.after(0, lambda: self._resultado_teste_ia(ok, resposta))

        threading.Thread(target=_tarefa, daemon=True).start()

    def _resultado_teste_ia(self, ok: bool, resposta: str) -> None:
        if ok:
            messagebox.showinfo("Inteligência artificial",
                                f"Conexão OK!\n\nProvedor: {self.config.provider_info['label']}\n"
                                f"Modelo: {self.config.model}")
        else:
            messagebox.showerror("Inteligência artificial",
                                 "Não consegui falar com a API.\n\n"
                                 "Confira a chave, a URL base e o modelo.\n\n"
                                 f"Resposta: {truncate(resposta or '(vazia)', 200)}")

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
        self.overlay.toggle()
        self._salvar_config()

    # ------------------------------------------------------------- loop
    def _poll(self) -> None:
        if self._closing:
            return
        for evento in self.assistente.drenar():
            tipo = evento.get("tipo")
            if tipo == "estado":
                self._set_estado(evento.get("estado", "idle"), evento.get("mensagem", ""))
            elif tipo == "texto":
                self.overlay.set_state(self.assistente.estado, "", evento.get("texto", ""))
                self._log(f"🎙 {evento.get('texto', '')}")
            elif tipo == "resultado":
                self._log(f"→ {evento.get('texto', '')}")
            elif tipo == "log":
                self._log(evento.get("texto", ""))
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
