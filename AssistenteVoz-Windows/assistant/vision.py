"""Visão do computador: clicar em qualquer coisa falando o nome.

É a funcionalidade do Assistente de Voz original:

1. **Pasta `modelos`** — você coloca ali um print recortado (PNG) de um botão,
   ícone ou menu. O nome do arquivo vira o comando:
   `firefox.png` -> "duplo clique no firefox",
   `lixeira.png` -> "clicar na lixeira".
   O Jarvis procura o desenho na tela (várias escalas, para funcionar em
   monitores com DPI/zoom diferentes) e clica no lugar.
2. **Texto na tela** — para menus e textos que já estão escritos, o OCR
   (Tesseract) ou a automação de interface (UIA) acham o elemento e clicam.
3. **Digitar** — o Jarvis também pode digitar um texto para você.
"""
import ctypes
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from .utils import normalize, similarity

# --------------------------------------------------------------------------
# Pasta de modelos
# --------------------------------------------------------------------------
def pasta_modelos() -> str:
    """Pasta `modelos` (mesma pasta do executável)."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "modelos")


def listar_modelos() -> List[str]:
    """Nomes dos modelos disponíveis (sem extensão)."""
    pasta = pasta_modelos()
    if not os.path.isdir(pasta):
        return []
    nomes = []
    for arquivo in sorted(os.listdir(pasta)):
        if arquivo.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
            nomes.append(os.path.splitext(arquivo)[0])
    return nomes


def achar_modelo(nome: str) -> Optional[str]:
    """Descobre o arquivo de imagem que casa com o nome falado."""
    if not nome:
        return None
    modelos = listar_modelos()
    if not modelos:
        return None
    alvo = normalize(nome)
    for modelo in modelos:
        if normalize(modelo) == alvo:
            return modelo
    melhor, nota = None, 0.0
    for modelo in modelos:
        atual = similarity(alvo, modelo)
        if atual > nota:
            melhor, nota = modelo, atual
    if melhor and nota >= 0.5:
        return melhor
    return None


# --------------------------------------------------------------------------
# Captura de tela
# --------------------------------------------------------------------------
def capturar_tela() -> Optional[Any]:
    """Captura a tela principal como imagem PIL (ou None)."""
    try:
        from PIL import ImageGrab
        return ImageGrab.grab()
    except Exception:
        pass
    try:  # reserva: sem PIL, usa ctypes + GDI (não implementado aqui)
        return None
    except Exception:
        return None


# --------------------------------------------------------------------------
# Mouse e teclado (via ctypes, sem dependências extras)
# --------------------------------------------------------------------------
class _Teclado(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _Entrada(ctypes.Structure):
    class _Uniao(ctypes.Union):
        _fields_ = [("ki", _Teclado), ("mi", _Mouse)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _Uniao)]


def _user32():
    if sys.platform != "win32":
        return None
    try:
        return ctypes.windll.user32
    except Exception:
        return None


MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
INPUT_KEYBOARD, INPUT_MOUSE = 1, 0

# Calibração captura -> mouse (DPI/zoom do Windows)
_CALIBRACAO = {"escala_x": 1.0, "escala_y": 1.0, "desloc_x": 0.0, "desloc_y": 0.0}
DURACAO_MOVIMENTO_MOUSE = 0.35

# Bloqueio global (mute total / Alt+M): impede mouse, clique, digitação e teclas.
_BLOQUEADO = {"ativo": False}


def set_bloqueado(ativo: bool) -> None:
    """Liga/desliga o bloqueio das ações de mouse e teclado."""
    _BLOQUEADO["ativo"] = bool(ativo)


def bloqueado() -> bool:
    return bool(_BLOQUEADO["ativo"])


def calibrar_tela(escala_x: float = 1.0, escala_y: float = 1.0,
                  desloc_x: float = 0.0, desloc_y: float = 0.0) -> None:
    """Ajusta o mapeamento entre a captura de tela e o mouse (DPI/zoom)."""
    _CALIBRACAO.update({"escala_x": float(escala_x) or 1.0, "escala_y": float(escala_y) or 1.0,
                        "desloc_x": float(desloc_x), "desloc_y": float(desloc_y)})


def mapear_para_tela(x: float, y: float) -> Tuple[int, int]:
    """Converte um ponto da captura para o espaço de coordenadas do mouse."""
    escala_x = _CALIBRACAO["escala_x"]
    escala_y = _CALIBRACAO["escala_y"]
    return (int(x * escala_x + _CALIBRACAO["desloc_x"]),
            int(y * escala_y + _CALIBRACAO["desloc_y"]))


def _ease_out_quad(t: float) -> float:
    return 1 - (1 - t) * (1 - t)


def mover_mouse(x: int, y: int, duracao: float = DURACAO_MOVIMENTO_MOUSE) -> bool:
    """Move o mouse de forma suave até o destino (como o app original)."""
    if bloqueado():
        return False
    user32 = _user32()
    if user32 is None:
        return False
    try:
        inicio = time.monotonic()
        try:
            x_atual, y_atual = user32.GetCursorPos(0) if False else (0, 0)
        except Exception:
            x_atual, y_atual = 0, 0
        try:
            class _PONTO(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            ponto = _PONTO()
            user32.GetCursorPos(ctypes.byref(ponto))
            x_atual, y_atual = ponto.x, ponto.y
        except Exception:
            pass
        duracao = max(0.05, float(duracao))
        while True:
            agora = time.monotonic()
            t = min(1.0, (agora - inicio) / duracao)
            fator = _ease_out_quad(t)
            user32.SetCursorPos(int(x_atual + (x - x_atual) * fator),
                                int(y_atual + (y - y_atual) * fator))
            if t >= 1.0:
                break
            time.sleep(0.015)
        return True
    except Exception:
        return False


def digitar_texto(texto: str) -> bool:
    """Digita um texto (usando envio de caracteres Unicode)."""


def clicar(x: int, y: int, botao: str = "esquerdo", vezes: int = 1) -> bool:
    """Move o mouse (suave) até o ponto e clica."""
    if bloqueado():
        return False
    user32 = _user32()
    if user32 is None:
        return False
    try:
        x_mouse, y_mouse = mapear_para_tela(x, y)
        if not mover_mouse(x_mouse, y_mouse):
            user32.SetCursorPos(x_mouse, y_mouse)
        time.sleep(0.05)
        if botao == "direito":
            baixo, alto = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        else:
            baixo, alto = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        for _ in range(max(1, vezes)):
            user32.mouse_event(baixo, 0, 0, 0, 0)
            time.sleep(0.03)
            user32.mouse_event(alto, 0, 0, 0, 0)
            time.sleep(0.04)
        return True
    except Exception:
        return False


def digitar_texto(texto: str) -> bool:
    """Digita um texto (usando envio de caracteres Unicode)."""
    if bloqueado():
        return False
    user32 = _user32()
    if user32 is None or not texto:
        return False
    try:
        for caractere in texto:
            codigo = ord(caractere)
            entrada = _Entrada()
            entrada.type = INPUT_KEYBOARD
            entrada.ki = _Teclado(0, codigo, KEYEVENTF_UNICODE, 0, None)
            user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_Entrada))
            entrada.ki = _Teclado(0, codigo, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)
            user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_Entrada))
            time.sleep(0.005)
        return True
    except Exception:
        return False


def apertar_tecla(tecla: str = "enter") -> bool:
    """Aperta uma tecla especial (enter, tab, esc, win...)."""
    if bloqueado():
        return False
    user32 = _user32()
    if user32 is None:
        return False
    teclas = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08,
              "win": 0x5B, "windows": 0x5B, "del": 0x2E}
    vk = teclas.get((tecla or "").lower())
    if vk is None:
        return False
    try:
        user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.04)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# Encontrar elementos na tela
# --------------------------------------------------------------------------
def _cv2():
    try:
        import cv2
        return cv2
    except Exception:
        return None


def _numpy():
    try:
        import numpy
        return numpy
    except Exception:
        return None


def achar_imagem(modelo: str, escala_min: float = 0.75, escala_max: float = 1.35,
                 limiar: float = 0.78) -> Optional[Dict[str, Any]]:
    """Procura a imagem de referência na tela. Devolve o retângulo achado."""
    cv2 = _cv2()
    numpy = _numpy()
    if cv2 is None or numpy is None:
        return None
    caminho = os.path.join(pasta_modelos(), f"{modelo}.png")
    if not os.path.isfile(caminho):
        for extensao in (".jpg", ".jpeg", ".bmp"):
            alternativa = os.path.join(pasta_modelos(), f"{modelo}{extensao}")
            if os.path.isfile(alternativa):
                caminho = alternativa
                break
        else:
            return None
    tela = capturar_tela()
    if tela is None:
        return None
    try:
        imagem_tela = cv2.cvtColor(numpy.array(tela), cv2.COLOR_RGB2GRAY)
        referencia = cv2.imread(caminho, cv2.IMREAD_GRAYSCALE)
        if referencia is None or referencia.size == 0:
            return None
        altura, largura = referencia.shape
        melhor = None
        passos = [escala_min + (escala_max - escala_min) * i / 6 for i in range(7)]
        for escala in passos:
            novo_a = max(8, int(altura * escala))
            novo_l = max(8, int(largura * escala))
            if novo_a >= imagem_tela.shape[0] or novo_l >= imagem_tela.shape[1]:
                continue
            redimensionada = cv2.resize(referencia, (novo_l, novo_a))
            resultado = cv2.matchTemplate(imagem_tela, redimensionada, cv2.TM_CCOEFF_NORMED)
            _min, maximo, _minl, maxl = cv2.minMaxLoc(resultado)
            if maximo >= limiar and (melhor is None or maximo > melhor["confianca"]):
                melhor = {
                    "x": int(maxl[0]), "y": int(maxl[1]),
                    "largura": int(novo_l), "altura": int(novo_a),
                    "confianca": float(maximo),
                }
        if melhor:
            melhor["x"] += melhor["largura"] // 2
            melhor["y"] += melhor["altura"] // 2
        return melhor
    except Exception:
        return None


def caminho_tesseract() -> Optional[str]:
    """Procura o executável do Tesseract (OCR)."""
    import shutil
    candidatos = []
    ambiente = os.environ.get("TESSERACT_CMD")
    if ambiente:
        candidatos.append(ambiente)
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidatos.append(os.path.join(base, "tesseract", "tesseract.exe"))
    candidatos.append(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    candidatos.append(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")
    for caminho in candidatos:
        if caminho and os.path.isfile(caminho):
            return caminho
    achado = shutil.which("tesseract")
    return achado


def _configurar_ocr():
    """Aponta o pytesseract para o Tesseract instalado (se houver)."""
    try:
        import pytesseract
    except Exception:
        return None
    caminho = caminho_tesseract()
    if caminho:
        try:
            pytesseract.pytesseract.tesseract_cmd = caminho
        except Exception:
            pass
    return pytesseract


def ocr_disponivel() -> bool:
    """True se existe OCR (Tesseract) para ler o texto da tela."""
    pytesseract = _configurar_ocr()
    if pytesseract is None:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def achar_texto(texto: str) -> Optional[Dict[str, Any]]:
    """Procura um texto na tela (OCR) e devolve o retângulo."""
    if not texto:
        return None
    tela = capturar_tela()
    if tela is None:
        return None
    pytesseract = _configurar_ocr()
    if pytesseract is None:
        return None
    try:
        from pytesseract import Output
    except Exception:
        return None
    try:
        dados = pytesseract.image_to_data(tela, lang="por+eng", output_type=Output.DICT)
    except Exception:
        try:
            dados = pytesseract.image_to_data(tela, output_type=Output.DICT)
        except Exception:
            return None
    palavras = list(zip(dados.get("text", []), dados.get("left", []), dados.get("top", []),
                        dados.get("width", []), dados.get("height", []),
                        dados.get("conf", [])))
    alvo = normalize(texto)
    melhor = None
    for i, (palavra, x, y, w, h, conf) in enumerate(palavras):
        if not palavra:
            continue
        if normalize(palavra) == alvo:
            return {"x": int(x + w / 2), "y": int(y + h / 2), "largura": int(w),
                    "altura": int(h), "confianca": 0.95}
        # frase de 2 palavras
        if i + 1 < len(palavras) and palavras[i + 1][0]:
            dupla = normalize(f"{palavra} {palavras[i + 1][0]}")
            if dupla == alvo:
                x2, w2 = palavras[i + 1][1], palavras[i + 1][3]
                return {"x": int((x + x2 + w2) / 2), "y": int(y + h / 2),
                        "largura": int(x2 + w2 - x), "altura": int(h), "confianca": 0.9}
    # Último recurso: melhor semelhança entre as palavras da tela.
    for palavra, x, y, w, h, conf in palavras:
        if not palavra:
            continue
        nota = similarity(alvo, palavra)
        if nota >= 0.8 and (melhor is None or nota > melhor["confianca"]):
            melhor = {"x": int(x + w / 2), "y": int(y + h / 2), "largura": int(w),
                      "altura": int(h), "confianca": nota}
    return melhor


def achar_ui(texto: str) -> Optional[Dict[str, Any]]:
    """Procura um elemento pelo nome usando automação de interface (UIA)."""
    try:
        import uiautomation as auto
    except Exception:
        return None
    try:
        auto.SetGlobalSearchTimeout(1.0)
        controle = auto.GetFocusedControl()
        if not controle:
            return None
        alvo = normalize(texto)
        for item in controle.GetDescendants():
            nome = (item.Name or "").strip()
            if not nome:
                continue
            if normalize(nome) == alvo or similarity(alvo, normalize(nome)) >= 0.85:
                caixa = item.BoundingRectangle
                return {"x": int((caixa.left + caixa.right) / 2),
                        "y": int((caixa.top + caixa.bottom) / 2),
                        "largura": int(caixa.right - caixa.left),
                        "altura": int(caixa.bottom - caixa.top),
                        "confianca": 0.9, "elemento": nome}
    except Exception:
        return None
    return None


def procurar_elemento(alvo: str, preferir_modelo: bool = True) -> Optional[Dict[str, Any]]:
    """Procura o elemento na tela: modelo (imagem) -> UIA -> OCR."""
    if preferir_modelo:
        modelo = achar_modelo(alvo)
        if modelo:
            achado = achar_imagem(modelo)
            if achado:
                achado["origem"] = f"modelo:{modelo}"
                return achado
    achado = achar_ui(alvo)
    if achado:
        achado["origem"] = "interface"
        return achado
    achado = achar_texto(alvo)
    if achado:
        achado["origem"] = "texto na tela"
        return achado
    return None


def capacidades() -> Dict[str, bool]:
    """O que está disponível neste computador (para a aba de diagnóstico)."""
    return {
        "opencv": _cv2() is not None,
        "ocr": ocr_disponivel(),
        "interface": _pode_uia(),
        "modelos": len(listar_modelos()) > 0,
    }


def _pode_uia() -> bool:
    try:
        import uiautomation  # noqa: F401
        return True
    except Exception:
        return False
