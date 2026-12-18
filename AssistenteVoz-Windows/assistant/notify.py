"""Monitor de mensagens: avisa o Jarvis quando chega recado.

Fontes implementadas:

* **Gmail** — polling real via IMAP (imap.gmail.com). Use a *senha de app*.
* **YouTube** — feed RSS do canal: avisa sobre vídeos novos.
* **Pasta de entrada** — `%APPDATA%\\AssistenteVoz\\inbox\\*.json`: qualquer
  programa (ponte do WhatsApp/Instagram/TikTok) pode soltar um arquivo JSON
  ali e o Jarvis avisa na hora.
* **Webhook local** — HTTP em `http://127.0.0.1:8765/notificar` (POST JSON).

Formato do JSON (em qualquer das pontas):

    {"servico": "whatsapp", "remetente": "Maria Silva",
     "texto": "Oi, consegue ligar depois?", "identificador": "+5511999999999"}
"""
import email
import json
import os
import re
import threading
import time
import urllib.request
from email.header import decode_header
from email.utils import parseaddr
from typing import Any, Callable, Dict, List, Optional

from .accounts import info_servico


class Notificacao:
    """Uma mensagem recebida."""

    def __init__(self, servico: str, remetente: str, texto: str = "",
                 identificador: str = "", origem: str = "", quando: Optional[float] = None,
                 link: str = ""):
        self.servico = (servico or "outro").strip().lower()
        self.remetente = (remetente or "").strip()
        self.texto = (texto or "").strip()
        self.identificador = (identificador or "").strip()
        self.origem = origem or self.servico
        self.quando = quando or time.time()
        self.link = link
        self.lida = False

    @property
    def rotulo_servico(self) -> str:
        return info_servico(self.servico).get("label", self.servico.capitalize())

    def resumo(self) -> str:
        base = f"Mensagem no {self.rotulo_servico} de {self.remetente}"
        if self.texto:
            base += f": {self.texto}"
        return base

    def para_dict(self) -> Dict[str, Any]:
        return {
            "servico": self.servico,
            "remetente": self.remetente,
            "texto": self.texto,
            "identificador": self.identificador,
            "origem": self.origem,
            "quando": self.quando,
        }

    def __repr__(self):
        return f"<Notificacao {self.servico}:{self.remetente}>"


# --------------------------------------------------------------------------
# Bases
# --------------------------------------------------------------------------
class MonitorBase:
    """Um monitor de mensagens."""

    nome = "monitor"

    def __init__(self, config, conta: Optional[Dict[str, Any]] = None):
        self.config = config
        self.conta = conta or {}

    def ativo(self) -> bool:
        return bool(self.conta.get("monitor", False))

    def verificar(self) -> List[Notificacao]:
        return []


def inbox_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    return os.path.join(base, "AssistenteVoz", "inbox")


