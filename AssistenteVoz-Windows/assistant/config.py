"""Configuração persistente do Assistente de Voz.

Tudo fica em `%APPDATA%\\AssistenteVoz\\config.json` (fora do repositório),
para que a chave de API nunca vá para o Git. Também é possível informar a
chave pela variável de ambiente `ASSISTENTEVOZ_API_KEY`.
"""
import json
import os
import threading
from typing import Any, Dict, Optional

APP_DIR_NAME = "AssistenteVoz"

# Presets de provedores de IA (formato compatível com a API OpenAI).
PROVIDERS: Dict[str, Dict[str, str]] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "whisper_model": "whisper-1",
        "tts_model": "gpt-4o-mini-tts",
        "hint": "https://platform.openai.com/api-keys",
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        # llama-3.3-70b-versatile foi descontinuado pelo Groq em 16/08/2026
        # (agora responde 404 "model_not_found"). O padrao do Groq hoje e o
        # gpt-oss-120b, com o 20b como reserva.
        "model": "openai/gpt-oss-120b",
        "model_reserva": "openai/gpt-oss-20b",
        "whisper_model": "whisper-large-v3-turbo",
        "tts_model": "",
        "hint": "https://console.groq.com/keys",
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "whisper_model": "",
        "tts_model": "",
        "hint": "https://openrouter.ai/keys",
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.0-flash",
        "whisper_model": "",
        "tts_model": "",
        "hint": "https://aistudio.google.com/app/apikey",
    },
    "custom": {
        "label": "Personalizado (compatível com OpenAI)",
        "base_url": "",
        "model": "",
        "whisper_model": "",
        "tts_model": "",
        "hint": "Informe a URL base e o modelo",
    },
}

# Vozes conhecidas do Edge TTS (as mais Jarvis-like vêm primeiro).
EDGE_VOICES = [
    ("pt-BR-AntonioNeural", "Jarvis (pt-BR, masculino)"),
    ("en-GB-RyanNeural", "Jarvis (en-GB, o clássico)"),
    ("en-US-AndrewNeural", "Andrew (en-US, masculino)"),
    ("en-US-GuyNeural", "Guy (en-US, masculino)"),
    ("pt-BR-ThalitaNeural", "Thalita (pt-BR, feminino)"),
    ("pt-PT-DuarteNeural", "Duarte (pt-PT, masculino)"),
    ("es-ES-XimenaNeural", "Ximena (es-ES, feminino)"),
    ("en-GB-ThomasNeural", "Thomas (en-GB, masculino)"),
]

DEFAULTS: Dict[str, Any] = {
    # --- Inteligência artificial ---
    "api_key": "",
    "provider": "openai",
    "base_url": "",            # vazio = usa a URL do provedor
    "model": "",               # vazio = usa o modelo do provedor
    "whisper_model": "",       # vazio = usa o modelo do provedor
    "use_ai_for_commands": True,
    # --- Voz ---
    "stt_backend": "auto",     # auto | whisper | google | vosk
    "tts_backend": "auto",     # auto | edge | openai | sapi
    "voice": "pt-BR-AntonioNeural",
    "language": "pt-BR",
    "speak_confirmations": True,
    # --- Comportamento ---
    "wake_word": "jarvis",
    "continuous_listening": True,
    "hotkey": "ctrl+alt+j",
    "silence_timeout": 1.4,    # segundos de silêncio para encerrar o comando
    "max_command_seconds": 12,
    "show_overlay": True,
    "overlay_mode": "ao_ativar",   # sempre | ao_ativar (só quando você chama o Jarvis)
    "overlay_hide_seconds": 8,     # quanto tempo o pop-up fica na tela depois de responder
    "allow_system_commands": False,   # executa comandos do sistema pela voz
    "audiobridge_to_phone": False,     # manda a voz do assistente para o celular
    # --- Contas / contatos ---
    "accounts": [],               # contas do próprio usuário (gmail, whatsapp...)
    "contacts": {},               # contatos: nome -> {servico, identificador}
    # --- Monitor de mensagens ---
    "monitor_inbox": True,        # lê %APPDATA%\AssistenteVoz\inbox\*.json
    "monitor_webhook": True,      # aceita POST em http://127.0.0.1:8765/notificar
    "monitor_interval": 30,       # segundos entre as checagens
    "avisar_mensagens": True,     # falar em voz alta quando chega recado
    # --- Lembretes ---
    "reminders": [],
    # --- Atalhos (nome -> alvo) ---
    "apps": {
        "arena": "arena",
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "github": "https://github.com",
        "spotify": "spotify",
        "chrome": "chrome",
        "notepad": "notepad",
        "calculator": "calc",
        "explorer": "explorer",
        "terminal": "terminal",
    },
    # Atalhos de voz com ação: nome -> {tipo, alvo}
    "atalhos": {},
}


