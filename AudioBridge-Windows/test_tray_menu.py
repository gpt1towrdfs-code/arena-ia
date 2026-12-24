"""Testes do menu da bandeja (sem Windows/display).

Substitui pystray/PIL por stubs fiéis o suficiente para pegar o bug que
fazia o menu sumir: o pystray rejeita ação de menu com mais de 2 parâmetros
(lambda icon, item, serial=...) com ValueError. O stub abaixo valida a
assinatura igual ao pystray real (`_assert_action`).
"""
import inspect
import os
import sys
import types


class MenuItem:
    def __init__(self, text, action, checked=None, radio=False, default=False,
                 visible=True, enabled=True):
        if action is not None and not isinstance(action, Menu) and callable(action):
            argcount = getattr(action, "__code__", None)
            if argcount is not None:
                n = argcount.co_argcount - (1 if inspect.ismethod(action) else 0)
                if n > 2:   # igual ao _assert_action do pystray
                    raise ValueError(f"ação de menu com {n} parâmetros: {action!r}")
        self.text = text
        self.action = action
        self.checked = checked
        self.radio = radio
        self.enabled = enabled


class Menu:
    SEPARATOR = object()

    def __init__(self, *items):
        self.items = list(items)

    def evaluated(self):
        """Igual ao pystray real: Menu(callable) é reavaliado a cada montagem."""
        if len(self.items) == 1 and not isinstance(self.items[0], MenuItem) \
                and callable(self.items[0]):
            return self.items[0]()
        return self.items


class FakeIcon:
    def __init__(self, *args, **kwargs):
        self.updates = 0

    def update_menu(self):
        self.updates += 1


fake_pystray = types.ModuleType("pystray")
fake_pystray.MenuItem = MenuItem
fake_pystray.Menu = Menu
fake_pystray.Icon = FakeIcon
sys.modules["pystray"] = fake_pystray

fake_pil = types.ModuleType("PIL")
fake_image = types.ModuleType("PIL.Image")
fake_image.new = lambda *a, **k: object()
fake_draw = types.ModuleType("PIL.ImageDraw")
fake_draw.Draw = lambda img: object()
fake_pil.Image = fake_image
fake_pil.ImageDraw = fake_draw
sys.modules["PIL"] = fake_pil
sys.modules["PIL.Image"] = fake_image
sys.modules["PIL.ImageDraw"] = fake_draw

os.environ.setdefault("LOCALAPPDATA", os.path.dirname(os.path.abspath(__file__)))

import app  # noqa: E402
from engine import AdbDevice  # noqa: E402

SAMSUNG = AdbDevice(serial="R5CT111AAAA", state="device", brand="samsung",
                    model="SM-G991B")
MOTOROLA = AdbDevice(serial="ZT53222BBBB", state="device", brand="motorola",
                     model="moto g84 5G")


class FakeCtrl:
    def __init__(self):
        self.message = "Enviando áudio para Samsung SM-G991B"
        self.devices = [SAMSUNG]
        self.selected_serial = SAMSUNG.serial

    def select_device(self, serial):
        self.selected_serial = serial

    def is_connected(self):
        return True


def make_tray(ctrl):
    tray = object.__new__(app.TrayApp)   # não roda __init__ (sem ícone real)
    tray.ctrl = ctrl
    tray.icon = FakeIcon()
    return tray


def submenu_of(menu):
    cel = next(i for i in menu.items
               if isinstance(i, MenuItem) and i.text == "Celular (USB)")
    return cel.action


def texts(menu_items):
    return [i.text for i in menu_items if isinstance(i, MenuItem)]


def test_menu_monta_com_aparelhos_prontos():
    # Regressão: montar o menu com aparelhos prontos não pode levantar
    # ValueError (era o que derrubava o menu inteiro no Windows).
    tray = make_tray(FakeCtrl())
    tray.ctrl.devices = [SAMSUNG, MOTOROLA]
    menu = tray._build_menu()
    items = submenu_of(menu).evaluated()
    assert "Samsung SM-G991B" in texts(items), texts(items)
    assert "Motorola moto g84 5G" in texts(items), texts(items)
    assert any("2 celulares" in t for t in texts(items)), texts(items)
    print("menu monta com 2 aparelhos prontos OK")


def test_clique_seleciona_e_marcado_acompanha():
    ctrl = FakeCtrl()
    ctrl.devices = [SAMSUNG, MOTOROLA]
    tray = make_tray(ctrl)
    items = submenu_of(tray._build_menu()).evaluated()
    moto = next(i for i in items if isinstance(i, MenuItem)
                and i.text == "Motorola moto g84 5G")
    samsung = next(i for i in items if isinstance(i, MenuItem)
                   and i.text == "Samsung SM-G991B")
    assert samsung.checked(samsung) is True and moto.checked(moto) is False
    assert moto.radio is True and samsung.radio is True
    moto.action(tray.icon, moto)
    assert ctrl.selected_serial == MOTOROLA.serial, ctrl.selected_serial
    assert moto.checked(moto) is True
    print("clique troca a seleção e o marcado acompanha OK")


def test_segundo_celular_aparece_sem_reconstruir_menu():
    ctrl = FakeCtrl()
    tray = make_tray(ctrl)
    sub = submenu_of(tray._build_menu())       # menu montado com 1 aparelho
    assert texts(sub.evaluated()) == ["Samsung SM-G991B"]
    ctrl.devices.append(MOTOROLA)              # pluga o segundo depois
    assert "Motorola moto g84 5G" in texts(sub.evaluated()), texts(sub.evaluated())
    ctrl.devices = []
    assert texts(sub.evaluated()) == ["Nenhum celular detectado"]
    print("lista do submenu atualiza sem reconstruir o menu OK")


def test_nao_autorizado_aparece_desabilitado():
    ctrl = FakeCtrl()
    ctrl.devices = [SAMSUNG, AdbDevice(serial="P3", state="unauthorized",
                                       brand="google", model="Pixel 8 Pro")]
    tray = make_tray(ctrl)
    items = submenu_of(tray._build_menu()).evaluated()
    pixel = next(i for i in items if isinstance(i, MenuItem) and "Pixel 8 Pro" in i.text)
    assert pixel.enabled is False and "não autorizado" in pixel.text, pixel.text
    print("não autorizado aparece desabilitado OK")


if __name__ == "__main__":
    test_menu_monta_com_aparelhos_prontos()
    test_clique_seleciona_e_marcado_acompanha()
    test_segundo_celular_aparece_sem_reconstruir_menu()
    test_nao_autorizado_aparece_desabilitado()
    print("TODOS OS TESTES DO MENU DA BANDEJA PASSARAM")
