"""A mesa de edição de uma foto: o que a janela "Editar foto" faz, sem nada do Qt.

A foto original nunca é alterada. Cada passo guarda a imagem anterior (as figuras do Pillow não mudam
depois de prontas, então guardar é barato) e os ajustes de cor ficam separados dos pontos até salvar.
Posições e tamanhos chegam em pontos da foto.
"""
from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from . import photo_engine as engine

LARGEST = 2600  # lado maior com que se trabalha; as fotos do banco são menores
STEPS = 40
TONES = ("light", "contrast", "shadows", "highlights", "warmth", "color", "red", "clarity", "sharp")
PRESETS: dict[str, tuple[str, dict[str, int]]] = {
    "auto": ("Automático", {}),
    "carne": ("Carne fresca", {"red": 34, "contrast": 8, "clarity": 20, "light": 4}),
    "verde": ("Verdura viva", {"color": 26, "light": 6, "clarity": 18, "warmth": -4}),
    "gelado": ("Bebida gelada", {"contrast": 18, "clarity": 30, "color": 10, "warmth": -12}),
    "quente": ("Pão quentinho", {"warmth": 20, "color": 10, "light": 5, "clarity": 12}),
    "clarear": ("Clarear", {"light": 18, "shadows": 34}),
    "nitidez": ("Mais nítida", {"sharp": 60, "clarity": 20}),
}


@dataclass(frozen=True, slots=True)
class State:
    pixels: Any  # RGBA; a transparência é o recorte
    base: Any  # a original no mesmo lugar, para o pincel de restaurar
    tone: dict[str, int] = field(default_factory=dict)
    selection: Any = None  # L


