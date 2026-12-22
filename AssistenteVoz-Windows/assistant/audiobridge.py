"""Integração opcional com o AudioBridge (envia a voz do Jarvis para o celular).

O AudioBridge-Windows captura o áudio que sai no PC e repassa para o app
Android pelo USB (adb forward). Com esta opção ligada, a voz do Jarvis — que
tocou no PC — também chega no fone de ouvido conectado ao celular, o que
permite usar o assistente enquanto joga.

Se os módulos do AudioBridge não estiverem presentes, o recurso é apenas
desativado (sem quebrar o assistente).
"""
import os
import sys
from typing import Callable, Optional

CANDIDATOS = (
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "audiobridge"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "AudioBridge-Windows"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AudioBridge-Windows"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "..", "AudioBridge-Windows"),
    getattr(sys, "_MEIPASS", ""),
    os.path.join(getattr(sys, "_MEIPASS", ""), "audiobridge"),
)


def _carregar_modulos():
    """Coloca os módulos do AudioBridge no caminho de importação."""
    for pasta in CANDIDATOS:
        if pasta and os.path.isdir(pasta) and os.path.isfile(os.path.join(pasta, "engine.py")):
            if pasta not in sys.path:
                sys.path.insert(0, pasta)
            return pasta
    return None


def iniciar_ponte(log: Optional[Callable[[str], None]] = None) -> Optional[object]:
    """Liga o envio de áudio para o celular. Devolve o engine (ou None)."""
    log = log or (lambda msg: None)
    pasta = _carregar_modulos()
    if pasta is None:
        log("AudioBridge não encontrado — envio para o celular desativado.")
        return None
    try:
        from engine import Engine, find_adb
        from audio_sources import LoopbackSource
    except Exception as exc:
        log(f"Não consegui carregar o AudioBridge: {exc}")
        return None

    def _estado(state, mensagem):
        log(f"AudioBridge: {mensagem}")

    def _stats(sent, kbps):
        pass

    try:
        engine = Engine(lambda: LoopbackSource(), find_adb(pasta), _estado, _stats)
        engine.start()
        log("AudioBridge: conectado, enviando o áudio do PC para o celular.")
        return engine
    except Exception as exc:
        log(f"Falha ao iniciar o AudioBridge: {exc}")
        return None
