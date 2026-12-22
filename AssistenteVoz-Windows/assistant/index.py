"""Índice de programas e arquivos do computador.

Como no app original: o assistente mantém uma lista (JSON) com

* **PROGRAMAS** — atalhos do Menu Iniciar, da Área de Trabalho e do Registro;
* **ARQUIVOS** — Downloads, Documentos e Área de Trabalho.

O índice serve para:

* abrir qualquer programa pela voz ("abra o Roblox") — e o assistente vai
  até o ícone na tela, move o mouse e dá duplo clique;
* achar arquivos pelo nome ("arquivo jogo 7z");
* preencher a lista da aba de Atalhos.

A busca é **difusa**: "aplicativo da lixeira" acha "lixeira", "you tube"
acha "youtube", "roblox" acha "Roblox Player".
"""
import difflib
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional

from .utils import normalize

PASTAS_PROGRAMAS = (
    (r"%ProgramData%\Microsoft\Windows\Start Menu\Programs", True),
    (r"%AppData%\Microsoft\Windows\Start Menu\Programs", True),
    (r"%Public%\Desktop", False),
    (r"%UserProfile%\Desktop", False),
)

PASTAS_ARQUIVOS = (
    r"%UserProfile%\Downloads",
    r"%UserProfile%\Documents",
    r"%Public%\Desktop",
    r"%UserProfile%\Desktop",
)

ARQUIVO_INDICE = "indice.json"


def pasta_dados() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.config")
    pasta = os.path.join(base, "AssistenteVoz")
    try:
        os.makedirs(pasta, exist_ok=True)
    except (OSError, NotADirectoryError):
        import tempfile
        pasta = os.path.join(tempfile.gettempdir(), "AssistenteVoz")
        try:
            os.makedirs(pasta, exist_ok=True)
        except OSError:
            pass
    return pasta


def caminho_indice() -> str:
    return os.path.join(pasta_dados(), ARQUIVO_INDICE)


def norm_busca(texto: str) -> str:
    """Normaliza para busca na tela: 'jogo.7z' = 'jogo 7z' = 'JOGO-7Z'."""
    base = normalize(texto)
    return re.sub(r"[^a-z0-9]+", " ", base).strip()


def similaridade(a: str, b: str) -> float:
    """Semelhança entre dois textos (0..1)."""
    return difflib.SequenceMatcher(None, norm_busca(a), norm_busca(b)).ratio()


def melhor_chave(alvo: str, dicionario: Dict[str, Any]) -> Optional[str]:
    """Acha a chave mais parecida com o que o usuário falou.

    Entende "aplicativo da lixeira" -> "lixeira", "you tube" -> "youtube".
    """
    if not alvo or not dicionario:
        return None
    alvo_norm = norm_busca(alvo)
    if not alvo_norm:
        return None
    # correspondência exata
    for chave in dicionario:
        if norm_busca(chave) == alvo_norm:
            return chave
    # a fala contém o nome ("aplicativo da lixeira" contem "lixeira")
    melhor, nota = None, 0.0
    for chave in dicionario:
        chave_norm = norm_busca(chave)
        if not chave_norm:
            continue
        if chave_norm in alvo_norm:
            # prefere a chave mais longa (mais específica)
            if len(chave_norm) > nota:
                melhor, nota = chave, len(chave_norm)
    if melhor and nota >= 3:
        return melhor
    # similaridade difusa
    melhor, nota = None, 0.0
    for chave in dicionario:
        atual = similaridade(alvo, chave)
        if atual > nota:
            melhor, nota = chave, atual
    if melhor and nota >= 0.62:
        return melhor
    return None