def config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_DIR_NAME)


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


# Prefixos das chaves de cada provedor -> detecção automática na interface.
PREFIXOS_PROVEDOR: Dict[str, str] = {
    "gsk_": "groq",            # Groq
    "sk-or-": "openrouter",    # OpenRouter
    "aiza": "gemini",          # Google Gemini
    "sk-": "openai",           # OpenAI
    "sk-proj-": "openai",      # OpenAI (projetos)
    "hf_": "custom",           # Hugging Face
}


def detectar_provedor(chave: str) -> Optional[str]:
    """Descobre o provedor pelo prefixo da chave.

    'gsk_...' -> Groq, 'sk-or-...' -> OpenRouter, 'AIza...' -> Gemini,
    'sk-...' -> OpenAI. Devolve None quando não dá para adivinhar.
    """
    chave = (chave or "").strip().lower()
    if not chave:
        return None
    for prefixo, provedor in sorted(PREFIXOS_PROVEDOR.items(), key=lambda i: -len(i[0])):
        if chave.startswith(prefixo):
            return provedor
    return None


# Tamanho típico das chaves de cada provedor (serve para detectar chave
# copiada pela metade — um erro muito comum ao colar de uma página da web).
TAMANHO_ESPERADO: Dict[str, int] = {
    "groq": 52,        # gsk_ + 48 caracteres
    "openai": 51,     # sk-... (ou sk-proj-...)
    "openrouter": 73,  # sk-or-v1- + 64 caracteres
    "gemini": 39,      # AIza + 35 caracteres
}


def chave_parece_incompleta(chave: str, provedor: str) -> bool:
    """True quando a chave é curta demais para ser do provedor indicado.

    Exemplo real: uma chave do Groq copiada pela metade (36 caracteres em vez
    de 52) é recusada pelo servidor sem explicar por quê.
    """
    chave = (chave or "").strip()
    esperado = TAMANHO_ESPERADO.get(provedor or "", 0)
    if not esperado or len(chave) >= esperado:
        return False
    # Só accuse se a chave for pelo menos metade do tamanho normal.
    return len(chave) * 2 >= esperado


