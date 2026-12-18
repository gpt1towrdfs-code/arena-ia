"""Ciclo de vida do Jarvis (motor do assistente de voz).

Fluxo completo:

    microfone -> VAD -> palavra de ativação ("Jarvis")
        -> transcrição do comando
        -> interpretação (IA com chave de API ou regras locais)
        -> execução da ferramenta
        -> fala da confirmação com a voz do Jarvis

A thread do assistente nunca mexe na interface: tudo é publicado numa fila
(`eventos`) que a thread da UI lê periodicamente.
"""
import queue
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from . import llm, rules
from .config import Config
from .mic import FRAME_MS, SAMPLE_RATE, Microfone, VoiceActivity
from .stt import Transcriber
from .tools import ToolRegistry, ToolResult
from .tts import Speaker
from .utils import normalize, strip_accents

# Janela mínima de áudio para tentar detectar a palavra de ativação (segundos)
JANELA_MIN_SEG = 1.6
# Tempo máximo de áudio acumulado antes de transcrever (evita perder o comando)
JANELA_MAX_SEG = 4.5
# Silêncio que encerra o comando em andamento
SILENCIO_COMANDO = 1.2


class Assistente:
    """O Jarvis propriamente dito."""

    def __init__(self, config: Config, logger: Optional[Callable[[str], None]] = None):
        self.config = config
        self.log = logger or (lambda msg: None)
        self.eventos: "queue.Queue[Dict[str, Any]]" = queue.Queue()

        self.transcritor = Transcriber(config)
        self.falante = Speaker(config)
        self.ferramentas = ToolRegistry(config, speaker=self.falante, logger=self.log)
        self.mic = Microfone()
        self.vad = VoiceActivity()

        self._thread: Optional[threading.Thread] = None
        self._parar = threading.Event()
        self._ouvindo = threading.Event()
        self._estado = "idle"
        self._ultimo_texto = ""
        self._audiobridge = None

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
        self._set_estado("ouvindo", "Jarvis pronto")
        self._emitir("log", texto=f"Escuta contínua ligada (STT: {self.transcritor.active_name}).")
        self._iniciar_audiobridge()
        return True

    def parar(self) -> None:
        """Desliga a escuta contínua."""
        self._parar.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3)
        self._thread = None
        self.mic.fechar()
        self._pararar_audiobridge()
        self._set_estado("idle", "Assistente parado")

    def ouvir_agora(self) -> bool:
        """Modo push-to-talk (hotkey global): grava e executa na hora."""
        if self._thread is not None and self._thread.is_alive():
            self._ouvindo.set()
            return True
        # Sem loop contínuo: grava em uma thread solta.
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
            if self._ouvindo.is_set():
                # Hotkey: grava o comando e processa.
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
                # Silêncio: se estávamos ouvindo um comando, finaliza.
                if acordado and buffer:
                    duracao = len(buffer) * FRAME_MS / 1000.0
                    if duracao > 0.35:
                        self._processar_texto(self._transcrever(buffer))
                        buffer = []
                        acordado = False
                    else:
                        buffer = []
                elif buffer and (time.monotonic() - inicio_janela) > 1.0:
                    # Fim de uma janela de fala sem palavra de ativação.
                    texto = self._transcrever(buffer)
                    buffer = []
                    if texto:
                        self._emitir("texto", texto=texto)
                        if self._contem_palavra_ativacao(texto):
                            self._set_estado("processando", "Jarvis ouvindo...")
                            self._executar_comando(self._remover_palavra_ativacao(texto))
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
                    # buffer muito antigo sem texto: mantém só o final
                    buffer = buffer[-max(1, int(0.6 * 1000 / FRAME_MS)):]
                    continue
                self._emitir("texto", texto=texto)
                if self._contem_palavra_ativacao(texto):
                    resto = self._remover_palavra_ativacao(texto)
                    if resto:
                        self._set_estado("processando", "Jarvis entendendo...")
                        self._executar_comando(resto)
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
        self._executar_comando(texto)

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
    def _executar_comando(self, texto: str) -> None:
        texto = (texto or "").strip()
        if not texto:
            self._set_estado("ouvindo", "Não ouvi o comando.")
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
