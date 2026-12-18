"""Lembretes: "daqui 2 horas, me lembra de mandar mensagem pra Maria".

Guarda os lembretes junto da configuração e tem um interpretador de tempo
em português do Brasil:

    "daqui 10 minutos"   "em 2 horas"     "depois de 30 minutos"
    "amanhã às 9"        "hoje às 14:30"  "às 8 da noite"
    "sexta às 10"        "em 3 dias"
"""
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .utils import normalize

DIAS_SEMANA = {
    "segunda": 0, "seg": 0, "terca": 1, "ter": 1, "quarta": 2, "qua": 2,
    "quinta": 3, "qui": 3, "sexta": 4, "sex": 4, "sabado": 5, "sab": 5,
    "domingo": 6, "dom": 6,
}

NUMEROS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
    "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12,
    "meia": 0.5, "meio": 0.5,
}

PERIODO = {"da manha": 9, "de manha": 9, "a manha": 9,
           "da tarde": 15, "de tarde": 15, "a tarde": 15,
           "da noite": 20, "de noite": 20, "a noite": 20}


def _numero(valor: str) -> Optional[float]:
    valor = (valor or "").strip().lower()
    if valor.isdigit():
        return float(valor)
    if valor in NUMEROS:
        return NUMEROS[valor]
    return None


def _hora_texto(texto: str) -> Optional[int]:
    """'9', '09:30', '9h30', '9 da noite' -> hora."""
    t = normalize(texto)
    m = re.search(r"\b(\d{1,2})\s*(?:h|:)\s*(\d{2})?\b", t)
    if m:
        hora = int(m.group(1))
        minuto = int(m.group(2) or 0)
        if 0 <= hora <= 23 and 0 <= minuto <= 59:
            return hora * 60 + minuto
    m = re.search(r"\b(\d{1,2})\b", t)
    if m:
        hora = int(m.group(1))
        if 0 <= hora <= 23:
            return hora * 60
    return None


