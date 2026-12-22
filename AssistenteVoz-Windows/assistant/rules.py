"""Interpretador de comandos por regras — funciona sem chave de API.

É o "cérebro de emergência" do Jarvis: quando não há chave de IA configurada
(ou quando a IA falha), os comandos ainda são entendidos por padrões de
linguagem. Com a chave de IA ligada, o módulo `llm.py` assume (e é bem mais
preciso) — estas regras continuam sendo o plano B.
"""
import re
from typing import Any, Dict, Optional

from .utils import normalize, strip_fillers, tokenize

VERBO_ABRIR = (
    r"abrir|abre|abra|aberta|abrindo|iniciar|inicia|iniciando|executar|executa|executando|"
    r"rodar|roda|rodando|lancar|lanca|lancando|launch|acessar|acessa|acessando|"
    r"entrar|entra|entrando|ir|vai|vou"
)

# verbos + preposições removidos do início do comando
RE_PREFIXO = re.compile(
    r"^(?:por favor\s+|pois e\s+|entao\s+|e ai\s+|entao por favor\s+|"
    r"(?:(?:vou|va|quer|queria|pode|posso)\s+)?"
    r"(?:" + VERBO_ABRIR + r")\s+"
    r"(?:o\s+|a\s+|os\s+|as\s+|um\s+|uma\s+|meu\s+|minha\s+|o app\s+|o programa\s+)?)+",
    re.IGNORECASE,
)

RE_SITE = re.compile(
    r"(?:abrir|acessa|acessar|vai|vou|entra|entrar|ir para)\s+(?:o\s+|a\s+)?(?:site|pagina|link)\s+(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_TIMER = re.compile(
    r"(?P<acao>crear|cria|criar|fazer|colocar|programar|definir)\s+(?:um\s+|uma\s+)?"
    r"(?P<tipo>timer|alarme|despertador|contador)\s*(?:de|para|pra|por)?\s*"
    r"(?P<valor>\d+)\s*(?P<unidade>minutos?|min|hora|horas|h|segundos?|s)\b",
    re.IGNORECASE,
)

RE_TIMER_SIMPLES = re.compile(
    r"(?P<valor>\d+)\s*(?P<unidade>minutos?|min|hora|horas|h|segundos?|s)\s*"
    r"(?:de\s+)?(?:timer|alarme|despertador|contador)",
    re.IGNORECASE,
)

RE_TIMER_DEPOIS = re.compile(
    r"(?:timer|alarme|despertador|contador)\s*(?:de|pra|para|por)?\s*"
    r"(?P<valor>\d+)\s*(?P<unidade>minutos?|min|hora|horas|h|segundos?|s)\b",
    re.IGNORECASE,
)

RE_VOLUME = re.compile(
    r"(?P<acao>aumentar|aumenta|subir|sobe|diminuir|diminui|baixar|baixa|"
    r"abaixar|abaixa|silenciar|silencia|mutar|muta)\s+(?:o\s+)?(?:o\s+)?volume",
    re.IGNORECASE,
)

RE_MEDIA = re.compile(
    r"(?P<acao>pausar|pausa|tocar|toca|continuar|prosseguir|proxima|proximo|"
    r"anterior|voltar|advance|avancar)\b(?P<resto>.*)",
    re.IGNORECASE,
)

RE_SCREENSHOT = re.compile(
    r"(?:captur(?:ar|a|o)|tir(?:ar|ou)\s+(?:uma\s+)?foto|print|screenshot|"
    r"print\s*screen|tela)\s*(?:de\s+)?(?:a\s+)?(?:tela)?",
    re.IGNORECASE,
)

