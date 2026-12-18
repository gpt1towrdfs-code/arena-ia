"""Interpretação de comandos usando a IA configurada pelo usuário.

Quando existe uma chave de API, o Jarvis manda o texto falado para o modelo de
linguagem junto com a lista de ferramentas disponíveis. O modelo devolve um
JSON com a ferramenta a usar — é isso que deixa o assistente *preciso*.

Se a chave estiver ausente ou a chamada falhar, cai automaticamente para as
regras locais (`assistant.rules`).
"""
import json
import re
from typing import Any, Dict, List, Optional

from . import rules
from .utils import normalize

SYSTEM_PROMPT = """Você é o JARVIS, um assistente de voz que controla o computador do usuário.
Fale SEMPRE em português do Brasil, com o tom do Jarvis: objetivo, educado e um pouco servo ("Sim senhor").

Seu trabalho: transformar o que o usuário FALOU em uma ação usando uma das FERRAMENTAS disponíveis.

Regras:
1. Responda EXCLUSIVAMENTE com um JSON válido, sem texto antes ou depois, sem ```json.
2. Formato: {"ferramenta": "<id>", "argumentos": {...}, "anuncio": "<frase curta que o Jarvis fala ANTES de agir>", "resposta": "<frase que o Jarvis fala DEPOIS de agir>"}
3. Use "anuncio" no presente ("Vou abrir o aplicativo Arena") e "resposta" no futuro/geral ("Sim senhor, estou abrindo o aplicativo Arena.").
4. Se nada fizer sentido, use a ferramenta "responder" com a pergunta do usuário.
5. Preserve o nome do aplicativo/site exatamente como o usuário falou.
6. "anuncio" e "resposta" devem ser curtos (no máximo ~15 palavras)."""

NO_TOOL = {"ferramenta": "nenhuma", "argumentos": {}, "anuncio": "", "resposta": ""}


def build_messages(transcript: str, tools: List[Dict[str, Any]], config) -> List[Dict[str, str]]:
    """Monta as mensagens do chat com as ferramentas disponíveis."""
    tool_text = json.dumps(tools, ensure_ascii=False, indent=2)
    user = f"O usuário falou: \"{transcript}\"\n\nFerramentas disponíveis:\n{tool_text}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Pega o primeiro objeto JSON de uma resposta possivelmente bagunçada."""
    if not text:
        return None
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"```\s*$", "", text).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except ValueError:
            return None
    return None


def chat(messages: List[Dict[str, str]], config, temperature: float = 0.2,
         max_tokens: int = 300, json_mode: bool = False) -> Optional[str]:
    """Chama a API de chat (formato compatível com OpenAI)."""
    if not config.has_ai:
        return None
    try:
        import requests
    except ImportError:
        return None

    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(config.chat_url, headers=headers, json=payload, timeout=45)
        if resp.status_code >= 400:
            return None
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            return None
        return (choices[0].get("message") or {}).get("content")
    except Exception:
        return None


def parse(transcript: str, config, tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Interpreta o comando com a IA (preferencial) ou com as regras (reserva)."""
    if config.has_ai and config.get("use_ai_for_commands", True):
        content = chat(build_messages(transcript, tools, config), config, json_mode=True)
        parsed = _extract_json(content or "")
        if parsed:
            nome = str(parsed.get("ferramenta") or "").strip()
            argumentos = parsed.get("argumentos") or parsed.get("args") or {}
            if not isinstance(argumentos, dict):
                argumentos = {"valor": argumentos}
            if nome and nome not in ("nenhuma", "none", "null"):
                return {
                    "ferramenta": nome,
                    "argumentos": argumentos,
                    "anuncio": str(parsed.get("anuncio") or "").strip(),
                    "resposta": str(parsed.get("resposta") or "").strip(),
                    "confianca": 0.95,
                    "origem": "ia",
                }
            if nome in ("nenhuma", "none", "null") and parsed.get("resposta"):
                return {
                    "ferramenta": "responder",
                    "argumentos": {"pergunta": transcript},
                    "anuncio": "",
                    "resposta": str(parsed.get("resposta")).strip(),
                    "confianca": 0.7,
                    "origem": "ia",
                }
    # Reserva: regras locais (sem chave ou com falha da IA).
    return rules.parse(transcript, config)


def answer(question: str, config) -> Optional[str]:
    """Resposta curta de conversa (usado pela ferramenta 'responder')."""
    if not config.has_ai:
        return None
    messages = [
        {"role": "system", "content": "Você é o JARVIS. Responda em português do Brasil, "
                                       "de forma curta e direta (máximo 3 frases)."},
        {"role": "user", "content": question},
    ]
    return chat(messages, config, temperature=0.4, max_tokens=250)


def summarize_tool(tool_name: str, tool_info: Dict[str, Any]) -> str:
    """Nome legível da ferramenta (para o log e para o indicador)."""
    return tool_info.get("titulo") or tool_name
