"""Ciclo de vida do Jarvis (motor do assistente de voz).

Fluxo completo:

    microfone -> VAD -> palavra de ativação ("Jarvis")
        -> transcrição do comando
        -> interpretação (IA com chave de API ou regras locais)
        -> execução da ferramenta
        -> fala da confirmação com a voz do Jarvis

Além disso:

    * **Recados**: quando chega mensagem (Gmail, WhatsApp, Instagram, TikTok,
      YouTube ou qualquer ponte local), o Jarvis avisa quem escreveu, em que
      rede foi, e pergunta: "deseja responder agora ou deixar um lembrete?".
    * **Lembretes**: o Jarvis guarda ("daqui 2 horas") e avisa na hora.
    * **Pop-up**: só aparece quando você chama o Jarvis (hotkey, palavra de
      ativação, recado ou lembrete) — some sozinho depois da resposta.

A thread do assistente nunca mexe na interface: tudo é publicado numa fila
(`eventos`) que a thread da UI lê periodicamente.
"""
import queue
import re
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from . import llm, rules
from .accounts import RegistroContas
from .config import Config
from .hotkey import HotkeyGlobal
from .index import Indice
from .mic import FRAME_MS, SAMPLE_RATE, Microfone, VoiceActivity
from .notify import MonitorMensagens, Notificacao
from .reminders import LojaLembretes, descrever_quando, parse_quando
from .stt import Transcriber
from .tools import ToolRegistry, ToolResult
from .tts import Speaker
from .utils import normalize

# Janela mínima de áudio para tentar detectar a palavra de ativação (segundos)
JANELA_MIN_SEG = 1.6
# Tempo máximo de áudio acumulado antes de transcrever
JANELA_MAX_SEG = 4.5
# Silêncio que encerra o comando em andamento
SILENCIO_COMANDO = 1.2
# Tempo que o Jarvis espera uma resposta antes de desistir de uma pergunta
TIMEOUT_PENDENCIA = 45


class Pendencia:
    """Uma pergunta do Jarvis aguardando a resposta do usuário."""

    def __init__(self, tipo: str, dados: Dict[str, Any], pergunta: str,
                 expire_em: float = TIMEOUT_PENDENCIA):
        self.tipo = tipo
        self.dados = dados
        self.pergunta = pergunta
        self.criado = time.monotonic()
        self.expira_em = expire_em

    def expirou(self) -> bool:
        return (time.monotonic() - self.criado) > self.expira_em


