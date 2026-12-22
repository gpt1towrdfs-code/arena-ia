"""Utilidades gerais do Assistente de Voz."""
import re
import unicodedata
from typing import Iterable, List, Optional

# Palavras que o usuário costuma dizer e que não muda a intenção.
FILLERS = (
    "por favor", "obrigado", "obrigada", "please", "ok", "okay", "beleza",
    "jarvis", "jarves", "jarvez", "járvis", "ia", "e ai", "eai", "ei",
)

_ACCENTS = {
    "á": "a", "à": "a", "ã": "a", "â": "a", "ä": "a",
    "é": "e", "è": "e", "ẽ": "e", "ê": "e", "ë": "e",
    "í": "i", "ì": "i", "ĩ": "i", "î": "i", "ï": "i",
    "ó": "o", "ò": "o", "õ": "o", "ô": "o", "ö": "o",
    "ú": "u", "ù": "u", "ũ": "u", "û": "u", "ü": "u",
    "ç": "c", "ñ": "n",
}


def strip_accents(text: str) -> str:
    """Remove acentos: 'Ação' -> 'acao'."""
    return "".join(_ACCENTS.get(ch, ch) for ch in text)


def normalize(text: str) -> str:
    """Minúsculas, sem acentos, espaços colapsados."""
    text = strip_accents((text or "").lower())
    text = re.sub(r"[^a-z0-9\s:/?=&.-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_fillers(text: str, extra: Iterable[str] = ()) -> str:
    """Remove cortesias e a palavra de ativação do comando."""
    out = (text or "").strip()
    for word in list(FILLERS) + list(extra):
        out = re.sub(r"\b%s\b" % re.escape(word.strip()), " ", out, flags=re.IGNORECASE)
    out = re.sub(r"[\s,]+", " ", out).strip(" ,.!?")
    return out


def tokenize(text: str) -> List[str]:
    return [t for t in normalize(text).split(" ") if t]


def similarity(a: str, b: str) -> float:
    """Similaridade simples entre dois textos (0..1) por sobreposição de tokens."""
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


def contains_phrase(text: str, phrase: str) -> bool:
    """True se `phrase` aparece como sequência de palavras dentro de `text`."""
    pt = tokenize(phrase)
    tt = tokenize(text)
    if not pt:
        return False
    for i in range(len(tt) - len(pt) + 1):
        if tt[i:i + len(pt)] == pt:
            return True
    return False


def first_match(text: str, options: Iterable[str]) -> Optional[str]:
    """Devolve a primeira opção que aparece como frase no texto."""
    for opt in options:
        if contains_phrase(text, opt):
            return opt
    return None


def human_duration(seconds: float) -> str:
    """'95' -> '1 minuto e 35 segundos'."""
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds} segundo" if seconds == 1 else f"{seconds} segundos"
    minutes, rest = divmod(seconds, 60)
    if minutes < 60 and rest == 0:
        return f"{minutes} minuto" if minutes == 1 else f"{minutes} minutos"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes:02d}min{rest:02d}s"


def truncate(text: str, limit: int = 120) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"