def parse_quando(texto: str, agora: Optional[datetime] = None) -> Optional[datetime]:
    """Converte uma frase de tempo em um momento (datetime)."""
    agora = agora or datetime.now()
    t = normalize(texto or "")
    if not t:
        return None

    # "daqui X minutos/horas/dias" | "em X ..." | "depois de X ..."
    m = re.search(r"(?:daqui|em|depois de|dentro de|sobre)\s+(?:mais\s+)?"
                   r"(?P<q>\d+(?:[.,]\d+)?|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|meia|meio)\s+"
                   r"(?P<u>minutos?|min|hora|horas|h|dias?|dia|semanas?|semana|segundos?|s)\b", t)
    if m:
        qtd = _numero(m.group("q"))
        if qtd is not None:
            unidade = m.group("u").lower().rstrip("s")
            if unidade in ("min", "minuto"):
                return agora + timedelta(minutes=qtd)
            if unidade in ("h", "hora"):
                return agora + timedelta(hours=qtd)
            if unidade in ("dia", "dias"):
                return agora + timedelta(days=qtd)
            if unidade in ("semana", "semanas"):
                return agora + timedelta(weeks=qtd)
            if unidade in ("s", "segundo"):
                return agora + timedelta(seconds=qtd)

    # "amanhã às 9" / "amanha de manha"
    if "amanha" in t:
        alvo = agora + timedelta(days=1)
        hora = _hora_texto(t.replace("amanha", " "))
        if hora is None:
            for chave, valor in PERIODO.items():
                if chave in t:
                    hora = valor * 60
                    break
        if hora is not None:
            return alvo.replace(hour=hora // 60, minute=hora % 60, second=0, microsecond=0)
        return alvo.replace(hour=9, minute=0, second=0, microsecond=0)

    # "hoje às 14:30"
    if "hoje" in t:
        hora = _hora_texto(t.replace("hoje", " "))
        if hora is not None:
            return agora.replace(hour=hora // 60, minute=hora % 60, second=0, microsecond=0)
        return None

    # "às 8 da noite" / "as 8"
    if re.search(r"\b(ao?s|as)\s", t):
        hora = _hora_texto(t)
        if hora is not None:
            for chave, valor in PERIODO.items():
                if chave in t:
                    hora = valor * 60
                    break
            return agora.replace(hour=hora // 60, minute=hora % 60, second=0, microsecond=0)

    # "sexta às 10" / "na sexta"
    for nome, indice in DIAS_SEMANA.items():
        if re.search(rf"\b{nome}\b", t):
            dias = (indice - agora.weekday()) % 7
            if dias == 0:
                dias = 7
            alvo = agora + timedelta(days=dias)
            hora = _hora_texto(t)
            if hora is not None:
                for chave, valor in PERIODO.items():
                    if chave in t:
                        hora = valor * 60
                        break
                return alvo.replace(hour=hora // 60, minute=hora % 60, second=0, microsecond=0)
            return alvo.replace(hour=9, minute=0, second=0, microsecond=0)

    # "15:30" / "15h30"
    m = re.search(r"\b(\d{1,2})\s*(?:h|:)\s*(\d{2})\b", t)
    if m:
        hora, minuto = int(m.group(1)), int(m.group(2))
        if 0 <= hora <= 23 and 0 <= minuto <= 59:
            alvo = agora.replace(hour=hora, minute=minuto, second=0, microsecond=0)
            if alvo <= agora:
                alvo += timedelta(days=1)
            return alvo

    return None


def descrever_quando(momento: datetime, agora: Optional[datetime] = None) -> str:
    """Texto amigável: 'daqui 2 horas' / 'amanhã às 09:00'."""
    agora = agora or datetime.now()
    delta = momento - agora
    segundos = delta.total_seconds()
    if segundos < 60:
        return "agora"
    if segundos < 3600:
        return f"daqui {int(segundos // 60)} minuto" + ("s" if int(segundos // 60) > 1 else "")
    if segundos < 86400 and momento.date() == agora.date():
        return f"daqui {int(segundos // 3600)} hora" + ("s" if int(segundos // 3600) > 1 else "")
    if momento.date() == (agora + timedelta(days=1)).date():
        return f"amanhã às {momento.strftime('%H:%M')}"
    return momento.strftime("%d/%m às %H:%M")


class Lembrete:
    """Um lembrete pendente."""

    def __init__(self, texto: str, quando: datetime, origem: str = "",
                 canal: str = "", pessoa: str = "", id_: str = ""):
        self.id = id_ or uuid.uuid4().hex[:12]
        self.texto = texto
        self.quando = quando
        self.origem = origem
        self.canal = canal
        self.pessoa = pessoa
        self.criado = datetime.now()

    def para_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "texto": self.texto,
            "quando": self.quando.isoformat(),
            "origem": self.origem,
            "canal": self.canal,
            "pessoa": self.pessoa,
            "criado": self.criado.isoformat(),
        }

    @classmethod
    def de_dict(cls, dados: Dict[str, Any]) -> "Lembrete":
        return cls(
            texto=dados.get("texto", ""),
            quando=datetime.fromisoformat(dados.get("quando")),
            origem=dados.get("origem", ""),
            canal=dados.get("canal", ""),
            pessoa=dados.get("pessoa", ""),
            id_=dados.get("id", ""),
        )

    def __repr__(self):
        return f"<Lembrete {self.quando:%d/%m %H:%M} {self.texto!r}>"


class LojaLembretes:
    """Guarda os lembretes na configuração e avisa quando vencem."""

    def __init__(self, config):
        self.config = config
        self._lock = threading.RLock()

    def todos(self) -> List[Lembrete]:
        dados = self.config.get("reminders") or []
        lembretes = []
        for item in dados:
            try:
                lembretes.append(Lembrete.de_dict(item))
            except Exception:
                continue
        return lembretes

    def criar(self, texto: str, quando: datetime, origem: str = "",
              canal: str = "", pessoa: str = "") -> Lembrete:
        lembrete = Lembrete(texto, quando, origem, canal, pessoa)
        with self._lock:
            dados = self.config.get("reminders") or []
            dados.append(lembrete.para_dict())
            self.config.set("reminders", dados)
            self.config.save()
        return lembrete

    def remover(self, id_: str) -> None:
        with self._lock:
            dados = [d for d in (self.config.get("reminders") or []) if d.get("id") != id_]
            self.config.set("reminders", dados)
            self.config.save()

    def vencidos(self, agora: Optional[datetime] = None) -> List[Lembrete]:
        agora = agora or datetime.now()
        return [l for l in self.todos() if l.quando <= agora]

    def limpar_vencidos(self, agora: Optional[datetime] = None) -> List[Lembrete]:
        agora = agora or datetime.now()
        vencidos = self.vencidos(agora)
        if vencidos:
            with self._lock:
                ids = {l.id for l in vencidos}
                dados = [d for d in (self.config.get("reminders") or []) if d.get("id") not in ids]
                self.config.set("reminders", dados)
                self.config.save()
        return vencidos
