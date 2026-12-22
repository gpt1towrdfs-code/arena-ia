"""Contas, contatos e links de conversa.

O usuário cadastra as **suas** contas (Gmail, WhatsApp, Instagram, TikTok,
YouTube, Telegram, Discord ou qualquer outra) e os **contatos** (pessoas com
as quem ele fala). A partir disso o Jarvis sabe:

- onde avisar quando chega mensagem (e com que link responder);
- abrir a conversa certa quando o usuário diz "manda mensagem pra minha mãe".
"""
import re
import urllib.parse
from typing import Any, Dict, List, Optional

# Catálogo de serviços conhecidos
SERVICOS: Dict[str, Dict[str, Any]] = {
    "gmail": {
        "label": "Gmail",
        "tipo": "email",
        "identificador": "email",
        "link": "https://mail.google.com/mail/u/0/#compose?to={alvo}&body={texto}",
        "app": "https://mail.google.com",
    },
    "outlook": {
        "label": "Outlook",
        "tipo": "email",
        "identificador": "email",
        "link": "https://outlook.live.com/mail/0/inbox?compose?to={alvo}",
        "app": "https://outlook.live.com",
    },
    "whatsapp": {
        "label": "WhatsApp",
        "tipo": "telefone",
        "identificador": "telefone",
        "link": "https://wa.me/{alvo}?text={texto}",
        "app": "https://web.whatsapp.com",
    },
    "instagram": {
        "label": "Instagram",
        "tipo": "usuario",
        "identificador": "usuario",
        "link": "https://ig.me/m/{alvo}",
        "app": "https://instagram.com",
    },
    "tiktok": {
        "label": "TikTok",
        "tipo": "usuario",
        "identificador": "usuario",
        "link": "https://www.tiktok.com/messages",
        "app": "https://www.tiktok.com",
    },
    "youtube": {
        "label": "YouTube",
        "tipo": "canal",
        "identificador": "email ou canal",
        "link": "https://www.youtube.com/@{alvo}",
        "app": "https://www.youtube.com",
    },
    "telegram": {
        "label": "Telegram",
        "tipo": "usuario",
        "identificador": "usuario",
        "link": "https://t.me/{alvo}",
        "app": "https://web.telegram.org",
    },
    "discord": {
        "label": "Discord",
        "tipo": "usuario",
        "identificador": "usuario",
        "link": "https://discord.com/channels/@me",
        "app": "https://discord.com/app",
    },
    "facebook": {
        "label": "Facebook",
        "tipo": "usuario",
        "identificador": "usuario",
        "link": "https://m.facebook.com/{alvo}",
        "app": "https://facebook.com",
    },
}

# Serviços que não conhecemos também podem ser cadastrados (tipo "outro")
SERVICO_OUTRO = {
    "label": "Outro",
    "tipo": "usuario",
    "identificador": "identificador",
    "link": "",
    "app": "",
}


def servicos_disponiveis() -> List[Dict[str, str]]:
    """Lista para a interface: [{id, label, tipo, identificador}]."""
    return [
        {"id": chave, "label": dados["label"], "tipo": dados["tipo"],
         "identificador": dados["identificador"]}
        for chave, dados in SERVICOS.items()
    ]


def info_servico(servico: str) -> Dict[str, Any]:
    return SERVICOS.get((servico or "").strip().lower(), SERVICO_OUTRO)


def link_conversa(servico: str, alvo: str, texto: str = "") -> str:
    """Monta o link que abre a conversa com a pessoa (já com a mensagem)."""
    dados = info_servico(servico)
    alvo = (alvo or "").strip()
    if not alvo:
        return dados.get("app") or ""
    if dados.get("tipo") == "telefone":
        alvo = so_numeros(alvo) or alvo
    if dados.get("link"):
        return dados["link"].format(alvo=urllib.parse.quote(alvo),
                                    texto=urllib.parse.quote(texto or ""))
    return dados.get("app") or ""


def so_numeros(valor: str) -> str:
    """'+55 (11) 99999-8888' -> '5511999998888' (para wa.me)."""
    return re.sub(r"\D", "", valor or "")


# --------------------------------------------------------------------------
# Contas (as contas do próprio usuário) e contatos (pessoas)
# --------------------------------------------------------------------------
class RegistroContas:
    """Guarda as contas e os contatos cadastrados pelo usuário."""

    def __init__(self, config):
        self.config = config

    # -------------------------------------------------------------- contas
    def contas(self) -> List[Dict[str, Any]]:
        contas = self.config.get("accounts") or []
        return [c for c in contas if isinstance(c, dict)]

    def conta(self, servico: str) -> Optional[Dict[str, Any]]:
        alvo = (servico or "").strip().lower()
        for conta in self.contas():
            if str(conta.get("servico", "")).lower() == alvo:
                return conta
        return None

    def cadastrar_conta(self, servico: str, identificador: str, nome: str = "",
                        extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        conta = self.conta(servico) or {"servico": servico}
        conta.update({
            "servico": servico,
            "identificador": identificador.strip(),
            "nome": nome.strip() or info_servico(servico)["label"],
            "extra": extra or conta.get("extra") or {},
        })
        contas = [c for c in self.contas()
                  if str(c.get("servico", "")).lower() != str(servico).lower()]
        contas.append(conta)
        self.config.set("accounts", contas)
        self.config.save()
        return conta

    def remover_conta(self, servico: str) -> None:
        contas = [c for c in self.contas()
                  if str(c.get("servico", "")).lower() != str(servico or "").lower()]
        self.config.set("accounts", contas)
        self.config.save()

    # ------------------------------------------------------------ contatos
    def contatos(self) -> Dict[str, Dict[str, str]]:
        contatos = self.config.get("contacts") or {}
        return {str(k): v for k, v in contatos.items() if isinstance(v, dict)}

    def cadastrar_contato(self, nome: str, servico: str, identificador: str) -> None:
        contatos = self.contatos()
        contatos[nome.strip().lower()] = {
            "servico": (servico or "").strip().lower(),
            "identificador": identificador.strip(),
        }
        self.config.set("contacts", contatos)
        self.config.save()

    def remover_contato(self, nome: str) -> None:
        contatos = self.contatos()
        contatos.pop((nome or "").strip().lower(), None)
        self.config.set("contacts", contatos)
        self.config.save()

    def achar_contato(self, nome: str) -> Optional[Dict[str, str]]:
        """Procura o contato pelo nome (ex.: 'minha mãe', 'pai', 'joao')."""
        if not nome:
            return None
        from .utils import normalize, similarity
        contatos = self.contatos()
        alvo = normalize(nome)
        if alvo in contatos:
            return contatos[alvo]
        melhor = None
        nota = 0.0
        for chave, dados in contatos.items():
            atual = similarity(alvo, chave)
            if atual > nota:
                nota = atual
                melhor = dados
        if melhor and nota >= 0.45:
            return melhor
        return None

    def servicos_registrados(self) -> List[str]:
        return [str(c.get("servico", "")).lower() for c in self.contas()]