class Config:
    """Preferências do assistente, com carregamento/salvamento atômico."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or config_path()
        self._lock = threading.RLock()
        self._data: Dict[str, Any] = {}
        self.load()

    # ------------------------------------------------------------------ I/O
    def load(self) -> "Config":
        with self._lock:
            data = dict(DEFAULTS)
            try:
                if os.path.isfile(self.path):
                    with open(self.path, "r", encoding="utf-8") as fh:
                        stored = json.load(fh)
                    if isinstance(stored, dict):
                        for key, value in stored.items():
                            if key == "apps" and isinstance(value, dict):
                                merged = dict(DEFAULTS["apps"])
                                merged.update(value)
                                data["apps"] = merged
                            else:
                                data[key] = value
            except (OSError, ValueError):
                # Config corrompido: volta ao padrão sem quebrar o app.
                pass
            self._data = data
        return self

    def save(self) -> bool:
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(self._data, fh, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
                return True
            except OSError:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return False

    # -------------------------------------------------------------- acesso
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value

    def update(self, values: Dict[str, Any]) -> None:
        with self._lock:
            self._data.update(values)

    def as_dict(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._data)

    # ---------------------------------------------------------- conveniências
    @property
    def api_key(self) -> str:
        """Chave da IA (variável de ambiente tem prioridade)."""
        env = os.environ.get("ASSISTENTEVOZ_API_KEY", "").strip()
        return env or str(self.get("api_key") or "").strip()

    @property
    def has_ai(self) -> bool:
        return bool(self.api_key)

    @property
    def provider(self) -> str:
        prov = str(self.get("provider") or "openai")
        return prov if prov in PROVIDERS else "openai"

    @property
    def provider_info(self) -> Dict[str, str]:
        return PROVIDERS[self.provider]

    @property
    def base_url(self) -> str:
        custom = str(self.get("base_url") or "").strip()
        if custom:
            return custom.rstrip("/")
        return self.provider_info["base_url"].rstrip("/")

    @property
    def model(self) -> str:
        return str(self.get("model") or "").strip() or self.provider_info["model"]

    @property
    def whisper_model(self) -> str:
        return str(self.get("whisper_model") or "").strip() or self.provider_info["whisper_model"]

    @property
    def transcribe_url(self) -> str:
        return f"{self.base_url}/audio/transcriptions"

    @property
    def chat_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    @property
    def speech_url(self) -> str:
        return f"{self.base_url}/audio/speech"

    @property
    def voice(self) -> str:
        return str(self.get("voice") or DEFAULTS["voice"])

    @property
    def language(self) -> str:
        return str(self.get("language") or "pt-BR")

    @property
    def wake_word(self) -> str:
        return str(self.get("wake_word") or "jarvis").lower()

    @property
    def wake_words(self):
        """Variações aceitas da palavra de ativação."""
        base = self.wake_word
        variants = {base, base.rstrip("s")}
        stripped = base.replace("á", "a").replace("â", "a").replace("é", "e")
        variants.add(stripped)
        variants.add(stripped.rstrip("s"))
        return tuple(sorted(v for v in variants if v))

    @property
    def hotkey(self) -> str:
        return str(self.get("hotkey") or DEFAULTS["hotkey"])

    def set_app(self, nome: str, alvo: str) -> None:
        with self._lock:
            apps = dict(self._data.get("apps") or {})
            apps[nome.strip().lower()] = alvo.strip()
            self._data["apps"] = apps

    def remove_app(self, nome: str) -> None:
        with self._lock:
            apps = dict(self._data.get("apps") or {})
            apps.pop(nome.strip().lower(), None)
            self._data["apps"] = apps

    def app_target(self, nome: str) -> str:
        apps = self.get("apps") or {}
        return str(apps.get(str(nome).strip().lower(), "") or "")

    # ------------------------------------------------------------ atalhos
    def atalhos(self) -> Dict[str, Any]:
        atalhos = self.get("atalhos") or {}
        return {str(k): v for k, v in atalhos.items() if isinstance(v, dict)}

    def set_atalho(self, nome: str, tipo: str, alvo: str) -> None:
        """Cadastra um atalho de voz: nome falado -> ação."""
        with self._lock:
            atalhos = dict(self._data.get("atalhos") or {})
            atalhos[str(nome).strip().lower()] = {
                "tipo": (tipo or "abrir_app").strip(),
                "alvo": (alvo or "").strip(),
            }
            self._data["atalhos"] = atalhos

    def remover_atalho(self, nome: str) -> None:
        with self._lock:
            atalhos = dict(self._data.get("atalhos") or {})
            atalhos.pop(str(nome).strip().lower(), None)
            self._data["atalhos"] = atalhos

    def atalho(self, nome: str) -> Optional[Dict[str, str]]:
        return self.atalhos().get(str(nome).strip().lower())