# --------------------------------------------------------------------------
# Gmail (IMAP)
# --------------------------------------------------------------------------
class MonitorGmail(MonitorBase):
    """Polling real do Gmail via IMAP."""

    nome = "gmail"

    def __init__(self, config, conta=None):
        super().__init__(config, conta)
        self._ultimo_uid = int(self.conta.get("ultimo_uid") or 0)
        self._mostrar_assunto = bool(self.conta.get("mostrar_assunto", True))

    def ativo(self) -> bool:
        return bool(self.conta.get("monitor") and self.conta.get("identificador")
                    and self.conta.get("senha"))

    def _salvar_uid(self, uid: int) -> None:
        self._ultimo_uid = uid
        extra = dict(self.conta.get("extra") or {})
        extra["ultimo_uid"] = uid
        self.conta["extra"] = extra

    def verificar(self) -> List[Notificacao]:
        import imaplib
        usuario = str(self.conta.get("identificador") or "")
        senha = str(self.conta.get("senha") or "")
        if not usuario or not senha:
            return []
        notificacoes: List[Notificacao] = []
        try:
            caixa = imaplib.IMAP4_SSL("imap.gmail.com", 993)
            caixa.login(usuario, senha)
            caixa.select("INBOX")
            if self._ultimo_uid:
                criterio = f"UID {self._ultimo_uid + 1}:*"
            else:
                criterio = "UNSEEN"
            status, dados = caixa.search(None, criterio)
            if status != "OK" or not dados or not dados[0]:
                caixa.logout()
                return []
            for uid in dados[0].split():
                uid = uid.decode() if isinstance(uid, bytes) else str(uid)
                if not uid.isdigit():
                    continue
                numero = int(uid)
                if numero <= self._ultimo_uid:
                    continue
                item = self._ler(caixa, uid)
                if item:
                    notificacoes.append(item)
                if numero > self._ultimo_uid:
                    self._salvar_uid(numero)
            caixa.logout()
        except Exception:
            return notificacoes
        return notificacoes

    def _ler(self, caixa, uid: str) -> Optional[Notificacao]:
        try:
            status, dados = caixa.fetch(uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)] BODY.PEEK[TEXT]<0.400>)")
            if status != "OK" or not dados:
                return None
            bruto = b""
            for parte in dados:
                if isinstance(parte, tuple) and len(parte) > 1:
                    bruto += parte[1]
            if not bruto:
                return None
            mensagem = email.message_from_bytes(bruto)
            remetente_bruto = mensagem.get("From", "")
            nome, endereco = parseaddr(remetente_bruto)
            if not nome:
                nome = endereco
            nome = self._decodificar(nome) or endereco
            assunto = self._decodificar(mensagem.get("Subject", "")) or ""
            corpo = ""
            if mensagem.is_multipart():
                for parte in mensagem.walk():
                    if parte.get_content_type() == "text/plain":
                        corpo = parte.get_payload(decode=True).decode(
                            parte.get_content_charset() or "utf-8", "ignore")
                        break
            else:
                try:
                    corpo = mensagem.get_payload(decode=True).decode(
                        mensagem.get_content_charset() or "utf-8", "ignore")
                except Exception:
                    corpo = str(mensagem.get_payload())
            corpo = re.sub(r"<[^>]+>", " ", corpo or "")
            corpo = re.sub(r"\s+", " ", corpo).strip()[:200]
            texto = f"{assunto} — {corpo}" if (assunto and self._mostrar_assunto) else (corpo or assunto)
            return Notificacao("gmail", nome, texto, endereco, origem="Gmail")
        except Exception:
            return None

    @staticmethod
    def _decodificar(valor: str) -> str:
        if not valor:
            return ""
        partes = []
        for texto, charset in decode_header(valor):
            if isinstance(texto, bytes):
                partes.append(texto.decode(charset or "utf-8", "ignore"))
            else:
                partes.append(texto)
        return "".join(partes)


# --------------------------------------------------------------------------
# YouTube (RSS do canal)
# --------------------------------------------------------------------------
REMETENTES_YOUTUBE = (
    "youtube-noreply@google.com",
    "noreply@youtube.com",
    "no-reply@youtube.com",
)

RE_COMENTARIO_YOUTUBE = re.compile(
    r"(?:novo\s+coment[aá]rio|new\s+comment|comentou\s+no\s+seu\s+v[ií]deo)", re.IGNORECASE)
RE_RESPOSTA_YOUTUBE = re.compile(
    r"(?:respondeu\s+(?:o\s+)?seu\s+coment[aá]rio|replied\s+to\s+your\s+comment)", re.IGNORECASE)
RE_INSCRITO_YOUTUBE = re.compile(
    r"(?:novo\s+inscrito|new\s+subscriber)", re.IGNORECASE)


def _extrair_canal_youtube(assunto: str, corpo: str) -> str:
    """Tenta descobrir o nome do canal a partir do assunto/corpo do e-mail."""
    texto = f"{assunto} {corpo}"
    achado = re.search(r"[Cc]omment on [\"“]?(.+?)[\"”]?\s+by", texto)
    if achado:
        return achado.group(1).strip()
    achado = re.search(r"[Cc]oment on [\"“]?(.+?)[\"”]?$", assunto.strip())
    if achado:
        return achado.group(1).strip()
    achado = re.search(r"[\"“]([^\"”]{2,60})[\"”]", assunto)
    if achado:
        return achado.group(1).strip()
    achado = re.search(r"(?:canal|channel)\s+[\"“]?(.+?)[\"”]?\s*(?:publicou|posted|$)", texto,
                       re.IGNORECASE)
    if achado:
        return achado.group(1).strip()
    return "YouTube"


def _extrair_remetente_youtube(assunto: str, corpo: str) -> str:
    """Nome de quem comentou (vem dentro do corpo do e-mail do YouTube)."""
    for padrao in (r"([\w\.\- ]{2,60})\s+commented on",
                   r"([\w\.\- ]{2,60})\s+replied to your comment",
                   r"([\w\.\- ]{2,60})\s+subscribed to your channel",
                   r"[\"“]([^\"”]{2,60})[\"”]\s+comentou",
                   r"[\"“]([^\"”]{2,60})[\"”]\s+respondeu"):
        achado = re.search(padrao, corpo, re.IGNORECASE)
        if achado:
            return achado.group(1).strip()
    achado = re.search(r"^From:\s*(.+)$", corpo, re.MULTILINE | re.IGNORECASE)
    if achado:
        return achado.group(1).strip()
    return "VocêTube"