RE_FECHAR = re.compile(
    r"(?:fechar|fecha|encerrar|encerra|matar|mata|sair do|fechar o)\s+(?:o\s+|a\s+)?(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_PASTA = re.compile(
    r"(?:abrir|abre|vai|vou)\s+(?:a\s+)?(?:pasta|director|dir)\s+(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_CLICAR = re.compile(
    r"(?:clicar|clica|clique|pressionar|pressiona|selecionar|seleciona)\s+"
    r"(?:(?:direit[oa]|bot[aã]o\s+direit[oa])\s+)?"
    r"(?:em|no|na|nos|nas)\s+(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_CLICAR_DUPLO = re.compile(
    r"(?:duplo\s+clique|dois\s+cliques|double\s*click)\s+(?:em|no|na)\s+(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_DIGITAR = re.compile(
    r"(?:digitar|digita|escrever|escreva|teclar|tecla)\s+(?P<texto>.+)",
    re.IGNORECASE,
)

RE_LEMBRETE = re.compile(
    r"(?:me\s+lembra|me\s+lembre|lembrete(?:\s+de)?|cria(?:r)?\s+(?:um\s+)?lembrete|"
    r"anota(?:r)?|avisar\s+me)\s*(?P<resto>.*)",
    re.IGNORECASE,
)

RE_CONVERSA = re.compile(
    r"(?:manda(?:r)?|envia(?:r)?|responde(?:r)?|escreve(?:r)?|fala(?:r)?\s+com|"
    r"conversa(?:r)?\s+com|chama(?:r)?)\s+"
    r"(?:uma\s+mensagem\s+|mensagem\s+|uma\s+)?(?:pra|para|com|ao|a|o)\s+(?P<pessoa>.+)",
    re.IGNORECASE,
)

RE_LISTAR = re.compile(
    r"(?:quais\s+(?:sao\s+)?(?:(?:os|meus|os\s+meus)\s+)?lembretes|listar\s+lembretes|"
    r"tenho\s+algum\s+lembrete)",
    re.IGNORECASE,
)

RE_CONFIGURACOES = re.compile(
    r"(?:abrir|abre|mostrar|me\s+mostra)\s+(?:as\s+)?(?:configura[cç][oõ]es|settings|"
    r"ajustes|painel\s+de\s+controle)",
    re.IGNORECASE,
)

RE_ATUALIZAR_INDICE = re.compile(
    r"(?:atualizar|atualize|reindexar|reindexe)\s+(?:o\s+)?(?:[ií]ndice(?:\s+de\s+programas)?)",
    re.IGNORECASE,
)

RE_TRANSCRITAR = re.compile(
    r"(?:transcrever|transcreve|ler\s+a\s+tela|leia\s+a\s+tela|texto\s+da\s+tela)",
    re.IGNORECASE,
)

RE_EXTRAIR = re.compile(
    r"(?:extrair|extraia|descompactar|descompacta)\s*(?:tudo|os\s+arquivos|arquivos|o\s+arquivo|"
    r"a\s+pasta)?",
    re.IGNORECASE,
)

RE_CRIAR_ATALHO = re.compile(
    r"(?:criar|crie|fazer|faz)\s+(?:um\s+)?atalho\s+(?:para\s+(?:o\s+|a\s+)?(?P<alvo>[^,.]+))?",
    re.IGNORECASE,
)

RE_MOVER_MOUSE = re.compile(
    r"(?:mover|mova|move)\s+(?:o\s+)?mouse\s+(?:para|ate|até)\s+(?P<alvo>.+)",
    re.IGNORECASE,
)

RE_MUTE = re.compile(
    r"(?:silenciar\s+(?:o\s+)?(?:jarvis|assistente)|mudar\s+(?:o\s+)?jarvis|"
    r"desligar\s+(?:o\s+)?(?:jarvis|assistente)|pausar\s+(?:o\s+)?(?:jarvis|assistente)|"
    r"mutar|modo\s+mudo)",
    re.IGNORECASE,
)

