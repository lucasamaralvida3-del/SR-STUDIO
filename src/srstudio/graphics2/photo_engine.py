"""Motor de foto: seleção inteligente e remoção de objeto.

Os algoritmos são do PhotoCraft (https://github.com/storytold/photocraft, MIT ou Apache-2.0), compilados
a partir de ``native/foto``. A biblioteca é pequena, não baixa nada e roda só neste computador. Sem ela,
``available()`` devolve ``False`` e as ferramentas que dependem dela ficam desligadas; o resto funciona.
"""
from __future__ import annotations

import ctypes
import os
import sys
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

VERSION = 104
NAMES = {"win32": "sr_foto.dll", "darwin": "libsr_foto.dylib"}
_Progress = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_float)


class EngineMissing(RuntimeError):
    """O motor de foto não veio nesta instalação."""


class Cancelled(RuntimeError):
    """A pessoa pediu para parar."""


def library_path() -> Path:
    chosen = os.environ.get("SR_STUDIO_FOTO_LIB")
    return Path(chosen) if chosen else Path(__file__).with_name("native") / NAMES.get(sys.platform, "libsr_foto.so")


@lru_cache(maxsize=1)
def _library():
    path = library_path()
    if not path.is_file():
        return None
    try:
        found = ctypes.CDLL(str(path))
        found.sr_foto_version.restype = ctypes.c_int32
        if found.sr_foto_version() != VERSION:
            return None
        u32, i32, f32, data = ctypes.c_uint32, ctypes.c_int32, ctypes.c_float, ctypes.c_char_p
        for name, arguments in (("remove", (u32, u32, ctypes.c_void_p, data, ctypes.c_uint64, _Progress)), ("brush", (u32, u32, data, ctypes.c_void_p, u32, f32, ctypes.c_void_p)),
                                ("object", (u32, u32, data, i32, i32, i32, i32, ctypes.c_void_p)), ("subject", (u32, u32, data, ctypes.c_void_p)),
                                ("refine", (u32, u32, data, ctypes.c_void_p, f32, f32, f32, f32))):
            call = getattr(found, f"sr_foto_{name}")
            call.restype, call.argtypes = i32, arguments
        return found
    except (OSError, AttributeError):
        return None


def available() -> bool:
    return _library() is not None


def _need():
    found = _library()
    if found is None:
        raise EngineMissing("Esta ferramenta não veio nesta instalação. Atualize o SR Studio.")
    return found


def _checked(code: int) -> bool:
    """``True`` se achou algo. Erro do motor vira uma mensagem que dá para entender."""
    if code == -3:
        raise Cancelled("Cancelado.")
    if code < 0:
        raise RuntimeError("Não consegui processar esta foto.")
    return code == 1


def _mask(size: tuple[int, int], call: Callable[[ctypes.Array], int]):
    from PIL import Image
    out = ctypes.create_string_buffer(size[0] * size[1])
    return Image.frombytes("L", size, out.raw) if _checked(call(out)) else None


def remove(image, hole, *, seed: int = 1, progress: Callable[[float], bool] | None = None):
    """Apaga o que está marcado em ``hole`` (L, branco = apagar) e completa com o que há em volta."""
    from PIL import Image
    call = _need().sr_foto_remove
    pixels = ctypes.create_string_buffer(image.tobytes(), image.width * image.height * 4)
    tell = _Progress(lambda share: 1 if progress is None or progress(float(share)) else 0)
    if not _checked(call(image.width, image.height, pixels, hole.tobytes(), seed, tell)):
        return image
    return Image.frombytes("RGBA", image.size, pixels.raw)


def brush(image, points: list[tuple[float, float]], size: float):
    """Pincel inteligente: cresce a partir do traço até a borda do objeto."""
    path = (ctypes.c_float * (len(points) * 2))(*(value for point in points for value in point))
    return _mask(image.size, lambda out: _need().sr_foto_brush(*image.size, image.tobytes(), path, len(points), float(size), out))


def box(image, area: tuple[int, int, int, int]):
    return _mask(image.size, lambda out: _need().sr_foto_object(*image.size, image.tobytes(), *area, out))


def subject(image):
    return _mask(image.size, lambda out: _need().sr_foto_subject(*image.size, image.tobytes(), out))


def refine(image, mask, *, radius: float = 4.0, smooth: float = 0.0, feather: float = 0.0, shift: float = 0.0):
    """Encaixa a borda da máscara no desenho da foto."""
    from PIL import Image
    data = ctypes.create_string_buffer(mask.tobytes(), mask.width * mask.height)
    _checked(_need().sr_foto_refine(*image.size, image.tobytes(), data, radius, smooth, feather, shift))
    return Image.frombytes("L", mask.size, data.raw)


__all__ = ["Cancelled", "EngineMissing", "available", "box", "brush", "refine", "remove", "subject"]