class MonitorYouTube(MonitorBase):
    """Avisa quando o canal cadastrado publica um vídeo novo.

    Quando o identificador cadastrado é um **e-mail** (o e-mail usado na
    conta do YouTube), o monitor passa a avisar pelas **notificações que o
    YouTube envia para esse e-mail**: novos comentários, respostas aos seus
    comentários e novos inscritos. Nesse caso ele lê a caixa do Gmail
    cadastrada (mesmo e-mail) e filtra as mensagens do YouTube.
    """

    nome = "youtube"

    def ativo(self) -> bool:
        return bool(self.conta.get("monitor") and self.conta.get("identificador"))

    def _eh_email(self) -> bool:
        """O identificador cadastrado é o e-mail usado na conta do YouTube?"""
        valor = str(self.conta.get("identificador") or "").strip()
        return "@" in valor and "." in valor.split("@")[-1]

    def _channel_id(self) -> str:
        valor = str(self.conta.get("identificador") or "").strip()
        if valor.startswith("UC") and len(valor) > 20:
            return valor
        try:
            url = valor if valor.startswith("http") else f"https://www.youtube.com/@{valor}"
            pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            html = urllib.request.urlopen(pedido, timeout=15).read().decode("utf-8", "ignore")
            achado = re.search(r'"channelId"\s*:\s*"(UC[\w-]{20,})"', html)
            if achado:
                return achado.group(1)
            achado = re.search(r"channel_id=(UC[\w-]{20,})", html)
            if achado:
                return achado.group(1)
        except Exception:
            pass
        return ""

    def verificar(self) -> List[Notificacao]:
        if self._eh_email():
            return self._verificar_por_email()
        return self._verificar_por_canal()

    # -- YouTube conectado pelo e-mail usado na conta --------------------
    def _credenciais_gmail(self):
        """Procura a conta Gmail cadastrada com o mesmo e-mail (e a senha)."""
        email = str(self.conta.get("identificador") or "").strip().lower()
        senha = str(self.conta.get("senha") or "").strip()
        if senha:
            return email, senha
        try:
            for conta in (self.config.get("accounts") or []):
                if not isinstance(conta, dict):
                    continue
                if str(conta.get("servico", "")).lower() != "gmail":
                    continue
                ident = str(conta.get("identificador") or "").strip().lower()
                if ident == email and conta.get("senha"):
                    return ident, str(conta.get("senha"))
        except Exception:
            pass
        return email, ""

    def _verificar_por_email(self) -> List[Notificacao]:
        """Lê a caixa do Gmail e avisa sobre as notificações do YouTube."""
        usuario, senha = self._credenciais_gmail()
        if not usuario or not senha:
            return []
        try:
            import imaplib
            caixa = imaplib.IMAP4_SSL("imap.gmail.com", 993)
            caixa.login(usuario, senha)
            caixa.select("INBOX")
        except Exception:
            return []
        try:
            extra = dict(self.conta.get("extra") or {})
            vistos = set(extra.get("vistos_youtube") or [])
            ultimo_uid = int(extra.get("ultimo_uid_youtube") or 0)
            criterios = []
            for remetente in REMETENTES_YOUTUBE:
                criterios.append(("FROM", remetente))
            ids: List[str] = []
            for chave, valor in criterios:
                try:
                    status, dados = caixa.search(None, chave, f'"{valor}"')
                except Exception:
                    continue
                if status != "OK" or not dados or not dados[0]:
                    continue
                for uid in dados[0].split():
                    texto = uid.decode() if isinstance(uid, bytes) else str(uid)
                    if texto.isdigit() and texto not in ids:
                        ids.append(texto)
            ids.sort(key=int)
            notificacoes: List[Notificacao] = []
            for uid in ids:
                if int(uid) <= ultimo_uid:
                    continue
                item = self._ler_email_youtube(caixa, uid)
                if item:
                    chave_id = item.get("chave") or ""
                    if chave_id and chave_id in vistos:
                        continue
                    vistos.add(chave_id)
                    notificacoes.append(item["notificacao"])
                ultimo_uid = max(ultimo_uid, int(uid))
            if notificacoes or ultimo_uid:
                extra["vistos_youtube"] = list(vistos)[-50:]
                extra["ultimo_uid_youtube"] = ultimo_uid
                self.conta["extra"] = extra
            return notificacoes
        finally:
            try:
                caixa.logout()
            except Exception:
                pass

    def _ler_email_youtube(self, caixa, uid: str):
        try:
            status, dados = caixa.fetch(uid, "(BODY.PEEK[TEXT]<0.3000>)")
            if status != "OK" or not dados:
                return None
            bruto = b""
            for parte in dados:
                if isinstance(parte, tuple) and len(parte) > 1:
                    bruto += parte[1]
            if not bruto:
                return None
            mensagem = email.message_from_bytes(bruto)
            assunto = self._decodificar(mensagem.get("Subject", "")) or ""
            corpo = ""
            if mensagem.is_multipart():
                for parte in mensagem.walk():
                    if parte.get_content_type() == "text/plain":
                        corpo = parte.get_payload(decode=True).decode(
                            parte.get_content_charset() or "utf-8", "ignore")
                        break
            else:
                try:
                    corpo = mensagem.get_payload(decode=True).decode(
                        mensagem.get_content_charset() or "utf-8", "ignore")
                except Exception:
                    corpo = str(mensagem.get_payload())
            corpo = re.sub(r"\s+", " ", corpo or "").strip()
            if not (assunto or corpo):
                return None
            tipo = "notificação do YouTube"
            if RE_RESPOSTA_YOUTUBE.search(assunto):
                tipo = "resposta ao seu comentário"
            elif RE_COMENTARIO_YOUTUBE.search(assunto):
                tipo = "novo comentário"
            elif RE_INSCRITO_YOUTUBE.search(assunto):
                tipo = "novo inscrito"
            canal = _extrair_canal_youtube(assunto, corpo)
            remetente = _extrair_remetente_youtube(assunto, corpo)
            texto = f"{tipo}: {assunto}".strip()
            link = "https://www.youtube.com/feed/subscriptions"
            achado = re.search(r"https?://[^\s\"'<>]*youtube\.com[^\s\"'<>]*", corpo)
            if achado:
                link = achado.group(0)
            notificacao = Notificacao("youtube", f"{remetente} ({canal})", texto,
                                      identificador=str(self.conta.get("identificador") or ""),
                                      origem="YouTube", link=link)
            return {"chave": f"{uid}:{assunto[:80]}", "notificacao": notificacao}
        except Exception:
            return None

    # -- YouTube conectado pelo canal (RSS) -------------------------------
    def _verificar_por_canal(self) -> List[Notificacao]:
        canal = self._channel_id()
        if not canal:
            return []
        try:
            pedido = urllib.request.Request(
                f"https://www.youtube.com/feeds/videos.xml?channel_id={canal}",
                headers={"User-Agent": "Mozilla/5.0"})
            xml = urllib.request.urlopen(pedido, timeout=20).read().decode("utf-8", "ignore")
        except Exception:
            return []
        import xml.etree.ElementTree as ET
        namespace = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        try:
            raiz = ET.fromstring(xml)
        except Exception:
            return []
        vistos = set(self.conta.get("extra", {}).get("vistos") or [])
        novos = []
        for entrada in raiz.findall("a:entry", namespace):
            vid = (entrada.findtext("yt:videoId", "", namespace) or "")
            titulo = entrada.findtext("a:title", "", namespace) or ""
            publicado = entrada.findtext("a:published", "", namespace) or ""
            if not vid or vid in vistos:
                continue
            vistos.add(vid)
            novos.append(Notificacao("youtube", self.conta.get("nome") or "Canal",
                                     f"Novo vídeo: {titulo}", vid, origem="YouTube"))
        if novos:
            extra = dict(self.conta.get("extra") or {})
            extra["vistos"] = list(vistos)[-50:]
            self.conta["extra"] = extra
        return novos