#_frase de tempo (usada para separar "daqui 2 horas" do resto do comando)
RE_TEMPO = re.compile(
    r"(?:daqui|em|depois\s+de|dentro\s+de)\s+"
    r"(?:\d+(?:[.,]\d+)?|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|"
    r"onze|doze|meia|meio)\s+"
    r"(?:minutos?|min|horas?|h|dias?|dia|semanas?|semana|segundos?|s)"
    r"|(?:amanh[ãa]|hoje)\s*(?:[àa]s\s*)?(?:\d{1,2}(?::\d{2})?(?:\s*(?:h|:)\s*\d{2})?)?"
    r"|(?:[àa]s)\s*\d{1,2}(?::\d{2})?"
    r"|\d{1,2}\s*(?:h|:)\s*\d{2}",
    re.IGNORECASE,
)

UNIDADES = {"min": 60, "minuto": 60, "minutos": 60, "hora": 3600, "horas": 3600, "h": 3600,
            "segundo": 1, "segundos": 1, "s": 1}

# Sites conhecidos (atalho -> URL)
SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "arena": "https://arena.ai",
    "chatgpt": "https://chat.openai.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "wikipedia": "https://www.wikipedia.org",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "discord": "https://discord.com",
    "notion": "https://www.notion.so",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "google drive": "https://drive.google.com",
    "google calendar": "https://calendar.google.com",
}


def _tidy_target(target: str) -> str:
    """Limpa o alvo: remove artigos, conectivos e pontuação final.

    "aplicativo da lixeira" vira "lixeira" (o resto fica para a busca difusa).
    """
    target = (target or "").strip()
    target = re.sub(r"^(?:o|a|os|as|um|uma|meu|minha)?\s*"
                    r"(?:aplicativo|programa|app|software|jogo|atalho)\s+"
                    r"(?:de|do|da|d[oa]s)\s+", "", target, flags=re.IGNORECASE)
    target = re.sub(r"\s+(?:no|na|nos|nas)\s+.*$", "", target, flags=re.IGNORECASE)
    target = re.sub(r"^(?:o|a|os|as|um|uma|meu|minha)\s+", "", target, flags=re.IGNORECASE)
    return target.strip(" ,.!?\"'")


def _separar_tempo(texto: str):
    """Separa o trecho de tempo do resto.

    'daqui 2 horas de falar com a Maria' -> ('daqui 2 horas', 'falar com a Maria')
    """
    m = RE_TEMPO.search(texto or "")
    if not m:
        return "", (texto or "").strip(" ,.")
    quando = m.group(0).strip()
    resto = (texto[:m.start()] + " " + texto[m.end():]).strip(" ,.")
    return quando, resto


def _site_url(target: str) -> Optional[str]:
    """Se o alvo for um site conhecido ou uma URL, devolve a URL."""
    t = normalize(target)
    if t.startswith(("http://", "https://", "www.")):
        return target if target.lower().startswith("http") else "https://" + target
    if t in SITES:
        return SITES[t]
    for nome, url in SITES.items():
        if t.startswith(nome + " ") or t == nome:
            return url
    return None


def _eh_app_cadastrado(target: str, config) -> bool:
    """True se o usuário cadastrou um atalho com esse nome (ex.: 'arena').

    Atalhos que apontam para um site (URL) contam como site, não como app.
    """
    if config is None:
        return False
    try:
        alvo = config.app_target(target)
    except Exception:
        return False
    if not alvo:
        return False
    return not re.match(r"^(https?://|www\.)", alvo, re.IGNORECASE)


