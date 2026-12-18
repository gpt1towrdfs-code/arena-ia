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


class ErroIA(Exception):
    """Erro de comunicação com a API de IA, com mensagem em português."""

    def __init__(self, mensagem: str, status: int = 0, detalhe: str = ""):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status
        self.detalhe = detalhe


def _extrair_erro(resp) -> str:
    """Pega a mensagem de erro que a API devolveu (em português, se possível)."""
    try:
        corpo = resp.json()
    except Exception:
        return (resp.text or "")[:300]
    if isinstance(corpo, dict):
        erro = corpo.get("error")
        if isinstance(erro, dict):
            return str(erro.get("message") or erro.get("detail") or corpo)[:300]
        if isinstance(erro, str):
            return erro[:300]
        if corpo.get("detail"):
            return str(corpo["detail"])[:300]
        return str(corpo)[:300]
    return str(corpo)[:300]


def _traduzir_erro(status: int, detalhe: str, config) -> str:
    """Traduz o erro da API em algo que o usuário entenda."""
    detalhe = (detalhe or "").lower()
    if status in (401, 403):
        from .config import chave_parece_incompleta
        if chave_parece_incompleta(config.api_key, config.provider):
            from .config import TAMANHO_ESPERADO
            esperado = TAMANHO_ESPERADO.get(config.provider, 0)
            return ("A chave parece estar INCOMPLETA.\n\n"
                    f"Você colou {len(config.api_key)} caracteres, mas uma chave "
                    f"do {config.provider_info['label']} tem {esperado}.\n\n"
                    "Isso acontece quando a chave é copiada pela metade ou quando "
                    "a página de origem mostra só o começo dela.\n\n"
                    "Copie a chave inteira em " + config.provider_info["hint"])
        if "invalid api key" in detalhe or "invalid_api_key" in detalhe \
                or "unauthorized" in detalhe or "incorrect api key" in detalhe:
            return ("A chave de API foi recusada pelo provedor "
                    f"({config.provider_info['label']}).\n\n"
                    "Ela pode estar incompleta, expirada ou revogada.\n"
                    "Copie de novo em " + config.provider_info["hint"])
        return (f"Sem permissão para usar a chave ({config.provider_info['label']}).\n\n"
                "Verifique se a chave tem crédito e se o modelo "
                f"'{config.model}' está liberado na sua conta.")
    if status == 404:
        reserva = config.provider_info.get("model_reserva") or ""
        if reserva:
            return (f"O modelo '{config.model}' não existe mais em "
                    f"{config.provider_info['label']}.\n\n"
                    "Ele foi descontinuado pelo provedor. Troque o modelo na aba "
                    f"Inteligência para '{reserva}' (ou clique em "
                    "'Listar modelos' para ver todos).")
        return (f"O modelo '{config.model}' não existe em "
                f"{config.provider_info['label']}.\n\n"
                "Troque o modelo na aba Inteligência (ou clique em "
                "'Listar modelos' para ver todos).")
    if status == 429:
        return ("Limite de uso atingido (429).\n\n"
                "A conta estourou o limite de requisições por minuto "
                "ou ficou sem crédito.")
    if status >= 500:
        return (f"O provedor {config.provider_info['label']} está com erro "
                f"({status}). Tente de novo em instantes.")
    if status:
        return f"Erro {status} da API: {detalhe[:200]}"
    return detalhe[:300] or "Não consegui falar com a API."


def listar_modelos(config) -> tuple:
    """Pergunta ao provedor quais modelos ele serve. Devolve (lista, erro).

    Serve para: (1) confirmar que a chave funciona, (2) mostrar os modelos
    que o provedor realmente tem hoje — evitando o erro 404 "modelo não
    existe", que acontece quando o app usa um modelo descontinuado.
    """
    if not config.has_ai:
        return [], "Nenhuma chave de API informada."
    try:
        import requests
    except ImportError:
        return [], "A biblioteca 'requests' não está instalada."
    headers = {"Authorization": f"Bearer {config.api_key}"}
    url = f"{config.base_url}/models"
    try:
        resp = requests.get(url, headers=headers, timeout=30)
    except Exception as exc:
        return [], f"Não consegui conectar em {url}.\n\nDetalhe: {exc}"
    if resp.status_code >= 400:
        return [], _traduzir_erro(resp.status_code, _extrair_erro(resp), config)
    try:
        dados = resp.json()
    except Exception:
        return [], "A API respondeu, mas não com JSON válido."
    itens = dados.get("data") if isinstance(dados, dict) else None
    if not isinstance(itens, list):
        return [], "A API não devolveu a lista de modelos."
    modelos = []
    for item in itens:
        if isinstance(item, dict) and item.get("id"):
            modelos.append(str(item["id"]))
    modelos.sort()
    return modelos, ""


def testar_conexao(config) -> tuple:
    """Testa a chave de API e devolve (ok, mensagem).

    A mensagem explica exatamente o que está errado, em vez de falhar calado.
    """
    if not config.has_ai:
        return False, ("Nenhuma chave de API informada.\n\n"
                       "Cole a chave na aba Inteligência e clique em Salvar.")
    try:
        import requests
    except ImportError:
        return False, "A biblioteca 'requests' não está instalada."

    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.model,
        "messages": [{"role": "user", "content": "Responda apenas com a palavra OK."}],
        "max_tokens": 10,
    }
    try:
        resp = requests.post(config.chat_url, headers=headers, json=payload, timeout=30)
    except Exception as exc:
        return False, (f"Não consegui conectar em {config.base_url}.\n\n"
                       f"Detalhe: {exc}\n\n"
                       "Verifique a internet, a URL base e o proxy/firewall.")
    if resp.status_code >= 400:
        return False, _traduzir_erro(resp.status_code, _extrair_erro(resp), config)
    try:
        data = resp.json()
    except Exception:
        return False, "A API respondeu, mas não com JSON válido."
    if not (data.get("choices") or []):
        return False, "A API respondeu sem nenhum resultado."
    return True, (f"Conexão OK!\n\nProvedor: {config.provider_info['label']}\n"
                  f"Modelo: {config.model}")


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