# --------------------------------------------------------------------------
# Pasta de entrada (ponte para WhatsApp/Instagram/TikTok)
# --------------------------------------------------------------------------
class MonitorPasta(MonitorBase):
    """Lê arquivos JSON da pasta de entrada e avisa o Jarvis."""

    nome = "inbox"

    def ativo(self) -> bool:
        return bool(self.config.get("monitor_inbox", True))

    def verificar(self) -> List[Notificacao]:
        pasta = inbox_dir()
        if not os.path.isdir(pasta):
            return []
        notificacoes = []
        try:
            arquivos = sorted(os.listdir(pasta))
        except OSError:
            return []
        for arquivo in arquivos:
            if not arquivo.lower().endswith(".json"):
                continue
            caminho = os.path.join(pasta, arquivo)
            try:
                with open(caminho, "r", encoding="utf-8") as fh:
                    dados = json.load(fh)
            except Exception:
                continue
            try:
                os.remove(caminho)   # consome o recado
            except OSError:
                pass
            itens = dados if isinstance(dados, list) else [dados]
            for item in itens:
                if not isinstance(item, dict):
                    continue
                notificacoes.append(Notificacao(
                    servico=item.get("servico") or item.get("canal") or "outro",
                    remetente=item.get("remetente") or item.get("nome") or "Desconhecido",
                    texto=item.get("texto") or item.get("mensagem") or "",
                    identificador=item.get("identificador") or item.get("id") or "",
                    origem=item.get("origem") or "Ponte local",
                ))
        return notificacoes


