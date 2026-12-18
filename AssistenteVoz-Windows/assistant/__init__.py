"""Assistente de Voz — núcleo do assistente (Janvis).

Módulos:
    config   preferências persistentes (chave de API, voz, apps, hotkey)
    utils    utilitários de texto/normalização
    mic      captura do microfone com detecção de atividade de voz (VAD)
    stt      transcrição de voz -> texto (Whisper via IA, Google, Vosk)
    rules    interpretador de comandos por regras (sem chave de API)
    llm      interpretador de comandos usando a IA (mais preciso)
    tts      voz do Jarvis (Edge TTS / OpenAI TTS / SAPI do Windows)
    tools    ferramentas executáveis ("abrir app", "abrir site"...)
    overlay  pop-up indicador no topo da tela
    core     ciclo de vida: palavra de ativação -> comando -> ferramenta -> fala
"""

__version__ = "5.0.0"
__all__ = ["config", "utils", "mic", "stt", "rules", "llm", "tts", "tools", "overlay",
           "core", "accounts", "reminders", "notify", "vision", "index", "hotkey"]