def parse(transcript: str, config=None) -> Optional[Dict[str, Any]]:
    """Interpreta o comando falado.

    Devolve um dicionário {ferramenta, argumentos, anuncio, resposta} ou None
    quando nada foi reconhecido.
    """
    raw = (transcript or "").strip()
    if not raw:
        return None

    # O mute é verificado no texto original: "silenciar o jarvis" contém a
    # palavra de ativação, que seria removida logo abaixo.
    if RE_MUTE.search(raw):
        return {
            "ferramenta": "alternar_mute",
            "argumentos": {},
            "anuncio": "Vou silenciar o assistente",
            "resposta": "Sim senhor, me silenciei. Aperte Alt+M para me chamar de volta.",
            "confianca": 0.9,
            "origem": "regras",
        }

    texto = strip_fillers(raw, extra=(config.wake_words if config else ()))
    texto = re.sub(r"^[\s,.:;-]+|[\s,.:;-]+$", "", texto)
    if not texto:
        return None

    # --- timer / alarme -------------------------------------------------
    for regex in (RE_TIMER, RE_TIMER_SIMPLES, RE_TIMER_DEPOIS):
        m = regex.search(texto)
        if m:
            valor = int(m.group("valor"))
            unidade = m.group("unidade").lower().rstrip("s") if m.groupdict().get("unidade") else "min"
            segundos = valor * UNIDADES.get(unidade, 60)
            return {
                "ferramenta": "criar_timer",
                "argumentos": {"segundos": segundos},
                "anuncio": f"Vou criar um timer de {valor} {m.group('unidade').lower()}",
                "resposta": f"Sim senhor, timer de {valor} {m.group('unidade').lower()} criado.",
                "confianca": 0.9,
                "origem": "regras",
            }

    # --- volume ---------------------------------------------------------
    m = RE_VOLUME.search(texto)
    if m:
        acao = normalize(m.group("acao"))
        if acao in ("silenciar", "silencia", "mutar", "muta"):
            acao_final, fala = "mudo", "Vou silenciar o microfone e o volume"
        elif acao in ("aumentar", "aumenta", "subir", "sobe"):
            acao_final, fala = "aumentar", "Vou aumentar o volume"
        else:
            acao_final, fala = "diminuir", "Vou baixar o volume"
        return {
            "ferramenta": "controle_volume",
            "argumentos": {"acao": acao_final},
            "anuncio": fala,
            "resposta": "Sim senhor, volume ajustado.",
            "confianca": 0.85,
            "origem": "regras",
        }

    # --- mídia (play/pause/próxima) ------------------------------------
    m = RE_MEDIA.search(texto)
    if m:
        acao = normalize(m.group("acao"))
        if acao in ("pausar", "pausa"):
            acao_final, fala = "pause", "Vou pausar a reprodução"
        elif acao in ("tocar", "toca", "continuar", "prosseguir"):
            acao_final, fala = "play", "Vou continuar a reprodução"
        elif acao in ("proxima", "proximo", "avancar", "advance"):
            acao_final, fala = "next", "Vou pular para a próxima"
        else:
            acao_final, fala = "previous", "Vou voltar a faixa anterior"
        return {
            "ferramenta": "controle_media",
            "argumentos": {"acao": acao_final},
            "anuncio": fala,
            "resposta": "Sim senhor.",
            "confianca": 0.8,
            "origem": "regras",
        }

    # --- configurações / índice / OCR / extração ------------------------
    if RE_CONFIGURACOES.search(texto):
        return {
            "ferramenta": "abrir_configuracoes",
            "argumentos": {},
            "anuncio": "Vou abrir as configurações do Windows",
            "resposta": "Sim senhor, abrindo as configurações.",
            "confianca": 0.9,
            "origem": "regras",
        }

    if RE_ATUALIZAR_INDICE.search(texto):
        return {
            "ferramenta": "atualizar_indice",
            "argumentos": {},
            "anuncio": "Vou atualizar o índice de programas",
            "resposta": "Sim senhor, índice atualizado.",
            "confianca": 0.9,
            "origem": "regras",
        }

    if RE_TRANSCRITAR.search(texto):
        return {
            "ferramenta": "transcrever_tela",
            "argumentos": {},
            "anuncio": "Vou ler o texto da tela",
            "resposta": "Sim senhor.",
            "confianca": 0.85,
            "origem": "regras",
        }

    m = RE_EXTRAIR.search(texto)
    if m:
        return {
            "ferramenta": "extrair_arquivos",
            "argumentos": {"todos": "true"},
            "anuncio": "Vou extrair os arquivos compactados",
            "resposta": "Sim senhor.",
            "confianca": 0.8,
            "origem": "regras",
        }

    m = RE_MOVER_MOUSE.search(texto)
    if m:
        alvo = _tidy_target(m.group("alvo"))
        return {
            "ferramenta": "mover_mouse",
            "argumentos": {"alvo": alvo},
            "anuncio": f"Vou mover o mouse até {alvo}",
            "resposta": f"Sim senhor, movi o mouse até {alvo}.",
            "confianca": 0.85,
            "origem": "regras",
        }

    m = RE_CRIAR_ATALHO.search(texto)
    if m:
        alvo = _tidy_target(m.groupdict().get("alvo") or "")
        return {
            "ferramenta": "criar_atalho_windows",
            "argumentos": {"nome": alvo},
            "anuncio": f"Vou criar o atalho{(' de ' + alvo) if alvo else ''}",
            "resposta": "Sim senhor, atalho criado.",
            "confianca": 0.85,
            "origem": "regras",
        }

    # --- captura de tela ------------------------------------------------
    if RE_SCREENSHOT.search(texto) and not RE_PREFIXO.match(texto):
        return {
            "ferramenta": "capturar_tela",
            "argumentos": {},
            "anuncio": "Vou capturar a tela",
            "resposta": "Sim senhor, tela capturada.",
            "confianca": 0.85,
            "origem": "regras",
        }

    # --- pasta ----------------------------------------------------------
    m = RE_PASTA.search(texto)
    if m:
        alvo = _tidy_target(m.group("alvo"))
        return {
            "ferramenta": "abrir_pasta",
            "argumentos": {"caminho": alvo},
            "anuncio": f"Vou abrir a pasta {alvo}",
            "resposta": f"Sim senhor, estou abrindo a pasta {alvo}.",
            "confianca": 0.8,
            "origem": "regras",
        }

    # --- clicar na tela -------------------------------------------------
    m = RE_CLICAR_DUPLO.search(texto)
    if m:
        alvo = _tidy_target(m.group("alvo"))
        return {
            "ferramenta": "clicar_no_elemento",
            "argumentos": {"alvo": alvo, "acao": "duplo_clique"},
            "anuncio": f"Vou dar um duplo clique em {alvo}",
            "resposta": f"Sim senhor, fiz duplo clique em {alvo}.",
            "confianca": 0.9,
            "origem": "regras",
        }

    m = RE_CLICAR.search(texto)
    if m:
        alvo = _tidy_target(m.group("alvo"))
        acao = "clique"
        if re.search(r"clique\s+direito|direito\s+no|bot[aã]o\s+direito", texto, re.IGNORECASE):
            acao = "clique_direito"
        elif re.search(r"triplo", texto, re.IGNORECASE):
            acao = "triplo_clique"
        return {
            "ferramenta": "clicar_no_elemento",
            "argumentos": {"alvo": alvo, "acao": acao},
            "anuncio": f"Vou clicar em {alvo}",
            "resposta": f"Sim senhor, cliquei em {alvo}.",
            "confianca": 0.85,
            "origem": "regras",
        }

    # --- digitar --------------------------------------------------------
    m = RE_DIGITAR.search(texto)
    if m:
        conteudo = m.group("texto").strip()
        return {
            "ferramenta": "digitar_texto",
            "argumentos": {"texto": conteudo, "enter": "false"},
            "anuncio": "Vou digitar isso",
            "resposta": "Sim senhor, digitei.",
            "confianca": 0.8,
            "origem": "regras",
        }

    # --- lista de lembretes (antes do "me lembra") ----------------------
    if RE_LISTAR.search(texto):
        return {
            "ferramenta": "listar_lembretes",
            "argumentos": {},
            "anuncio": "Vou ver seus lembretes",
            "resposta": "Sim senhor.",
            "confianca": 0.8,
            "origem": "regras",
        }

    # --- lembrete -------------------------------------------------------
    m = RE_LEMBRETE.search(texto)
    if m:
        resto = (m.group("resto") or "").strip(" ,.")
        if resto:
            quando_texto, conteudo = _separar_tempo(resto)
            conteudo = re.sub(r"^(?:de|do|da|para|pra|sobre)\s+", "", conteudo, flags=re.IGNORECASE)
            if not conteudo:
                conteudo = "lembrete"
            return {
                "ferramenta": "criar_lembrete",
                "argumentos": {"texto": conteudo, "quando": quando_texto},
                "anuncio": f"Vou criar um lembrete {quando_texto}",
                "resposta": f"Sim senhor, deixei um lembrete {quando_texto}.",
                "confianca": 0.85,
                "origem": "regras",
            }

    # --- conversa com alguém --------------------------------------------
    m = RE_CONVERSA.search(texto)
    if m:
        pessoa = _tidy_target(m.group("pessoa"))
        if pessoa:
            return {
                "ferramenta": "abrir_conversa",
                "argumentos": {"pessoa": pessoa},
                "anuncio": f"Vou abrir a conversa com {pessoa}",
                "resposta": f"Sim senhor, estou abrindo a conversa com {pessoa}.",
                "confianca": 0.8,
                "origem": "regras",
            }

    # --- site -----------------------------------------------------------
    m = RE_SITE.search(texto)
    if m:
        alvo = _tidy_target(m.group("alvo"))
        url = None if _eh_app_cadastrado(alvo, config) else _site_url(alvo)
        if url:
            return {
                "ferramenta": "abrir_site",
                "argumentos": {"url": url, "nome": alvo},
                "anuncio": f"Vou abrir o site {alvo}",
                "resposta": f"Sim senhor, estou abrindo o site {alvo}.",
                "confianca": 0.9,
                "origem": "regras",
            }

    # --- fechar app -----------------------------------------------------
    m = RE_FECHAR.search(texto)
    if m and not RE_PREFIXO.match(texto):
        alvo = _tidy_target(m.group("alvo"))
        return {
            "ferramenta": "encerrar_app",
            "argumentos": {"alvo": alvo},
            "anuncio": f"Vou encerrar {alvo}",
            "resposta": f"Sim senhor, estou fechando {alvo}.",
            "confianca": 0.75,
            "origem": "regras",
        }

    # --- abrir app (padrão) --------------------------------------------
    m = RE_PREFIXO.match(texto)
    if m:
        alvo = _tidy_target(texto[m.end():])
        if not alvo:
            return None
        url = None if _eh_app_cadastrado(alvo, config) else _site_url(alvo)
        if url:
            return {
                "ferramenta": "abrir_site",
                "argumentos": {"url": url, "nome": alvo},
                "anuncio": f"Vou abrir o site {alvo}",
                "resposta": f"Sim senhor, estou abrindo o site {alvo}.",
                "confianca": 0.85,
                "origem": "regras",
            }
        return {
            "ferramenta": "abrir_app",
            "argumentos": {"alvo": alvo},
            "anuncio": f"Vou abrir o aplicativo {alvo}",
            "resposta": f"Sim senhor, estou abrindo o aplicativo {alvo}.",
            "confianca": 0.8,
            "origem": "regras",
        }

    # --- pergunta genérica ----------------------------------------------
    if "?" in texto or re.match(r"^(qual|quais|quem|quando|onde|como|por que|porque|o que|que)\b",
                               normalize(texto)):
        return {
            "ferramenta": "responder",
            "argumentos": {"pergunta": raw},
            "anuncio": "Vou consultar a inteligência artificial",
            "resposta": "Sim senhor.",
            "confianca": 0.6,
            "origem": "regras",
        }

    return None