# --------------------------------------------------------------------------
# Webhook local (POST http://127.0.0.1:8765/notificar)
# --------------------------------------------------------------------------
class MonitorWebhook(MonitorBase):
    """Servidor HTTP local: é a ponte entre o navegador e o assistente.

    Endpoints (todos em http://127.0.0.1:8765):

    * ``POST /notificar`` — a extensão manda a mensagem nova que chegou.
    * ``GET  /tarefas``    — a extensão pergunta se há resposta para enviar.
    * ``POST /ping``       — a extensão avisa que está viva (batimento).
    * ``GET  /status``     — o app (ou o usuário) consulta o estado da ponte.

    É esse servidor que faz o WhatsApp, Instagram e TikTok funcionarem: a
    extensão lê as mensagens da página do navegador e entrega aqui.
    """

    nome = "webhook"
    PORTA = 8765

    def __init__(self, config, conta=None):
        super().__init__(config, conta)
        self._servidor = None
        self._thread = None
        self.recebidas: List[Notificacao] = []
        self.tarefas: List[Dict[str, Any]] = []      # respostas para a extensão enviar
        self.ultimo_ping: float = 0.0                 # último batimento da extensão
        self.servicos_pontes: List[str] = []         # canais que a extensão viu

    def ativo(self) -> bool:
        return bool(self.config.get("monitor_webhook", True))

    # -------------------------------------------------------------- estado
    @property
    def conectado(self) -> bool:
        """A extensão está conectada (bateu nos últimos 90 segundos)?"""
        return (time.time() - self.ultimo_ping) < 90

    def status(self) -> Dict[str, Any]:
        return {
            "conectado": self.conectado,
            "ultimo_ping": self.ultimo_ping,
            "canais": list(self.servicos_pontes),
            "tarefas_pendentes": len(self.tarefas),
        }

    def enfileirar_tarefa(self, servico: str, destinatario: str, texto: str) -> Dict[str, Any]:
        """Pede para a extensão enviar uma mensagem por nós."""
        tarefa = {
            "servico": servico,
            "destinatario": destinatario,
            "texto": texto,
            "criada_em": time.time(),
        }
        self.tarefas.append(tarefa)
        return tarefa

    # ------------------------------------------------------------- servidor
    def _tratador(self, classe):
        # O closure segura o próprio monitor (e nao self._servidor, que ainda
        # e None enquanto o handler esta sendo construido).
        monitor = self

        class Rotina(classe):
            def _responder(self, codigo, dados):
                corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.end_headers()
                self.wfile.write(corpo)

            def do_OPTIONS(self):
                self._responder(200, {"ok": True})

            def do_GET(self):
                caminho = (self.path or "/").split("?")[0].rstrip("/") or "/"
                if caminho == "/status":
                    self._responder(200, monitor.status())
                elif caminho == "/tarefas":
                    # a extensão busca respostas para enviar
                    pendentes = list(monitor.tarefas)
                    monitor.tarefas.clear()
                    self._responder(200, {"tarefas": pendentes})
                else:
                    self._responder(404, {"erro": "endpoint desconhecido"})

            def do_POST(self):
                caminho = (self.path or "/").split("?")[0].rstrip("/") or "/"
                try:
                    tamanho = int(self.headers.get("Content-Length") or 0)
                    corpo = self.rfile.read(tamanho) if tamanho else b"{}"
                    dados = json.loads(corpo.decode("utf-8", "ignore") or "{}")
                except Exception:
                    self._responder(400, {"erro": "JSON invalido"})
                    return

                if caminho == "/ping":
                    monitor.ultimo_ping = time.time()
                    canais = dados.get("canais") or []
                    if isinstance(canais, list):
                        monitor.servicos_pontes = [str(c) for c in canais]
                    self._responder(200, {"ok": True, "status": monitor.status()})
                    return

                if caminho == "/notificar":
                    itens = dados if isinstance(dados, list) else [dados]
                    for item in itens:
                        if not isinstance(item, dict):
                            continue
                        monitor.recebidas.append(Notificacao(
                            servico=item.get("servico") or item.get("canal") or "outro",
                            remetente=item.get("remetente") or item.get("nome") or "Desconhecido",
                            texto=item.get("texto") or item.get("mensagem") or "",
                            identificador=item.get("identificador") or "",
                            origem=item.get("origem") or "Ponte do navegador",
                            link=item.get("link") or "",
                        ))
                    self._responder(200, {"ok": True})
                    return

                self._responder(404, {"erro": "endpoint desconhecido"})

            def log_message(self, *args):
                pass

        return Rotina

    def iniciar(self) -> None:
        if self._servidor is not None:
            return
        import http.server
        try:
            servidor = http.server.ThreadingHTTPServer(
                ("127.0.0.1", self.PORTA),
                self._tratador(http.server.BaseHTTPRequestHandler))
        except OSError:
            self._servidor = None
            return
        self._servidor = servidor
        self._thread = threading.Thread(target=servidor.serve_forever,
                                        name="AssistenteVoz-Webhook", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        if self._servidor is not None:
            try:
                self._servidor.shutdown()
                self._servidor.server_close()
            except Exception:
                pass
            self._servidor = None

    def verificar(self) -> List[Notificacao]:
        self.iniciar()
        recebidas, self.recebidas = self.recebidas, []
        return recebidas


# --------------------------------------------------------------------------
# Gerenciador
# --------------------------------------------------------------------------
class MonitorMensagens:
    """Junta todos os monitores e avisa quando chega alguma coisa."""

    def __init__(self, config, contas, ao_receber: Callable[[Notificacao], None],
                 logger: Optional[Callable[[str], None]] = None):
        self.config = config
        self.contas = contas
        self.ao_receber = ao_receber
        self.log = logger or (lambda msg: None)
        self._thread: Optional[threading.Thread] = None
        self._parar = threading.Event()
        self._monitores: List[MonitorBase] = []
        self._ponte: Optional[MonitorWebhook] = None
        self.ultimas: List[Notificacao] = []

    def _montar(self) -> None:
        self._monitores = []
        contas = self.contas.contas()
        for conta in contas:
            servico = str(conta.get("servico", "")).lower()
            if servico == "gmail":
                self._monitores.append(MonitorGmail(self.config, conta))
            elif servico == "youtube":
                monitor = MonitorYouTube(self.config, conta)
                if monitor._eh_email():
                    self.log("YouTube conectado pelo e-mail "
                             f"{conta.get('identificador')} — monitorando comentários "
                             "e respostas.")
                self._monitores.append(monitor)
        self._monitores.append(MonitorPasta(self.config))
        self._ponte = MonitorWebhook(self.config)
        self._monitores.append(self._ponte)

    @property
    def ponte(self) -> MonitorWebhook:
        """A ponte com o navegador (WhatsApp, Instagram, TikTok)."""
        if self._ponte is None:
            self._ponte = MonitorWebhook(self.config)
        return self._ponte

    def iniciar(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, name="AssistenteVoz-Monitor",
                                        daemon=True)
        self._thread.start()
        self.log("Monitor de mensagens ligado.")

    def parar(self) -> None:
        self._parar.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3)
        self._thread = None
        for monitor in self._monitores:
            if isinstance(monitor, MonitorWebhook):
                monitor.parar()

    def _loop(self) -> None:
        self._montar()
        intervalo = max(10, int(self.config.get("monitor_interval", 30) or 30))
        while not self._parar.is_set():
            for monitor in self._monitores:
                if self._parar.is_set():
                    break
                if not monitor.ativo():
                    continue
                try:
                    for notificacao in monitor.verificar():
                        self.ultimas.append(notificacao)
                        self.ultimas = self.ultimas[-50:]
                        self.log(f"Nova mensagem: {notificacao.resumo()}")
                        self.ao_receber(notificacao)
                except Exception as exc:
                    self.log(f"Erro no monitor {monitor.nome}: {exc}")
            self._parar.wait(intervalo)