class Assistente:
    """O Jarvis propriamente dito."""

    def __init__(self, config: Config, logger: Optional[Callable[[str], None]] = None):
        self.config = config
        self.log = logger or (lambda msg: None)
        self.eventos: "queue.Queue[Dict[str, Any]]" = queue.Queue()

        self.transcritor = Transcriber(config)
        self.falante = Speaker(config)
        self.contas = RegistroContas(config)
        self.lembretes = LojaLembretes(config)
        self.indice = Indice(config, logger=self.log)
        self.contexto: Dict[str, Any] = {}
        self.contexto["alternar_mute"] = self._alternar_mute
        self.ferramentas = ToolRegistry(config, speaker=self.falante, logger=self.log,
                                       contas=self.contas, lembretes=self.lembretes,
                                       contexto=self.contexto, indice=self.indice)
        self.mic = Microfone()
        self.vad = VoiceActivity()
        self.monitores = MonitorMensagens(config, self.contas, self._ao_receber_mensagem,
                                          logger=self.log)
        self.contexto["ponte"] = self.monitores.ponte
        self.hotkey_mute = HotkeyGlobal("alt+m", self._alternar_mute)
        self.mutado = False

        self._thread: Optional[threading.Thread] = None
        self._thread_lembretes: Optional[threading.Thread] = None
        self._parar = threading.Event()
        self._ouvindo = threading.Event()
        self._estado = "idle"
        self._ultimo_texto = ""
        self._audiobridge = None
        self._pendencia: Optional[Pendencia] = None
        self._lock = threading.RLock()
        self._overlay_timer: Optional[threading.Timer] = None

    # ------------------------------------------------------------- eventos
    def _emitir(self, tipo: str, **payload) -> None:
        self.eventos.put({"tipo": tipo, **payload})

    def drenar(self) -> List[Dict[str, Any]]:
        """Retira (e limpa) os eventos pendentes — chamar da thread da UI."""
        saida: List[Dict[str, Any]] = []
        while True:
            try:
                saida.append(self.eventos.get_nowait())
            except queue.Empty:
                break
        return saida

    # -------------------------------------------------------------- estado
    @property
    def estado(self) -> str:
        return self._estado

    def _set_estado(self, estado: str, mensagem: str = "") -> None:
        self._estado = estado
        self._emitir("estado", estado=estado, mensagem=mensagem)

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # -------------------------------------------------------------- pop-up
    def _mostrar_overlay(self) -> None:
        """Chama a atenção: o pop-up do topo da tela aparece."""
        if not self.config.get("show_overlay", True):
            return
        if str(self.config.get("overlay_mode") or "ao_ativar") == "sempre":
            return
        with self._lock:
            if self._overlay_timer is not None:
                self._overlay_timer.cancel()
            segundos = float(self.config.get("overlay_hide_seconds", 8) or 8)
            self._overlay_timer = threading.Timer(segundos, self._esconder_overlay)
            self._overlay_timer.daemon = True
            self._overlay_timer.start()
        self._emitir("overlay", visivel=True)

    def _esconder_overlay(self) -> None:
        self._emitir("overlay", visivel=False)

    # ------------------------------------------------------------ controle
    def iniciar(self) -> bool:
        """Liga o microfone e começa a escuta contínua."""
        if self.rodando:
            return True
        if not self.mic.abrir():
            self._set_estado("erro", "Não consegui abrir o microfone.")
            self._emitir("log", texto="Microfone indisponível.")
            return False
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, name="AssistenteVoz-Loop", daemon=True)
        self._thread.start()
        self._thread_lembretes = threading.Thread(target=self._loop_lembretes,
                                                  name="AssistenteVoz-Lembretes", daemon=True)
        self._thread_lembretes.start()
        self.monitores.iniciar()
        self.indice.iniciar_em_segundo_plano()
        if self.hotkey_mute.start():
            self._emitir("log", texto="Mute total: Alt+M (para e retoma o assistente).")
        self._set_estado("ouvindo", "Jarvis pronto")
        self._emitir("log", texto=f"Escuta contínua ligada (STT: {self.transcritor.active_name}).")
        self._iniciar_audiobridge()
        return True

    # --------------------------------------------------------------- mute
    def _alternar_mute(self) -> None:
        """Alt+M: silencia o assistente por completo (como o app original).

        Interrompe captura, interpretação, mouse, clique, digitação e execução,
        mas o app continua rodando em segundo plano.
        """
        self.mutado = not self.mutado
        from . import vision
        vision.set_bloqueado(self.mutado)
        if self.mutado:
            self._set_estado("idle", "Jarvis silenciado (Alt+M)")
            self._emitir("log", texto="Assistente silenciado: não capta voz nem executa nada.")
        else:
            self._set_estado("ouvindo", "Jarvis pronto")
            self._emitir("log", texto="Assistente reativado.")

    def _atualizar_indice(self) -> None:
        """Atualiza o índice de programas em segundo plano e avisa a interface."""
        def _tarefa():
            self.indice.atualizar(em_segundo_plano=False)
            self._emitir("indice", dados={"programas": len(self.indice.programas),
                                          "arquivos": len(self.indice.arquivos)})
            self._emitir("log", texto=f"Índice atualizado: {len(self.indice.programas)} "
                                      f"programas encontrados.")

        threading.Thread(target=_tarefa, name="AssistenteVoz-Indice", daemon=True).start()

    def parar(self) -> None:
        """Desliga a escuta contínua."""
        self._parar.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3)
        self._thread = None
        self.mic.fechar()
        self.monitores.parar()
        self._parar_audiobridge()
        try:
            self.hotkey_mute.stop()
        except Exception:
            pass
        from . import vision
        vision.set_bloqueado(False)
        self._set_estado("idle", "Assistente parado")

    def ouvir_agora(self) -> bool:
        """Modo push-to-talk (hotkey global): grava e executa na hora."""
        self._mostrar_overlay()
        if self._thread is not None and self._thread.is_alive():
            self._ouvindo.set()
            return True
        threading.Thread(target=self._fluxo_pushtotalk, name="AssistenteVoz-PTT",
                         daemon=True).start()
        return True

    # ------------------------------------------------------- audiobridge
    def _iniciar_audiobridge(self) -> None:
        if not self.config.get("audiobridge_to_phone", False):
            return
        try:
            from .audiobridge import iniciar_ponte
            self._audiobridge = iniciar_ponte(self.log)
            if self._audiobridge is not None:
                self._emitir("log", texto="Áudio enviado ao celular (AudioBridge).")
        except Exception as exc:
            self._emitir("log", texto=f"AudioBridge indisponível: {exc}")

    def _parar_audiobridge(self) -> None:
        if self._audiobridge is not None:
            try:
                self._audiobridge.stop()
            except Exception:
                pass
            self._audiobridge = None

    # --------------------------------------------------------------- loop
    def _loop(self) -> None:
        buffer: List[np.ndarray] = []
        inicio_janela = time.monotonic()
        acordado = False
        ultima_transcricao = 0.0

        while not self._parar.is_set():
            if self.mutado:
                # Mute total (Alt+M): descarta o áudio capturado, sem interpretar nada.
                bloco = self.mic.ler(timeout=0.1)
                buffer = []
                acordado = False
                time.sleep(0.05)
                continue
            if self._ouvindo.is_set():
                self._ouvindo.clear()
                self._fluxo_pushtotalk()
                buffer = []
                acordado = False
                continue

            bloco = self.mic.ler(timeout=0.1)
            if bloco is None:
                if not self.mic.aberto:
                    time.sleep(0.3)
                    if not self.mic.abrir():
                        self._set_estado("erro", "Microfone fechado.")
                        break
                continue

            if not self.vad.is_speech(bloco):
                # Silêncio: finaliza o comando pendente ou a janela de escuta.
                if acordado and buffer:
                    duracao = len(buffer) * FRAME_MS / 1000.0
                    if duracao > 0.35:
                        self._processar_texto(self._transcrever(buffer))
                        buffer = []
                        acordado = False
                    else:
                        buffer = []
                elif buffer and (time.monotonic() - inicio_janela) > 1.0:
                    texto = self._transcrever(buffer)
                    buffer = []
                    if texto:
                        self._emitir("texto", texto=texto)
                        if self._contem_palavra_ativacao(texto):
                            self._set_estado("processando", "Jarvis ouvindo...")
                            self._mostrar_overlay()
                            self._processar_texto(self._remover_palavra_ativacao(texto))
                            continue
                else:
                    buffer = []
                    inicio_janela = time.monotonic()
                continue

            # Há voz.
            if not buffer:
                inicio_janela = time.monotonic()
            buffer.append(bloco)
            duracao = len(buffer) * FRAME_MS / 1000.0

            if not acordado and duracao >= JANELA_MIN_SEG and \
                    (time.monotonic() - ultima_transcricao) > 0.35:
                ultima_transcricao = time.monotonic()
                texto = self._transcrever(buffer)
                if not texto:
                    buffer = buffer[-max(1, int(0.6 * 1000 / FRAME_MS)):]
                    continue
                self._emitir("texto", texto=texto)
                if self._contem_palavra_ativacao(texto):
                    self._mostrar_overlay()
                    resto = self._remover_palavra_ativacao(texto)
                    if resto:
                        self._set_estado("processando", "Jarvis entendendo...")
                        self._processar_texto(resto)
                        buffer = []
                        continue
                    acordado = True
                    buffer = []
                    self._set_estado("processando", "Jarvis ouvindo o comando...")
                    continue
                if duracao >= JANELA_MAX_SEG:
                    buffer = buffer[-max(1, int(0.6 * 1000 / FRAME_MS)):]

        self.mic.fechar()

    # --------------------------------------------------- push-to-talk
    def _fluxo_pushtotalk(self) -> None:
        if not self.mic.aberto and not self.mic.abrir():
            self._set_estado("erro", "Não consegui abrir o microfone.")
            return
        self._set_estado("processando", "Jarvis ouvindo o comando...")
        audio = self.mic.gravar_ate_silencio(self.vad, max_segundos=12.0,
                                               silencio_segundos=SILENCIO_COMANDO)
        if audio is None or len(audio) == 0:
            self._set_estado("ouvindo", "Não ouvi nada.")
            return
        texto = self._transcrever([audio])
        if not texto:
            self._set_estado("ouvindo", "Não consegui entender.")
            return
        self._emitir("texto", texto=texto)
        self._processar_texto(texto)

    # --------------------------------------------------------------- texto
    def _transcrever(self, blocos: List[np.ndarray]) -> str:
        if not blocos:
            return ""
        audio = np.concatenate(blocos)
        try:
            return self.transcritor.transcribe(audio, SAMPLE_RATE)
        except Exception as exc:
            self._emitir("log", texto=f"Falha na transcrição: {exc}")
            return ""

    def _palavras_ativacao(self) -> List[str]:
        return [normalize(p) for p in self.config.wake_words]

    def _contem_palavra_ativacao(self, texto: str) -> bool:
        alvo = normalize(texto)
        return any(p and p in alvo for p in self._palavras_ativacao())

    def _remover_palavra_ativacao(self, texto: str) -> str:
        limpo = texto
        for palavra in self.config.wake_words:
            limpo = re.sub(r"\b%s\b" % re.escape(palavra), " ", limpo, flags=re.IGNORECASE)
        return re.sub(r"\s+", " ", limpo).strip(" ,.!?-")

    # ------------------------------------------------------------ execução
    def _processar_texto(self, texto: str) -> None:
        """Roteia o texto: pendência em aberto ou comando novo."""
        texto = (texto or "").strip()
        if not texto:
            return
        if self.mutado:
            return  # com o mute (Alt+M) nada é capturado nem executado
        with self._lock:
            pendencia = self._pendencia
        if pendencia is not None:
            if pendencia.expirou():
                with self._lock:
                    self._pendencia = None
                self._falar("Desculpe senhor, o tempo da pergunta passou.", anunciar=False)
            elif self._responder_pendencia(pendencia, texto):
                return
        self._executar_comando(texto)

    def _executar_comando(self, texto: str) -> None:
        texto = (texto or "").strip()
        if not texto:
            self._set_estado("ouvindo", "Não ouvi o comando.")
            return
        if self.mutado:
            self._emitir("log", texto="Ignorado: assistente silenciado (Alt+M).")
            return

        self._set_estado("processando", "Jarvis entendendo...")
        self._emitir("log", texto=f"> {texto}")

        comando = llm.parse(texto, self.config, self.ferramentas.catalogo_ia())
        if comando is None:
            self._set_estado("ouvindo", "Não entendi esse comando.")
            self._falar("Não entendi esse comando, senhor. Pode repetir?", anunciar=False)
            return

        nome = comando.get("ferramenta", "")
        argumentos = comando.get("argumentos", {}) or {}
        titulo = self.ferramentas.obter(nome)
        titulo = (titulo or {}).get("titulo", nome)
        self._emitir("log", texto=f"• ferramenta: {nome} {argumentos}")

        anuncio = comando.get("anuncio") or f"Vou usar {titulo}"
        if self.config.get("speak_confirmations", True):
            self._falar(anuncio)

        self._set_estado("executando", f"Jarvis: {titulo}")
        resultado = self.ferramentas.executar(nome, argumentos)

        if resultado.ok:
            fala = resultado.fala or resultado.mensagem
        else:
            fala = f"Desculpe senhor, {resultado.mensagem}"
        self._emitir("resultado", ok=resultado.ok, texto=resultado.mensagem)
        self._falar(fala, anunciar=False)
        self._set_estado("ouvindo", "Jarvis pronto")

    def _falar(self, texto: str, anunciar: bool = True) -> None:
        if not texto:
            return
        if not self.config.get("speak_confirmations", True) and not anunciar:
            self._emitir("log", texto=f"Jarvis: {texto}")
            return

        def _inicio():
            self._set_estado("falando", "Jarvis falando...")

        def _fim():
            self._set_estado("ouvindo", "Jarvis pronto")

        self.falante.speak_async(texto, on_start=_inicio, on_end=_fim)

    # ------------------------------------------------- recados e pendências
    def _ao_receber_mensagem(self, notificacao: Notificacao) -> None:
        """Chegou mensagem: avisa e pergunta o que fazer."""
        self.contexto["notificacao"] = notificacao
        self._emitir("notificacao", dados=notificacao.para_dict())
        self._mostrar_overlay()
        pergunta = (f"Você recebeu uma mensagem no {notificacao.rotulo_servico} "
                    f"de {notificacao.remetente}. "
                    f"Deseja responder agora ou deixar um lembrete?")
        with self._lock:
            self._pendencia = Pendencia("notificacao", {"notificacao": notificacao}, pergunta)
        self._set_estado("processando", "Jarvis tem um recado")
        if self.config.get("avisar_mensagens", True):
            self._falar(pergunta)

    def _responder_pendencia(self, pendencia: Pendencia, texto: str) -> bool:
        """Trata a resposta do usuário a uma pergunta do Jarvis."""
        alvo = normalize(texto)
        resposta = re.sub(r"^(?:sim|nao|claro|ok|beleza|jarvis|,|\s)+", "", alvo).strip()

        if pendencia.tipo == "notificacao":
            notificacao = pendencia.dados.get("notificacao")
            if any(palavra in resposta for palavra in ("responder", "resposta", "responde")):
                with self._lock:
                    self._pendencia = Pendencia(
                        "mensagem", {"notificacao": notificacao},
                        f"O que devo escrever para {notificacao.remetente}?")
                self._falar(f"O que devo escrever para {notificacao.remetente}?")
                return True
            if any(palavra in resposta for palavra in ("lembrete", "lembrar", "depois", "mais tarde")):
                with self._lock:
                    self._pendencia = Pendencia(
                        "horario", {"notificacao": notificacao},
                        "Para quando devo lembrar?")
                self._falar("Para quando devo lembrar, senhor?")
                return True
            if any(palavra in resposta for palavra in ("ler", "leia", "ouvir", "o que", "qual a mensagem")):
                if notificacao is not None and notificacao.texto:
                    self._falar(f"A mensagem diz: {notificacao.texto}", anunciar=False)
                else:
                    self._falar("Não tem texto na mensagem, senhor.", anunciar=False)
                with self._lock:
                    self._pendencia = None
                return True
            if any(palavra in resposta for palavra in ("ignorar", "deixa", "deixar pra depois",
                                                       "nada", "ignora")):
                with self._lock:
                    self._pendencia = None
                self._falar("Entendido, senhor. Deixo quieto.", anunciar=False)
                return True
            return False

        if pendencia.tipo == "mensagem":
            notificacao = pendencia.dados.get("notificacao")
            if notificacao is not None:
                self.contexto["notificacao"] = notificacao
                resultado = self.ferramentas.executar("responder_mensagem", {"texto": texto})
                with self._lock:
                    self._pendencia = None
                fala = (resultado.fala if resultado.ok
                        else f"Desculpe senhor, {resultado.mensagem}")
                self._emitir("resultado", ok=resultado.ok, texto=resultado.mensagem)
                self._falar(fala, anunciar=False)
                return True
            return False

        if pendencia.tipo == "horario":
            momento = parse_quando(texto)
            if momento is None:
                self._falar("Não entendi o horário, senhor. Tente 'daqui 20 minutos'.",
                            anunciar=False)
                return True
            notificacao = pendencia.dados.get("notificacao")
            descricao = "mandar mensagem"
            if notificacao is not None:
                descricao = f"mandar mensagem para {notificacao.remetente}"
            lembrete = self.lembretes.criar(descricao, momento,
                                             origem=notificacao.resumo() if notificacao else "",
                                             canal=notificacao.servico if notificacao else "",
                                             pessoa=notificacao.remetente if notificacao else "")
            with self._lock:
                self._pendencia = None
            self._emitir("lembrete", dados=lembrete.para_dict())
            self._falar(f"Sim senhor, deixei um lembrete {descrever_quando(momento)}: {descricao}.",
                        anunciar=False)
            return True

        return False

    # --------------------------------------------------------- lembretes
    def _loop_lembretes(self) -> None:
        """Fica de olho nos lembretes e avisa quando chega a hora."""
        while not self._parar.is_set():
            try:
                for lembrete in self.lembretes.limpar_vencidos():
                    self._emitir("lembrete", dados=lembrete.para_dict())
                    self._mostrar_overlay()
                    self._falar(f"Senhor, é hora de {lembrete.texto}.", anunciar=False)
                    if lembrete.canal and lembrete.pessoa:
                        self.contexto["notificacao"] = Notificacao(
                            lembrete.canal, lembrete.pessoa, texto=lembrete.texto)
            except Exception as exc:
                self._emitir("log", texto=f"Erro nos lembretes: {exc}")
            self._parar.wait(15)