class PhotoDesk:
    def __init__(self, source: Path, *, original: str | Path | None = None, progress: Callable[[float], bool] | None = None) -> None:
        """``original``: a foto de antes da primeira edição, quando ``source`` já foi editada."""
        self.source, self.progress = Path(source), progress
        self.original = Path(original) if original and Path(original).is_file() else self.source
        self.state = self._open(self.source)
        if self.original != self.source:  # foto já editada antes: o pincel de restaurar devolve a original
            first = self._open(self.original).pixels
            if first.size == self.state.pixels.size:
                self.state = replace(self.state, base=first)
        self._start = self.state.pixels
        self.recognized = False  # a última seleção do produto veio do reconhecimento novo
        self.past: list[tuple[str, State]] = []
        self.future: list[tuple[str, State]] = []

    @staticmethod
    def _open(path: Path) -> State:
        from PIL import Image, ImageOps
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGBA")
        if max(image.size) > LARGEST:
            image.thumbnail((LARGEST, LARGEST), Image.Resampling.LANCZOS)
        return State(image, image)

    # ---- Histórico ---------------------------------------------------------
    @property
    def size(self) -> tuple[int, int]:
        return self.state.pixels.size

    @property
    def changed(self) -> bool:
        return self.state.pixels is not self._start or any(self.state.tone.values())

    def _step(self, label: str, **changes: Any) -> None:
        self.past = [*self.past[-STEPS + 1:], (label, self.state)]
        self.future = []
        self.state = replace(self.state, **changes)

    def undo(self) -> str:
        if not self.past:
            return ""
        label, before = self.past.pop()
        self.future.append((label, self.state))
        self.state = before
        return label

    def redo(self) -> str:
        if not self.future:
            return ""
        label, after = self.future.pop()
        self.past.append((label, self.state))
        self.state = after
        return label

    # ---- Seleção -------------------------------------------------------------
    def _select(self, found, mode: str, label: str) -> None:
        """``mode``: nova, somar ou tirar."""
        from PIL import ImageChops
        old = self.state.selection
        if found is None:
            raise ValueError("Não achei nada para selecionar aí. Tente outro lugar ou um pincel maior.")
        if mode == "somar" and old is not None:
            found = ImageChops.lighter(old, found)
        elif mode == "tirar":
            if old is None:
                raise ValueError("Selecione alguma coisa antes de tirar um pedaço.")
            found = ImageChops.subtract(old, found)
        self._step(label, selection=found if found.getbbox() else None)

    def select_brush(self, points: list[tuple[float, float]], size: float, mode: str = "nova") -> None:
        self._select(engine.brush(self.state.pixels, _inside(points, self.size), max(2.0, size)), mode, "Selecionar com o pincel")

    def select_box(self, x0: float, y0: float, x1: float, y1: float, mode: str = "nova") -> None:
        area = _area(x0, y0, x1, y1, self.size)
        found = engine.box(self.state.pixels, area)
        self._select(found, mode, "Selecionar o objeto da caixa")

    def select_lasso(self, points: list[tuple[float, float]], mode: str = "nova") -> None:
        from PIL import Image, ImageDraw
        if len(points) < 3:
            raise ValueError("Contorne a parte que você quer selecionar.")
        k = 2
        mask = Image.new("L", (self.size[0] * k, self.size[1] * k))
        ImageDraw.Draw(mask).polygon([(x * k, y * k) for x, y in points], fill=255)
        self._select(mask.resize(self.size, Image.Resampling.BOX), mode, "Selecionar com o laço")

    def select_subject(self) -> None:
        """O produto principal. Foto já recortada: é tudo o que não é transparente."""
        alpha = self.state.pixels.getchannel("A")
        if alpha.getextrema()[0] < 20 and .04 < sum(alpha.resize((64, 64)).tobytes()) / 255 / 4096 < .96:
            self._select(alpha, "nova", "Selecionar o produto")
            return
        from . import product_cutout
        found = product_cutout.product_mask(self.state.pixels)
        self.recognized = found is not None
        if self.recognized:
            self._select(found, "nova", "Selecionar o produto")
            return
        found = engine.subject(self.state.pixels)
        if found is not None:
            found = engine.refine(self.state.pixels, found, radius=max(2.0, max(self.size) / 400))
        self._select(found, "nova", "Selecionar o produto")

    def select_invert(self) -> None:
        from PIL import Image, ImageOps
        old = self.state.selection or Image.new("L", self.size)
        self._step("Inverter a seleção", selection=ImageOps.invert(old))

    def select_none(self) -> None:
        if self.state.selection is not None:
            self._step("Limpar a seleção", selection=None)

    def select_edge(self, smooth: float = 0.0, grow: float = 0.0) -> None:
        """``smooth`` de 0 a 100 amacia a borda; ``grow`` em pontos aumenta (ou diminui) a seleção."""
        from PIL import ImageFilter
        mask = self._selected()
        if grow:
            size = 2 * min(30, round(abs(grow))) + 1
            mask = mask.filter(ImageFilter.MaxFilter(size) if grow > 0 else ImageFilter.MinFilter(size))
        if smooth:
            mask = mask.filter(ImageFilter.GaussianBlur(smooth / 100 * max(self.size) / 60))
        self._step("Ajustar a borda", selection=mask if mask.getbbox() else None)

    def _selected(self):
        if self.state.selection is None:
            raise ValueError("Selecione uma parte da foto antes.")
        return self.state.selection

    # ---- Apagar e completar ------------------------------------------------------
    def _complete(self, hole, label: str, **changes: Any) -> None:
        """Só a vizinhança do buraco vai para o motor: em foto grande, é o que deixa rápido."""
        from PIL import ImageFilter
        box = hole.getbbox()
        if box is None:
            raise ValueError("Marque o que você quer apagar.")
        pixels = self.state.pixels
        margin = max(96, round(1.1 * max(box[2] - box[0], box[3] - box[1])))
        area = (max(0, box[0] - margin), max(0, box[1] - margin), min(pixels.width, box[2] + margin), min(pixels.height, box[3] + margin))
        part = pixels.crop(area)
        # A borda do objeto e a sombra colada nele também saem.
        hard = hole.crop(area).point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(5))
        if hard.getextrema()[0] == 255:
            raise ValueError("A marca cobre a foto inteira. Deixe um pouco de fundo em volta para eu copiar.")
        done = engine.remove(part, hard, progress=self.progress)
        soft = hard.filter(ImageFilter.GaussianBlur(1.2))
        from PIL import Image, ImageChops
        result = pixels.copy()
        result.paste(Image.composite(done, part, ImageChops.lighter(soft, hard)), area[:2])
        self._step(label, pixels=result, **changes)

    def fill(self) -> None:
        self._complete(self._selected(), "Apagar e completar", selection=None)

    def heal(self, points: list[tuple[float, float]], size: float) -> None:
        self._complete(self._stroke(points, size, 0), "Apagar sujeira")

    def stamp(self, points: list[tuple[float, float]], size: float, dx: float, dy: float, soft: float = 40) -> None:
        """Carimbo: copia do ponto que está a (dx, dy) do pincel."""
        from PIL import Image, ImageChops
        pixels = self.state.pixels
        moved = Image.new("RGBA", pixels.size)
        moved.paste(pixels, (-round(dx), -round(dy)))
        mask = ImageChops.multiply(self._stroke(points, size, soft), moved.getchannel("A").point(lambda v: 255 if v else 0))
        self._step("Carimbo", pixels=Image.composite(moved, pixels, mask))

    def _stroke(self, points: list[tuple[float, float]], size: float, soft: float):
        """O caminho do pincel como máscara; ``soft`` de 0 a 100."""
        from PIL import Image, ImageDraw, ImageFilter
        if not points:
            raise ValueError("Passe o pincel na foto.")
        radius = max(1.0, size / 2)
        mask = Image.new("L", self.size)
        pen = ImageDraw.Draw(mask)
        inner = radius * (1 - .45 * soft / 100)
        for x, y in points:
            pen.ellipse((x - inner, y - inner, x + inner, y + inner), fill=255)
        for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
            pen.line((x0, y0, x1, y1), fill=255, width=max(1, round(2 * inner)))
        return mask.filter(ImageFilter.GaussianBlur(max(.6, radius * .5 * soft / 100)))

    # ---- Recorte (máscara) -----------------------------------------------------------
    def _alpha(self, alpha, label: str, **changes: Any) -> None:
        pixels = self.state.pixels.copy()
        pixels.putalpha(alpha)
        self._step(label, pixels=pixels, **changes)

    def erase(self, points: list[tuple[float, float]], size: float, soft: float = 30) -> None:
        from PIL import ImageChops
        self._alpha(ImageChops.subtract(self.state.pixels.getchannel("A"), self._stroke(points, size, soft)), "Borracha")

    def restore(self, points: list[tuple[float, float]], size: float, soft: float = 30) -> None:
        """Devolve a foto original por onde o pincel passa."""
        from PIL import Image
        self._step("Restaurar", pixels=Image.composite(self.state.base, self.state.pixels, self._stroke(points, size, soft)))

    def keep(self) -> None:
        """Só o que está selecionado continua visível."""
        from PIL import ImageChops
        self._alpha(ImageChops.multiply(self.state.pixels.getchannel("A"), self._selected()), "Deixar só a seleção", selection=None)

    def cut(self) -> None:
        from PIL import ImageChops, ImageOps
        self._alpha(ImageChops.multiply(self.state.pixels.getchannel("A"), ImageOps.invert(self._selected())), "Apagar a seleção", selection=None)

    # ---- Tamanho e giro ------------------------------------------------------------------
    def _both(self, label: str, change: Callable[[Any], Any]) -> None:
        """Muda a foto e a original juntas, para o pincel de restaurar continuar no lugar."""
        pixels = change(self.state.pixels)
        base = pixels if self.state.base is self.state.pixels else change(self.state.base)
        self._step(label, pixels=pixels, base=base, selection=None if self.state.selection is None else change(self.state.selection))

    def crop(self, x0: float, y0: float, x1: float, y1: float) -> None:
        area = _area(x0, y0, x1, y1, self.size)
        if area[2] - area[0] < 16 or area[3] - area[1] < 16:
            raise ValueError("O corte ficaria pequeno demais.")
        self._both("Cortar", lambda image: image.crop(area))

    def turn(self, right: bool = True) -> None:
        from PIL import Image
        self._both("Girar", lambda image: image.transpose(Image.Transpose.ROTATE_270 if right else Image.Transpose.ROTATE_90))

    def flip(self) -> None:
        from PIL import ImageOps
        self._both("Espelhar", ImageOps.mirror)

    def straighten(self, degrees: float) -> None:
        from PIL import Image
        if abs(degrees) < .05:
            return
        turned = max(-45.0, min(45.0, degrees))
        self._both("Endireitar", lambda image: image.rotate(-turned, Image.Resampling.BICUBIC, expand=True))

    # ---- Cor e luz --------------------------------------------------------------------------
    def tone(self, values: dict[str, float], *, keep_step: bool = True) -> None:
        """``keep_step`` falso: a pessoa ainda está arrastando o controle."""
        tone = {key: max(-100, min(100, round(float(values.get(key, self.state.tone.get(key, 0)))))) for key in TONES}
        tone = {key: value for key, value in tone.items() if value}
        if keep_step:
            self._step("Ajustar a foto", tone=tone)
        else:
            self.state = replace(self.state, tone=tone)

    def preset(self, name: str) -> None:
        if name not in PRESETS:
            raise ValueError("Ajuste desconhecido.")
        values = automatic(self.state.pixels) if name == "auto" else PRESETS[name][1]
        self.tone({**dict.fromkeys(TONES, 0), **values})

    def tone_here(self) -> None:
        """Os ajustes valem só para a seleção e passam a fazer parte da foto."""
        from PIL import Image
        mask = self._selected()
        if not self.state.tone:
            raise ValueError("Mexa primeiro em algum ajuste.")
        self._step("Ajustar só a seleção", pixels=Image.composite(toned(self.state.pixels, self.state.tone), self.state.pixels, mask), tone={})

    def back_to_start(self) -> None:
        state = self._open(self.original)
        self._step("Voltar à original", pixels=state.pixels, base=state.base, tone={}, selection=None)

    def original_picture(self, largest: int):
        from PIL import Image
        image = self._open(self.original).pixels
        image.thumbnail((largest, largest), Image.Resampling.BILINEAR)
        return image

    # ---- Resultado ------------------------------------------------------------------------------
    def picture(self, largest: int = 0):
        """A foto pronta. ``largest`` limita o lado maior, para a tela."""
        from PIL import Image
        image = self.state.pixels
        if largest and max(image.size) > largest:
            image = image.copy()
            image.thumbnail((largest, largest), Image.Resampling.BILINEAR, reducing_gap=2.0)
        return toned(image, self.state.tone)

    def marks(self, largest: int = 0):
        """A seleção como figura para pôr por cima da foto: azul claro com contorno."""
        from PIL import Image, ImageChops, ImageFilter
        mask = self.state.selection
        if mask is None:
            return None
        if largest and max(mask.size) > largest:
            mask = mask.copy()
            mask.thumbnail((largest, largest), Image.Resampling.BILINEAR)
        hard = mask.point(lambda v: 255 if v > 127 else 0)
        edge = ImageChops.difference(hard.filter(ImageFilter.MaxFilter(3)), hard)
        made = Image.new("RGBA", mask.size, (44, 110, 255, 0))
        made.putalpha(mask.point(lambda v: v * 92 // 255))
        made.paste((255, 255, 255, 255), (0, 0), edge)
        return made

    def save(self, folder: Path | None = None) -> Path:
        """Grava a foto editada, sem mexer na original. O mesmo resultado usa o mesmo arquivo."""
        image = self.picture()
        box = image.getchannel("A").point(lambda v: 255 if v > 2 else 0).getbbox()
        if box is None:
            raise ValueError("A foto ficou vazia. Desfaça o último passo ou use o pincel de restaurar.")
        folder = folder or edited_folder()
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w-]+", "-", re.sub(r"-ed-[0-9a-f]{12}$", "", self.source.stem))[:40].strip("-") or "foto"
        target = folder / f"{name}-ed-{sha256(image.tobytes() + repr(image.size).encode()).hexdigest()[:12]}.png"
        if not target.is_file():
            partial = target.with_suffix(".parte.png")
            image.save(partial, format="PNG")
            partial.replace(target)
        return target


def edited_folder() -> Path:
    """Fica junto dos dados do programa, e não no cache: limpeza de disco não pode apagar foto de encarte."""
    return Path(os.environ.get("APPDATA") or Path.home() / ".srstudio5") / "SRStudio" / "fotos-editadas"


# --------------------------------------------------------------------------
# Cor e luz
# --------------------------------------------------------------------------
def toned(image, tone: dict[str, int]):
    """Aplica os ajustes. A transparência não muda."""
    from PIL import Image, ImageChops, ImageEnhance, ImageFilter
    if not any(tone.values()):
        return image
    get = {key: tone.get(key, 0) / 100 for key in TONES}
    alpha, rgb = image.getchannel("A"), image.convert("RGB")
    if any(get[key] for key in ("light", "contrast", "shadows", "highlights", "warmth")):
        rgb = rgb.point([value for shift in (.16 * get["warmth"], .03 * get["warmth"], -.18 * get["warmth"]) for value in _curve(get, shift)])
    if get["color"]:
        rgb = ImageEnhance.Color(rgb).enhance(1 + get["color"] * (1.0 if get["color"] > 0 else .95))
    if get["red"] > 0:  # só os vermelhos ficam mais vivos: a tábua, o prato e a salada continuam iguais
        hue, saturation, _value = rgb.convert("HSV").split()
        reds = hue.point([round(255 * max(0.0, 1 - min(v, 256 - v) / 22)) for v in range(256)])
        mask = ImageChops.multiply(reds, saturation.point([min(255, round(v * 1.8)) for v in range(256)]))
        vivid = ImageEnhance.Color(rgb).enhance(1 + .55 * get["red"]).point([*(min(255, round(v * (1 + .06 * get["red"]))) for v in range(256)), *(round(v * (1 - .06 * get["red"])) for v in range(256)) ,
                                                                           *(round(v * (1 - .08 * get["red"])) for v in range(256))])
        rgb = Image.composite(vivid, rgb, mask.filter(ImageFilter.GaussianBlur(1.5)))
    if get["clarity"]:
        wide = max(4.0, max(image.size) / 45)
        rgb = rgb.filter(ImageFilter.UnsharpMask(wide, round(58 * abs(get["clarity"])), 2)) if get["clarity"] > 0 else Image.blend(rgb, rgb.filter(ImageFilter.GaussianBlur(wide / 5)), -.6 * get["clarity"])
    if get["sharp"]:
        rgb = rgb.filter(ImageFilter.UnsharpMask(1.6, round(190 * get["sharp"]), 2)) if get["sharp"] > 0 else rgb.filter(ImageFilter.GaussianBlur(-3.2 * get["sharp"]))
    made = rgb.convert("RGBA")
    made.putalpha(alpha)
    return made


def _curve(get: dict[str, float], shift: float) -> list[int]:
    """A curva de um canal de cor, de 0 a 255, sempre subindo."""
    made, last = [], 0
    for value in range(256):
        x = value / 255
        x = x ** (2 ** (-.95 * get["light"]))
        x += get["shadows"] * .42 * x * (1 - x) ** 3 * 2.2
        x += get["highlights"] * .42 * (1 - x) * x ** 3 * 2.2
        x = .5 + (x - .5) * (1 + (.85 if get["contrast"] > 0 else .7) * get["contrast"])
        x += shift * 4 * x * (1 - x) if 0 < x < 1 else 0
        last = max(last, round(255 * max(0.0, min(1.0, x))))
        made.append(last)
    return made


def automatic(image) -> dict[str, int]:
    """Luz e contraste medidos no produto, sem contar o fundo transparente nem o branco estourado."""
    small = image.copy()
    small.thumbnail((256, 256))
    gray, alpha = small.convert("L").tobytes(), small.getchannel("A").tobytes()
    values = sorted(v for v, a in zip(gray, alpha, strict=True) if a > 200 and v < 250)
    if len(values) < 50:
        return {"clarity": 12}
    low, middle, high = (values[round(share * (len(values) - 1))] for share in (.02, .5, .98))
    light = max(-25, min(35, round((118 - middle) * .42)))
    contrast = max(0, min(35, round((200 - (high - low)) * .28)))
    return {"light": light, "contrast": contrast, "shadows": 18 if low < 12 and middle < 90 else 0, "clarity": 14, "sharp": 12, "color": 6}


def _inside(points: list[tuple[float, float]], size: tuple[int, int]) -> list[tuple[float, float]]:
    found = [(float(x), float(y)) for x, y in points if 0 <= x < size[0] and 0 <= y < size[1]]
    if not found:
        raise ValueError("Passe o pincel dentro da foto.")
    return found


def _area(x0: float, y0: float, x1: float, y1: float, size: tuple[int, int]) -> tuple[int, int, int, int]:
    left, right = sorted((max(0, min(size[0], round(x0))), max(0, min(size[0], round(x1)))))
    top, bottom = sorted((max(0, min(size[1], round(y0))), max(0, min(size[1], round(y1)))))
    if right - left < 2 or bottom - top < 2:
        raise ValueError("Arraste para marcar uma área maior.")
    return left, top, right, bottom


__all__ = ["PRESETS", "TONES", "PhotoDesk", "State", "automatic", "edited_folder", "toned"]
