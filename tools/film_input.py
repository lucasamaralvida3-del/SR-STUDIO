"""Mouse e teclado de verdade no Windows, para filmar o SR Studio sendo usado."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.windll.user32

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
VK_RETURN, VK_ESCAPE = 0x0D, 0x1B


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(*items: INPUT) -> None:
    array = (INPUT * len(items))(*items)
    user32.SendInput(len(items), array, ctypes.sizeof(INPUT))


def position() -> tuple[int, int]:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def path(target: tuple[int, int], steps: int = 24) -> list[tuple[int, int]]:
    """Caminho suave do ponteiro até o alvo (começa rápido, chega devagar)."""
    x0, y0 = position()
    x1, y1 = target
    points = []
    for index in range(1, steps + 1):
        t = index / steps
        eased = 1 - (1 - t) ** 3
        points.append((round(x0 + (x1 - x0) * eased), round(y0 + (y1 - y0) * eased)))
    return points


def move(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))


def glide(target: tuple[int, int], seconds: float = .55, pump=None) -> None:
    """Leva o ponteiro até o alvo; ``pump()`` mantém a janela respondendo no caminho."""
    points = path(target, max(8, round(seconds * 40)))
    for point in points:
        move(*point)
        if pump:
            pump()
        time.sleep(seconds / len(points))


def click() -> None:
    down, up = INPUT(type=INPUT_MOUSE), INPUT(type=INPUT_MOUSE)
    down.u.mi.dwFlags, up.u.mi.dwFlags = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
    _send(down, up)


def key(vk: int) -> None:
    down, up = INPUT(type=INPUT_KEYBOARD), INPUT(type=INPUT_KEYBOARD)
    down.u.ki.wVk = up.u.ki.wVk = vk
    up.u.ki.dwFlags = KEYEVENTF_KEYUP
    _send(down, up)


def type_text(text: str, pause: float = .12, pump=None) -> None:
    for letter in text:
        down, up = INPUT(type=INPUT_KEYBOARD), INPUT(type=INPUT_KEYBOARD)
        down.u.ki.wScan = up.u.ki.wScan = ord(letter)
        down.u.ki.dwFlags = KEYEVENTF_UNICODE
        up.u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
        _send(down, up)
        end = time.time() + pause
        while time.time() < end:
            if pump:
                pump()
            time.sleep(.01)