class Indice:
    """Índice de programas e arquivos (com recarga automática)."""

    def __init__(self, config=None, logger=None):
        self.config = config
        self.log = logger or (lambda msg: None)
        self.caminho = caminho_indice()
        self.programas: Dict[str, str] = {}   # nome -> caminho
        self.arquivos: Dict[str, str] = {}    # nome -> caminho
        self.atualizado_em: float = 0.0
        self._mtime_cache: float = 0.0
        self._lock = threading.RLock()
        self._thread: Optional[threading.Thread] = None
        self.carregar()

    # ------------------------------------------------------------- carga
    def carregar(self) -> None:
        """Carrega o índice salvo (se mudou desde a última leitura)."""
        try:
            if not os.path.isfile(self.caminho):
                return
            mtime = os.path.getmtime(self.caminho)
            if mtime == self._mtime_cache:
                return          # já está em memória
            with open(self.caminho, "r", encoding="utf-8") as fh:
                dados = json.load(fh)
            if isinstance(dados, dict):
                with self._lock:
                    self.programas = dict(dados.get("programas") or {})
                    self.arquivos = dict(dados.get("arquivos") or {})
                    self.atualizado_em = float(dados.get("atualizado_em") or 0)
                self._mtime_cache = mtime
        except Exception:
            pass

    def salvar(self) -> None:
        try:
            with self._lock:
                dados = {
                    "programas": self.programas,
                    "arquivos": self.arquivos,
                    "atualizado_em": time.time(),
                }
            with open(self.caminho, "w", encoding="utf-8") as fh:
                json.dump(dados, fh, ensure_ascii=False, indent=1)
            self._mtime_cache = os.path.getmtime(self.caminho)
        except Exception:
            pass

    # ------------------------------------------------------------ varredura
    def _varrer_programas(self) -> Dict[str, str]:
        encontrados: Dict[str, str] = {}
        for pasta, incluir_sub in PASTAS_PROGRAMAS:
            base = os.path.expandvars(pasta)
            if not os.path.isdir(base):
                continue
            for raiz, _dirs, arquivos in os.walk(base):
                for arquivo in arquivos:
                    if not arquivo.lower().endswith(".lnk"):
                        continue
                    nome = os.path.splitext(arquivo)[0]
                    if not nome:
                        continue
                    caminho = os.path.join(raiz, arquivo)
                    encontrados.setdefault(nome, caminho)
                if not incluir_sub:
                    break
        # Registro do Windows (Uninstall) — catches programs without a Start Menu shortcut
        try:
            import winreg
            chaves = (
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
            )
            for chave in chaves:
                try:
                    raiz = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, chave)
                except OSError:
                    continue
                with raiz:
                    indice = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(raiz, indice)
                        except OSError:
                            break
                        indice += 1
                        try:
                            with winreg.OpenKey(raiz, sub) as item:
                                nome = str(winreg.QueryValueEx(item, "DisplayName")[0])
                                caminho = str(winreg.QueryValueEx(item, "DisplayIcon")[0])
                        except OSError:
                            continue
                        if nome and caminho:
                            encontrados.setdefault(nome, caminho.split(",")[0])
        except Exception:
            pass
        return encontrados

    def _varrer_arquivos(self) -> Dict[str, str]:
        encontrados: Dict[str, str] = {}
        for pasta in PASTAS_ARQUIVOS:
            base = os.path.expandvars(pasta)
            if not os.path.isdir(base):
                continue
            try:
                for arquivo in os.listdir(base):
                    caminho = os.path.join(base, arquivo)
                    if os.path.isfile(caminho):
                        encontrados.setdefault(arquivo, caminho)
            except OSError:
                continue
        return encontrados

    def atualizar(self, em_segundo_plano: bool = True) -> int:
        """Refaz o índice. Devolve quantos programas foram encontrados."""
        def _trabalho():
            programas = self._varrer_programas()
            arquivos = self._varrer_arquivos()
            with self._lock:
                self.programas = programas
                self.arquivos = arquivos
                self.atualizado_em = time.time()
            self.salvar()
            self.log(f"Índice atualizado: {len(programas)} programas, {len(arquivos)} arquivos.")

        if em_segundo_plano:
            thread = threading.Thread(target=_trabalho, name="AssistenteVoz-Indice", daemon=True)
            thread.start()
            return -1
        _trabalho()
        with self._lock:
            return len(self.programas)

    def iniciar_em_segundo_plano(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._atualizar, name="AssistenteVoz-Indice",
                                        daemon=True)
        self._thread.start()

    # -------------------------------------------------------------- buscas
    def achar_programa(self, nome: str) -> Optional[Dict[str, str]]:
        """Acha um programa pelo nome falado (busca difusa)."""
        with self._lock:
            programas = dict(self.programas)
        chave = melhor_chave(nome, programas)
        if chave:
            return {"nome": chave, "caminho": programas[chave]}
        return None

    def achar_arquivo(self, nome: str) -> Optional[Dict[str, str]]:
        with self._lock:
            arquivos = dict(self.arquivos)
        chave = melhor_chave(nome, arquivos)
        if chave:
            return {"nome": chave, "caminho": arquivos[chave]}
        return None

    def listar_programas(self, limite: int = 50) -> List[str]:
        with self._lock:
            return sorted(self.programas.keys())[:limite]
