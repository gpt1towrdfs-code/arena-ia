"""Ferramentas do Jarvis — as ações que o assistente sabe executar.

Cada ferramenta tem: id, título, descrição (enviada para a IA), esquema de
argumentos e a função `executar`. OJarvis anuncia a ferramenta antes de
usá-la e confirma depois ("Sim senhor, estou abrindo o aplicativo Arena.").
"""
import ctypes
import os
import re
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from .utils import normalize, strip_accents, tokenize

# --------------------------------------------------------------------------
# Atalhos para aplicativos conhecidos do Windows
# --------------------------------------------------------------------------
WINDOWS_APPS: Dict[str, List[str]] = {
    "chrome": [r"Google\Chrome\Application\chrome.exe"],
    "google chrome": [r"Google\Chrome\Application\chrome.exe"],
    "edge": [r"Microsoft\Edge\Application\msedge.exe"],
    "firefox": [r"Mozilla Firefox\firefox.exe"],
    "notepad": ["notepad.exe"],
    "bloco de notas": ["notepad.exe"],
    "calculator": ["calc.exe", r"WindowsApps\Microsoft.WindowsCalculator*"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "explorador de arquivos": ["explorer.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "powershell": ["powershell.exe"],
    "cmd": ["cmd.exe"],
    "prompt de comando": ["cmd.exe"],
    "spotify": [r"Spotify\Spotify.exe"],
    "discord": [r"discord\Discord.exe"],
    "steam": [r"Steam\steam.exe"],
    "code": [r"Microsoft VS Code\Code.exe"],
    "vscode": [r"Microsoft VS Code\Code.exe"],
    "task manager": ["taskmgr.exe"],
    "gerenciador de tarefas": ["taskmgr.exe"],
}

# Protocolos/URLs sugeridos quando o aplicativo não está instalado
FALLBACK_WEB: Dict[str, str] = {
    "arena": "https://arena.ai",
    "chatgpt": "https://chat.openai.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "spotify": "https://open.spotify.com",
}


class ToolResult:
    """Resultado da execução de uma ferramenta."""

    def __init__(self, ok: bool, mensagem: str, fala: str = "", dados: Optional[Dict] = None):
        self.ok = ok
        self.mensagem = mensagem
        self.fala = fala or mensagem
        self.dados = dados or {}

    def __repr__(self):
        return f"<ToolResult ok={self.ok} mensagem={self.mensagem!r}>"


# --------------------------------------------------------------------------
# Utilidades de sistema
# --------------------------------------------------------------------------
def _program_files() -> List[str]:
    dirs = []
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA"):
        value = os.environ.get(var)
        if value:
            dirs.append(value)
    return dirs


def _start_menu_dirs() -> List[str]:
    dirs = []
    for var in ("ProgramData", "APPDATA"):
        base = os.environ.get(var)
        if not base:
            continue
        dirs.append(os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs"))
    return dirs


def _find_in_start_menu(nome: str) -> Optional[str]:
    """Procura um atalho (.lnk) com o nome pedido no menu Iniciar."""
    alvo = normalize(nome)
    if not alvo:
        return None
    melhor = None
    for pasta in _start_menu_dirs():
        if not os.path.isdir(pasta):
            continue
        for raiz, _dirs, arquivos in os.walk(pasta):
            for arquivo in arquivos:
                if not arquivo.lower().endswith(".lnk"):
                    continue
                nome_sem_ext = normalize(os.path.splitext(arquivo)[0])
                if nome_sem_ext == alvo:
                    return os.path.join(raiz, arquivo)
                if alvo in nome_sem_ext and (melhor is None or len(nome_sem_ext) < len(normalize(os.path.basename(melhor)))):
                    melhor = os.path.join(raiz, arquivo)
    return melhor


def _find_executable(nome: str) -> Optional[str]:
    """Procura um executável conhecido em pastas habituais do Windows."""
    candidatos = WINDOWS_APPS.get(normalize(nome), [])
    if not candidatos:
        return None
    for base in _program_files():
        for rel in candidatos:
            caminho = os.path.join(base, rel)
            if os.path.isfile(caminho):
                return caminho
            if "*" in rel:
                import glob
                achados = glob.glob(caminho)
                if achados:
                    return achados[0]
    return None


def _parece_caminho(valor: str) -> bool:
    """True se o valor parece um caminho de arquivo (C:\\..., .exe, .lnk)."""
    valor = (valor or "").strip()
    if not valor:
        return False
    if re.match(r"^[A-Za-z]:[\\/]", valor) or valor.startswith("\\\\"):
        return True
    return valor.lower().endswith((".exe", ".lnk", ".bat", ".cmd", ".com"))


def resolver_app(nome: str, config) -> Dict[str, str]:
    """Resolve o nome falado em algo que possa ser aberto.

    Devolve {"tipo": "exe|lnk|url|app|desconhecido", "alvo": ...}.
    """
    bruto = (nome or "").strip()
    if not bruto:
        return {"tipo": "desconhecido", "alvo": bruto}

    # 1) URL explícita
    if re.match(r"^(https?://|www\.)", bruto, re.IGNORECASE):
        alvo = bruto if bruto.lower().startswith("http") else "https://" + bruto
        return {"tipo": "url", "alvo": alvo}

    # 2) Caminho absoluto existente
    if os.path.isabs(bruto) and os.path.exists(bruto):
        return {"tipo": "exe", "alvo": bruto}

    # 3) Atalho cadastrado pelo usuário (caminho de verdade)
    configurado = config.app_target(bruto) if config else ""
    if configurado:
        if re.match(r"^(https?://|www\.)", configurado, re.IGNORECASE):
            return {"tipo": "url", "alvo": configurado}
        if os.path.exists(configurado) or _parece_caminho(configurado):
            return {"tipo": "exe", "alvo": configurado}

    # 4) Executável conhecido do Windows
    exe = _find_executable(bruto)
    if exe:
        return {"tipo": "exe", "alvo": exe}

    # 5) Menu Iniciar (atalhos .lnk)
    lnk = _find_in_start_menu(bruto)
    if lnk:
        return {"tipo": "lnk", "alvo": lnk}

    # 6) Alias configurado pelo usuário (ex.: 'arena' -> app instalado)
    if configurado:
        return {"tipo": "app", "alvo": configurado}

    # 7) Protocolo de aplicativo instalado (ex.: arena://)
    protocolo = f"{normalize(bruto).replace(' ', '')}://"
    return {"tipo": "app", "alvo": bruto, "protocolo": protocolo}


def abrir_alvo(tipo: str, alvo: str) -> None:
    """Abre o alvo no sistema (Windows)."""
    if tipo == "url":
        import webbrowser
        webbrowser.open(alvo)
        return
    if os.name == "nt":
        os.startfile(alvo)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", alvo])


def _tecla(vk: int, pressionada: bool = True) -> None:
    """Envia uma tecla virtual (Windows)."""
    if os.name != "nt":
        return
    KEYEVENTF_KEYUP = 0x0002
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0 if pressionada else KEYEVENTF_KEYUP, 0)


def _media_key(acao: str) -> bool:
    teclas = {
        "play": 0xB3, "pause": 0xB3, "play_pause": 0xB3,
        "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
    }
    vk = teclas.get(acao)
    if vk is None:
        return False
    _tecla(vk, True)
    time.sleep(0.05)
    _tecla(vk, False)
    return True


def _volume_key(acao: str) -> bool:
    teclas = {"aumentar": 0xAF, "diminuir": 0xAE, "mudo": 0xAD, "mute": 0xAD}
    vk = teclas.get(acao)
    if vk is None:
        return False
    _tecla(vk, True)
    time.sleep(0.05)
    _tecla(vk, False)
    return True


# --------------------------------------------------------------------------
# Registro de ferramentas
# --------------------------------------------------------------------------
class ToolRegistry:
    """Catálogo de ferramentas: descrição (para a IA) + execução."""

    def __init__(self, config, speaker=None, logger: Optional[Callable[[str], None]] = None,
                 contas=None, lembretes=None, contexto=None, indice=None):
        self.config = config
        self.speaker = speaker
        self.log = logger or (lambda msg: None)
        self.contas = contas
        self.lembretes = lembretes
        self.indice = indice
        self.contexto = contexto if contexto is not None else {}
        self._timers: List[threading.Timer] = []
        self._tools: Dict[str, Dict[str, Any]] = {}
        self._register_defaults()

    # ------------------------------------------------------------ catálogo
    def registrar(self, id_: str, titulo: str, descricao: str, parametros: Dict[str, Any],
                  executar: Callable[[Dict[str, Any]], ToolResult]) -> None:
        self._tools[id_] = {
            "id": id_,
            "titulo": titulo,
            "descricao": descricao,
            "parametros": parametros,
            "executar": executar,
        }

    def obter(self, id_: str) -> Optional[Dict[str, Any]]:
        return self._tools.get(id_)

    def todas(self) -> List[Dict[str, Any]]:
        return list(self._tools.values())

    def catalogo_ia(self) -> List[Dict[str, Any]]:
        """Descrição das ferramentas no formato JSON para o prompt da IA."""
        return [
            {
                "id": t["id"],
                "titulo": t["titulo"],
                "descricao": t["descricao"],
                "argumentos": t["parametros"],
            }
            for t in self._tools.values()
        ]

    # ------------------------------------------------------------ registro
    def _register_defaults(self) -> None:
        self.registrar(
            "abrir_app",
            "Abrir aplicativo",
            "Abre um programa do computador (ex.: 'Arena', 'Chrome', 'Bloco de Notas').",
            {"alvo": "Nome do aplicativo, como o usuário falou."},
            self._abrir_app,
        )
        self.registrar(
            "abrir_site",
            "Abrir site",
            "Abre um site no navegador padrão (ex.: 'YouTube', 'GitHub', 'arena.ai').",
            {"url": "URL completa a abrir", "nome": "Nome do site (opcional)"},
            self._abrir_site,
        )
        self.registrar(
            "abrir_pasta",
            "Abrir pasta",
            "Abre uma pasta do Windows (ex.: 'Documentos', 'Downloads', 'Imagens').",
            {"caminho": "Nome ou caminho da pasta"},
            self._abrir_pasta,
        )
        self.registrar(
            "controle_media",
            "Controle de mídia",
            "Controla a reprodução de mídia do Windows (tocar, pausar, próxima, anterior).",
            {"acao": "play | pause | next | previous"},
            self._controle_media,
        )
        self.registrar(
            "controle_volume",
            "Controle de volume",
            "Aumenta, diminui ou silencia o volume do Windows.",
            {"acao": "aumentar | diminuir | mudo"},
            self._controle_volume,
        )
        self.registrar(
            "capturar_tela",
            "Capturar tela",
            "Captura a tela do computador e salva como imagem na pasta de capturas.",
            {},
            self._capturar_tela,
        )
        self.registrar(
            "criar_timer",
            "Criar timer",
            "Cria um timer/alarme que avisa quando o tempo terminar.",
            {"segundos": "Duração em segundos (número)"},
            self._criar_timer,
        )
        self.registrar(
            "responder",
            "Responder",
            "Responde a uma pergunta ou conversa usando a inteligência artificial.",
            {"pergunta": "A pergunta do usuário"},
            self._responder,
        )
        self.registrar(
            "encerrar_app",
            "Encerrar aplicativo",
            "Fecha um programa que estiver aberto.",
            {"alvo": "Nome do aplicativo"},
            self._encerrar_app,
        )
        self.registrar(
            "executar_comando",
            "Executar comando",
            "Executa um comando no terminal do Windows (ex.: 'notepad', 'ipconfig').",
            {"comando": "Comando a executar"},
            self._executar_comando,
        )
        self.registrar(
            "clicar_no_elemento",
            "Clicar em um elemento da tela",
            "Clica em um botão, ícone ou item da tela. Se existir um print do elemento na pasta "
            "'modelos' (com o mesmo nome), usa a imagem; senão procura pelo texto na tela.",
            {"alvo": "Nome do elemento (como o usuário falou)",
             "acao": "clique | duplo_clique | clique_direito | triplo_clique"},
            self._clicar_no_elemento,
        )
        self.registrar(
            "clicar_em_texto",
            "Clicar em um texto da tela",
            "Clica em um texto escrito na tela (menus, botões com texto).",
            {"texto": "Texto exato (ou aproximado) que está na tela",
             "acao": "clique | duplo_clique | clique_direito"},
            self._clicar_em_texto,
        )
        self.registrar(
            "digitar_texto",
            "Digitar texto",
            "Digita um texto no teclado, no programa que estiver em foco.",
            {"texto": "Texto a digitar", "enter": "true/false para apertar Enter depois"},
            self._digitar_texto,
        )
        self.registrar(
            "criar_lembrete",
            "Criar lembrete",
            "Cria um lembrete para mais tarde (ex.: 'daqui 2 horas me lembra de falar com a Maria').",
            {"texto": "O que lembrar", "quando": "Quando (em português: 'daqui 20 minutos', "
                                                  "'amanhã às 9')"},
            self._criar_lembrete,
        )
        self.registrar(
            "abrir_conversa",
            "Abrir conversa",
            "Abre a conversa com uma pessoa em uma rede (WhatsApp, Instagram, TikTok, "
            "Gmail, Telegram...).",
            {"pessoa": "Nome da pessoa ou identificador (e-mail, telefone, @usuario)",
             "servico": "Serviço (whatsapp, gmail, instagram...)",
             "mensagem": "Mensagem para deixar escrita (opcional)"},
            self._abrir_conversa,
        )
        self.registrar(
            "responder_mensagem",
            "Responder mensagem",
            "Responde a última mensagem recebida, abrindo a conversa com o texto escrito.",
            {"texto": "Mensagem a enviar"},
            self._responder_mensagem,
        )
        self.registrar(
            "listar_lembretes",
            "Listar lembretes",
            "Lista os lembretes pendentes.",
            {},
            self._listar_lembretes,
        )
        self.registrar(
            "executar_atalho",
            "Executar atalho",
            "Executa um atalho de voz cadastrado pelo usuário (ex.: 'meu jogo', 'trabalho').",
            {"nome": "Nome do atalho"},
            self._executar_atalho,
        )
        self.registrar(
            "abrir_programa",
            "Abrir programa",
            "Abre um programa instalado: procura o ícone na tela, move o mouse até ele e "
            "dá duplo clique (se não achar, usa a busca do Menu Iniciar).",
            {"nome": "Nome do programa (como o usuário falou)"},
            self._abrir_programa,
        )
        self.registrar(
            "criar_atalho_windows",
            "Criar atalho",
            "Cria um atalho (.lnk) de um programa na Área de Trabalho.",
            {"nome": "Nome do programa"},
            self._criar_atalho_windows,
        )
        self.registrar(
            "abrir_configuracoes",
            "Abrir configurações",
            "Abre as Configurações do Windows (ou o painel de controle).",
            {},
            self._abrir_configuracoes,
        )
        self.registrar(
            "atualizar_indice",
            "Atualizar índice",
            "Atualiza a lista de programas e arquivos do computador (atalhos do Menu Iniciar, "
            "Área de Trabalho, Downloads e Documentos).",
            {},
            self._atualizar_indice,
        )
        self.registrar(
            "transcrever_tela",
            "Transcrever tela",
            "Lê o texto que está na tela (OCR), copia para a área de transferência e fala.",
            {},
            self._transcrever_tela,
        )
        self.registrar(
            "extrair_arquivos",
            "Extrair arquivos",
            "Extrai os arquivos compactados (.zip, .7z) de uma pasta.",
            {"pasta": "Pasta (opcional)", "todos": "true/false para extrair todos"},
            self._extrair_arquivos,
        )
        self.registrar(
            "mover_mouse",
            "Mover mouse",
            "Move o mouse até um elemento da tela (ou para uma posição).",
            {"alvo": "Nome do elemento na tela"},
            self._mover_mouse,
        )
        self.registrar(
            "alternar_mute",
            "Silenciar assistente",
            "Silencia o assistente: para de captar voz e de executar qualquer ação "
            "(o atalho Alt+M faz o mesmo).",
            {},
            self._alternar_mute,
        )

    # ------------------------------------------------------------ execução
    def executar(self, id_: str, argumentos: Dict[str, Any]) -> ToolResult:
        ferramenta = self._tools.get(id_)
        if ferramenta is None:
            return ToolResult(False, f"Não conheço a ferramenta '{id_}'.")
        try:
            return ferramenta["executar"](argumentos or {})
        except Exception as exc:  # nunca derruba o assistente
            self.log(f"Erro na ferramenta {id_}: {exc}")
            return ToolResult(False, f"Ocorreu um erro em {ferramenta['titulo']}: {exc}")

    # ---------------------------------------------------------- ferramentas
    def _abrir_app(self, args: Dict[str, Any]) -> ToolResult:
        alvo = str(args.get("alvo") or args.get("target") or args.get("nome") or "").strip()
        if not alvo:
            return ToolResult(False, "Não disse qual aplicativo abrir.")

        # Atalho de voz cadastrado pelo usuário ("meu jogo" -> abrir_app)
        atalho = self.config.atalho(alvo)
        if atalho and str(atalho.get("tipo")) in ("abrir_app", "app"):
            return self._abrir_app({"alvo": str(atalho.get("alvo") or alvo)})
        if atalho and str(atalho.get("tipo")) not in ("abrir_app", "app"):
            return self._executar_atalho({"nome": alvo})

        # Índice de programas: "abra o Roblox" acha o programa instalado
        if self.indice is not None:
            achado = self.indice.achar_programa(alvo)
            if achado:
                return self._abrir_programa({"nome": achado["nome"]})

        info = resolver_app(alvo, self.config)
        tipo = info["tipo"]

        if tipo == "url":
            abrir_alvo("url", info["alvo"])
            return ToolResult(True, f"Sim senhor, estou abrindo {alvo}.")

        if tipo in ("exe", "lnk"):
            try:
                abrir_alvo(tipo, info["alvo"])
                return ToolResult(True, f"Sim senhor, estou abrindo o aplicativo {alvo}.")
            except Exception as exc:
                return ToolResult(False, f"Não consegui abrir {alvo}: {exc}")

        # protocolo de app (ex.: arena://)
        protocolo = info.get("protocolo")
        if protocolo and os.name == "nt":
            try:
                os.startfile(protocolo)  # type: ignore[attr-defined]
                return ToolResult(True, f"Sim senhor, estou abrindo o aplicativo {alvo}.")
            except Exception:
                pass

        # executável pelo nome (Windows resolve pelo PATH)
        if os.name == "nt":
            try:
                subprocess.Popen([alvo], shell=False)
                return ToolResult(True, f"Sim senhor, estou abrindo o aplicativo {alvo}.")
            except Exception:
                pass

        # último recurso: site conhecido
        web = FALLBACK_WEB.get(normalize(alvo))
        if web:
            import webbrowser
            webbrowser.open(web)
            return ToolResult(True,
                              f"Sim senhor, o aplicativo {alvo} não está instalado; "
                              f"abri o site {alvo} no navegador.",
                              fala=f"Sim senhor, o aplicativo {alvo} não está instalado, "
                                   f"abri o site no navegador.")
        return ToolResult(False, f"Não encontrei o aplicativo {alvo} neste computador.")

    def _abrir_site(self, args: Dict[str, Any]) -> ToolResult:
        url = str(args.get("url") or "").strip()
        nome = str(args.get("nome") or "").strip()
        if not url:
            from .rules import SITES, _site_url
            url = _site_url(nome) or ""
            if not url:
                return ToolResult(False, f"Não sei qual site é '{nome}'.")
        if not url.lower().startswith("http"):
            url = "https://" + url
        import webbrowser
        webbrowser.open(url)
        return ToolResult(True, f"Sim senhor, estou abrindo o site {nome or url}.")

    def _abrir_pasta(self, args: Dict[str, Any]) -> ToolResult:
        caminho = str(args.get("caminho") or "").strip()
        mapa = {
            "documentos": os.path.join(os.path.expanduser("~"), "Documents"),
            "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
            "imagens": os.path.join(os.path.expanduser("~"), "Pictures"),
            "videos": os.path.join(os.path.expanduser("~"), "Videos"),
            "musicas": os.path.join(os.path.expanduser("~"), "Music"),
            "area de trabalho": os.path.join(os.path.expanduser("~"), "Desktop"),
        }
        alvo = mapa.get(normalize(caminho), caminho)
        if not os.path.isabs(alvo):
            alvo = os.path.join(os.path.expanduser("~"), alvo)
        if not os.path.isdir(alvo):
            return ToolResult(False, f"Não encontrei a pasta {caminho}.")
        abrir_alvo("dir", alvo)
        return ToolResult(True, f"Sim senhor, estou abrindo a pasta {caminho}.")

    def _controle_media(self, args: Dict[str, Any]) -> ToolResult:
        acao = normalize(str(args.get("acao") or ""))
        if not _media_key(acao):
            return ToolResult(False, f"Não entendi a ação de mídia '{acao}'.")
        return ToolResult(True, "Sim senhor.")

    def _controle_volume(self, args: Dict[str, Any]) -> ToolResult:
        acao = normalize(str(args.get("acao") or ""))
        if not _volume_key(acao):
            return ToolResult(False, f"Não entendi a ação de volume '{acao}'.")
        return ToolResult(True, "Sim senhor, volume ajustado.")

    def _capturar_tela(self, args: Dict[str, Any]) -> ToolResult:
        pasta = os.path.join(os.path.expanduser("~"), "Pictures", "Capturas")
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError:
            pasta = os.path.expanduser("~")
        arquivo = os.path.join(pasta, f"captura-{time.strftime('%Y%m%d-%H%M%S')}.png")
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(arquivo)
            return ToolResult(True, f"Sim senhor, tela capturada e salva em {arquivo}.")
        except Exception:
            pass
        # Reserva: PowerShell + System.Drawing
        if os.name == "nt":
            ps = (f"Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                  f"$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
                  f"$i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
                  f"$g=[System.Drawing.Graphics]::FromImage($i); "
                  f"$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
                  f"$i.Save('{arquivo}');")
            try:
                subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=30,
                               capture_output=True)
                if os.path.isfile(arquivo):
                    return ToolResult(True, f"Sim senhor, tela capturada e salva em {arquivo}.")
            except Exception:
                pass
        return ToolResult(False, "Não consegui capturar a tela.")

    def _criar_timer(self, args: Dict[str, Any]) -> ToolResult:
        try:
            segundos = int(float(args.get("segundos") or args.get("seconds") or 0))
        except (TypeError, ValueError):
            segundos = 0
        if segundos <= 0:
            return ToolResult(False, "Não entendi o tempo do timer.")

        def _avisar():
            mensagem = "O timer terminou, senhor."
            self.log(mensagem)
            if self.speaker is not None:
                self.speaker.speak(mensagem)

        timer = threading.Timer(segundos, _avisar)
        timer.daemon = True
        timer.start()
        self._timers.append(timer)
        from .utils import human_duration
        return ToolResult(True, f"Sim senhor, timer de {human_duration(segundos)} criado.")

    def _responder(self, args: Dict[str, Any]) -> ToolResult:
        pergunta = str(args.get("pergunta") or args.get("texto") or "").strip()
        if not pergunta:
            return ToolResult(False, "Não recebi a pergunta.")
        from . import llm
        resposta = llm.answer(pergunta, self.config)
        if not resposta:
            return ToolResult(False, "Preciso de uma chave de API para responder perguntas.")
        return ToolResult(True, resposta.strip())

    def _encerrar_app(self, args: Dict[str, Any]) -> ToolResult:
        alvo = str(args.get("alvo") or args.get("nome") or "").strip()
        if not alvo:
            return ToolResult(False, "Não disse qual aplicativo encerrar.")
        if os.name == "nt":
            executavel = alvo if alvo.lower().endswith(".exe") else f"{alvo}.exe"
            try:
                subprocess.run(["taskkill", "/F", "/IM", executavel], capture_output=True,
                               timeout=20)
                return ToolResult(True, f"Sim senhor, estou fechando {alvo}.")
            except Exception as exc:
                return ToolResult(False, f"Não consegui fechar {alvo}: {exc}")
        try:
            subprocess.run(["pkill", "-f", alvo], timeout=20)
            return ToolResult(True, f"Sim senhor, estou fechando {alvo}.")
        except Exception as exc:
            return ToolResult(False, f"Não consegui fechar {alvo}: {exc}")

    def _executar_comando(self, args: Dict[str, Any]) -> ToolResult:
        comando = str(args.get("comando") or args.get("cmd") or "").strip()
        if not comando:
            return ToolResult(False, "Não recebi o comando.")
        if not self.config.get("allow_system_commands", False):
            return ToolResult(False, "A execução de comandos do sistema está desativada nas configurações.")
        try:
            if os.name == "nt":
                subprocess.Popen(["cmd", "/c", comando], shell=False)
            else:
                subprocess.Popen(comando, shell=True)
            return ToolResult(True, f"Sim senhor, executei: {comando}.")
        except Exception as exc:
            return ToolResult(False, "Não consegui executar o comando: {exc}")

    # ------------------------------------------------------- tela/teclado
    def _clicar_no_elemento(self, args: Dict[str, Any]) -> ToolResult:
        alvo = str(args.get("alvo") or args.get("nome") or args.get("elemento") or "").strip()
        if not alvo:
            return ToolResult(False, "Não disse o que devo clicar.")
        acao = normalize(str(args.get("acao") or "clique"))
        from . import vision
        achado = vision.procurar_elemento(alvo)
        if not achado:
            modelos = vision.listar_modelos()
            dica = (f" Coloque um print do elemento na pasta 'modelos' com o nome "
                    f"'{alvo}.png'." if modelos else
                    f" Coloque um print do elemento na pasta 'modelos' ({vision.pasta_modelos()}).")
            return ToolResult(False, f"Não encontrei '{alvo}' na tela.{dica}")
        vezes = {"clique": 1, "duplo_clique": 2, "duplo clique": 2,
                 "triplo_clique": 3, "triplo clique": 3}.get(acao, 1)
        botao = "direito" if "direito" in acao else "esquerdo"
        if not vision.clicar(achado["x"], achado["y"], botao, vezes):
            return ToolResult(False, "Não consegui mover o mouse até o elemento.")
        rotulo = {"clique": "cliquei", "duplo_clique": "fiz duplo clique",
                  "triplo_clique": "fiz triplo clique"}.get(acao, "cliquei")
        return ToolResult(True, f"Sim senhor, {rotulo} em {alvo}.",
                          fala=f"Sim senhor, {rotulo} em {alvo}.")

    def _clicar_em_texto(self, args: Dict[str, Any]) -> ToolResult:
        texto = str(args.get("texto") or args.get("alvo") or "").strip()
        if not texto:
            return ToolResult(False, "Não disse qual texto devo clicar.")
        acao = normalize(str(args.get("acao") or "clique"))
        from . import vision
        achado = vision.achar_texto(texto) or vision.achar_ui(texto)
        if not achado:
            return ToolResult(False, f"Não encontrei o texto '{texto}' na tela.")
        vezes = 2 if "duplo" in acao else 1
        botao = "direito" if "direito" in acao else "esquerdo"
        if not vision.clicar(achado["x"], achado["y"], botao, vezes):
            return ToolResult(False, "Não consegui clicar no texto.")
        return ToolResult(True, f"Sim senhor, cliquei em '{texto}'.")

    def _digitar_texto(self, args: Dict[str, Any]) -> ToolResult:
        texto = str(args.get("texto") or args.get("mensagem") or "")
        if not texto:
            return ToolResult(False, "Não recebi o texto para digitar.")
        from . import vision
        if not vision.digitar_texto(texto):
            return ToolResult(False, "Não consegui digitar esse texto.")
        apertar = str(args.get("enter", "")).lower() in ("true", "1", "sim", "s", "yes")
        if apertar:
            vision.apertar_tecla("enter")
        return ToolResult(True, f"Sim senhor, digitei: {texto}.")

    # ---------------------------------------------------------- lembretes
    def _criar_lembrete(self, args: Dict[str, Any]) -> ToolResult:
        from .reminders import descrever_quando, parse_quando
        texto = str(args.get("texto") or args.get("lembrete") or args.get("tarefa") or "").strip()
        quando_texto = str(args.get("quando") or args.get("horario") or args.get("tempo") or "")
        if not texto:
            texto = "lembrete"
        momento = parse_quando(quando_texto)
        if momento is None:
            return ToolResult(False, "Não entendi quando devo lembrar. "
                                     "Diga por exemplo 'daqui 20 minutos' ou 'amanhã às 9'.")
        if self.lembretes is None:
            return ToolResult(False, "O serviço de lembretes não está disponível.")
        origem = ""
        canal = pessoa = ""
        notificacao = self.contexto.get("notificacao")
        if notificacao is not None:
            origem = notificacao.resumo()
            canal, pessoa = notificacao.servico, notificacao.remetente
        lembrete = self.lembretes.criar(texto, momento, origem=origem, canal=canal, pessoa=pessoa)
        quando = descrever_quando(momento)
        return ToolResult(True, f"Sim senhor, deixei um lembrete {quando}: {texto}.",
                          fala=f"Sim senhor, deixei um lembrete {quando}: {texto}.",
                          dados={"id": lembrete.id, "quando": momento.isoformat()})

    def _listar_lembretes(self, args: Dict[str, Any]) -> ToolResult:
        if self.lembretes is None:
            return ToolResult(False, "O serviço de lembretes não está disponível.")
        lembretes = self.lembretes.todos()
        if not lembretes:
            return ToolResult(True, "Não há lembretes pendentes, senhor.")
        from .reminders import descrever_quando
        lista = "; ".join(f"{descrever_quando(l.quando)}: {l.texto}" for l in lembretes[:5])
        return ToolResult(True, f"Você tem {len(lembretes)} lembrete(s), senhor: {lista}.")

    # ----------------------------------------------------------- conversas
    def _abrir_conversa(self, args: Dict[str, Any]) -> ToolResult:
        from .accounts import info_servico, link_conversa
        pessoa = str(args.get("pessoa") or args.get("nome") or args.get("alvo") or "").strip()
        servico = str(args.get("servico") or args.get("canal") or "").strip().lower()
        mensagem = str(args.get("mensagem") or args.get("texto") or "")
        if not pessoa:
            return ToolResult(False, "Não disse com quem devo falar.")

        identificador = pessoa
        rotulo_pessoa = pessoa
        if self.contas is not None:
            contato = self.contas.achar_contato(pessoa)
            if contato:
                identificador = contato.get("identificador", "")
                servico = servico or contato.get("servico", "")
                rotulo_pessoa = pessoa
        if not servico:
            servico = "whatsapp"
        link = link_conversa(servico, identificador, mensagem)
        if not link:
            return ToolResult(False, f"Não sei abrir conversa no {info_servico(servico)['label']}.")
        import webbrowser
        webbrowser.open(link)
        rotulo = info_servico(servico).get("label", servico)
        return ToolResult(True, f"Sim senhor, estou abrindo a conversa com {rotulo_pessoa} no {rotulo}.")

    def _responder_mensagem(self, args: Dict[str, Any]) -> ToolResult:
        from .accounts import info_servico, link_conversa
        texto = str(args.get("texto") or args.get("mensagem") or "").strip()
        notificacao = self.contexto.get("notificacao")
        if notificacao is None:
            return ToolResult(False, "Não tenho nenhuma mensagem pendente para responder.")
        if not texto:
            return ToolResult(False, "Não recebi o texto da resposta.")
        alvo = notificacao.identificador or notificacao.remetente

        # Se a ponte do navegador estiver conectada, ela envia a mensagem
        # direto na conversa que já está aberta (WhatsApp/Instagram/TikTok).
        ponte = self.contexto.get("ponte")
        if ponte is not None:
            try:
                if ponte.conectado:
                    ponte.enfileirar_tarefa(notificacao.servico, alvo, texto)
                    self.contexto["notificacao"] = None
                    return ToolResult(
                        True,
                        f"Sim senhor, enviei sua resposta para {notificacao.remetente} "
                        f"no {info_servico(notificacao.servico)['label']}.",
                        fala=f"Sim senhor, enviei sua resposta para "
                             f"{notificacao.remetente}.")
            except Exception:
                pass

        # Sem ponte: abre a conversa na web com a mensagem já escrita.
        link = link_conversa(notificacao.servico, alvo, texto)
        if not link:
            return ToolResult(False, f"Não consegui abrir a conversa no "
                                     f"{info_servico(notificacao.servico)['label']}.")
        import webbrowser
        webbrowser.open(link)
        self.contexto["notificacao"] = None
        return ToolResult(True, f"Sim senhor, estou abrindo a conversa com "
                                f"{notificacao.remetente} no "
                                f"{info_servico(notificacao.servico)['label']}.")

    # ------------------------------------------------- programas e índice
    def _abrir_programa(self, args: Dict[str, Any]) -> ToolResult:
        """Abre um programa: acha o ícone na tela, move o mouse e dá duplo clique.

        Se o ícone não estiver visível, usa a busca do Menu Iniciar (como o
        app original) e clica no primeiro resultado.
        """
        nome = str(args.get("nome") or args.get("alvo") or args.get("programa") or "").strip()
        if not nome:
            return ToolResult(False, "Não disse qual programa abrir.")
        from . import vision

        achado = self.indice.achar_programa(nome) if self.indice is not None else None
        if achado:
            # 1) tenta achar o ícone visível (UIA -> OCR) e clicar com o mouse
            ponto = vision.achar_ui(achado["nome"]) or vision.achar_texto(achado["nome"])
            if ponto:
                vision.clicar(ponto["x"], ponto["y"], vezes=2)
                self.contexto["ultimo_icone"] = achado["nome"]
                return ToolResult(True, f"Sim senhor, abri o {achado['nome']}.",
                                  fala=f"Sim senhor, abri o {achado['nome']}.")
            # 2) senão abre o atalho encontrado
            try:
                abrir_alvo("exe", achado["caminho"])
                return ToolResult(True, f"Sim senhor, abri o {achado['nome']}.")
            except Exception:
                pass

        # 3) último recurso: busca do Menu Iniciar (tecla Windows + digita + Enter)
        try:
            vision.apertar_tecla("win")
            time.sleep(0.6)
            vision.digitar_texto(nome)
            time.sleep(1.2)
            vision.apertar_tecla("enter")
            return ToolResult(True, f"Sim senhor, abri o {nome} pela busca do Menu Iniciar.")
        except Exception as exc:
            return ToolResult(False, f"Não consegui abrir {nome}: {exc}")

    def _criar_atalho_windows(self, args: Dict[str, Any]) -> ToolResult:
        nome = str(args.get("nome") or args.get("alvo") or args.get("programa") or "").strip()
        if not nome:
            return ToolResult(False, "Não disse qual programa criar o atalho.")
        achado = self.indice.achar_programa(nome) if self.indice is not None else None
        destino = None
        if achado:
            destino = achado["caminho"]
        else:
            from .tools import resolver_app  # atalho já resolve
            info = resolver_app(nome, self.config)
            destino = info.get("alvo") if info.get("tipo") in ("exe", "lnk") else None
        if not destino or not os.path.exists(destino):
            return ToolResult(False, f"Não encontrei o programa {nome} para criar o atalho.")
        area = os.path.join(os.path.expanduser("~"), "Desktop")
        caminho = os.path.join(area, f"{os.path.splitext(os.path.basename(destino))[0]}.lnk")
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
            atalho = shell.CreateShortCut(caminho)
            atalho.Targetpath = destino
            atalho.WorkingDirectory = os.path.dirname(destino)
            atalho.save()
            return ToolResult(True, f"Sim senhor, criei o atalho {os.path.basename(caminho)} "
                                    f"na área de trabalho.")
        except Exception as exc:
            return ToolResult(False, f"Não consegui criar o atalho: {exc}")

    def _abrir_configuracoes(self, args: Dict[str, Any]) -> ToolResult:
        try:
            if os.name == "nt":
                os.startfile("ms-settings:")  # type: ignore[attr-defined]
                return ToolResult(True, "Sim senhor, abrindo as configurações do Windows.")
            subprocess.Popen(["gnome-control-center"])
            return ToolResult(True, "Sim senhor, abrindo as configurações.")
        except Exception as exc:
            return ToolResult(False, f"Não consegui abrir as configurações: {exc}")

    def _atualizar_indice(self, args: Dict[str, Any]) -> ToolResult:
        if self.indice is None:
            return ToolResult(False, "O índice não está disponível.")
        total = self.indice.atualizar(em_segundo_plano=False)
        return ToolResult(True, f"Sim senhor, índice atualizado: {total} programas "
                                f"encontrados.")

    def _transcrever_tela(self, args: Dict[str, Any]) -> ToolResult:
        from . import vision
        tela = vision.capturar_tela()
        if tela is None:
            return ToolResult(False, "Não consegui capturar a tela.")
        pytesseract = vision._configurar_ocr()
        if pytesseract is None:
            return ToolResult(False, "O OCR (Tesseract) não está instalado.")
        try:
            texto = pytesseract.image_to_string(tela, lang="por+eng").strip()
        except Exception:
            texto = pytesseract.image_to_string(tela).strip()
        if not texto:
            return ToolResult(False, "Não encontrei texto na tela.")
        try:  # copia para a area de transferencia
            import subprocess as _sp
            _sp.run(["clip"], input=texto.encode("utf-16-le"), capture_output=True, check=False)
        except Exception:
            pass
        self.contexto["ultima_transcricao"] = texto
        return ToolResult(True, f"Transcrevi a tela: {texto[:160]}",
                          fala=f"Transcrevi a tela. O texto começa com: {texto[:120]}")

    def _extrair_arquivos(self, args: Dict[str, Any]) -> ToolResult:
        pasta = str(args.get("pasta") or "").strip()
        if not pasta:
            pasta = str(self.contexto.get("ultima_pasta") or
                        os.path.join(os.path.expanduser("~"), "Downloads"))
        if not os.path.isdir(pasta):
            return ToolResult(False, f"Não encontrei a pasta {pasta}.")
        compactados = [os.path.join(pasta, f) for f in sorted(os.listdir(pasta))
                       if f.lower().endswith((".zip", ".7z", ".rar"))]
        if not compactados:
            return ToolResult(False, f"Não há arquivos compactados em {pasta}.")
        extraidos = []
        for arquivo in compactados:
            destino = os.path.join(pasta, os.path.splitext(os.path.basename(arquivo))[0])
            try:
                if arquivo.lower().endswith(".zip"):
                    import zipfile
                    with zipfile.ZipFile(arquivo) as zip_:
                        zip_.extractall(destino)
                else:
                    import py7zr
                    with py7zr.SevenZipFile(arquivo, "r") as sete:
                        sete.extractall(destino)
                extraidos.append(os.path.basename(arquivo))
            except Exception as exc:
                self.log(f"Erro ao extrair {arquivo}: {exc}")
        if not extraidos:
            return ToolResult(False, "Não consegui extrair os arquivos.")
        return ToolResult(True, f"Sim senhor, extraí {len(extraidos)} arquivo(s) em {pasta}.")

    def _alternar_mute(self, args: Dict[str, Any]) -> ToolResult:
        callback = self.contexto.get("alternar_mute")
        if not callable(callback):
            return ToolResult(False, "Não consegui me silenciar.")
        callback()
        return ToolResult(True, "Sim senhor, me silenciei. Aperte Alt+M para me chamar de volta.")

    def _mover_mouse(self, args: Dict[str, Any]) -> ToolResult:
        alvo = str(args.get("alvo") or args.get("nome") or "").strip()
        if not alvo:
            return ToolResult(False, "Não disse para onde mover o mouse.")
        from . import vision
        achado = vision.procurar_elemento(alvo)
        if not achado:
            return ToolResult(False, f"Não encontrei '{alvo}' na tela.")
        x, y = vision.mapear_para_tela(achado["x"], achado["y"])
        vision.mover_mouse(x, y)
        return ToolResult(True, f"Sim senhor, movi o mouse até {alvo}.")

    # ------------------------------------------------------------- atalhos
    def _executar_atalho(self, args: Dict[str, Any]) -> ToolResult:
        nome = str(args.get("nome") or args.get("atalho") or "").strip()
        if not nome:
            return ToolResult(False, "Não disse qual atalho devo executar.")
        atalho = self.config.atalho(nome)
        if atalho is None:
            return ToolResult(False, f"Não tenho o atalho '{nome}'.")
        tipo = str(atalho.get("tipo") or "abrir_app")
        alvo = str(atalho.get("alvo") or "")
        if tipo in ("abrir_app", "app"):
            return self._abrir_app({"alvo": alvo})
        if tipo in ("abrir_site", "site"):
            return self._abrir_site({"url": alvo})
        if tipo == "conversa":
            return self._abrir_conversa({"pessoa": alvo})
        if tipo == "clique":
            return self._clicar_no_elemento({"alvo": alvo})
        if tipo == "comando":
            return self._executar_comando({"comando": alvo})
        if tipo in ("media", "volume", "timer"):
            return self.executar(tipo, {"acao": alvo} if tipo != "timer" else {"segundos": alvo})
        return ToolResult(False, f"Tipo de atalho desconhecido: {tipo}")
