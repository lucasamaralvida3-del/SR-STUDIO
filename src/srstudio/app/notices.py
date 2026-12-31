"""Notificações do SR Studio no visual do estúdio (aprovado no conceito da Beta 1.13).

- ``ToastManager``: o cartão azul-marinho que entra pela direita, com o quadradinho colorido,
  o título em Anton e a barrinha que vai acabando até ele sumir.
- ``ToastManager.welcome``: a boas-vindas depois do login ("BOA TARDE, LUCAS!").
- ``NoticeBook``: guarda as últimas 50 notificações de cada usuário neste PC, para o sininho.
- ``Bell`` e ``NoticePanel``: o sininho da barra de cima e o painel das notificações recentes.

Tudo é desenhado com o Pillow, porque o Tk não enxerga as letras do programa.
"""
from __future__ import annotations

import json
import math
import re
import time
import tkinter as tk
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont, ImageTk

from srstudio.app import shell_look as shell
from srstudio.app.sounds import Sounder

NAVY = shell.NAVY
NAVY_LINE = shell.NAVY_ACTIVE
ITEM_HOVER = shell.NAVY_ACTIVE
TEXT_BODY = shell.TEXT_CARD
TEXT_SOFT = shell.TEXT_SOFT
TEXT_DAY = shell.TEXT_SECTION
CLOSE = "#8FA2CF"
UNREAD_DOT = shell.BRAND
LINK = "#8EA2FF"
SEVEN = tuple(color for _icon, color in shell.OPENING_TILES)
LIMIT = 50
NOBODY = "este-pc"  # o caderno enquanto ninguém entrou


@dataclass(frozen=True, slots=True)
class Tone:
    title: str
    color: str
    title_color: str
    icon: str


TONES = {
    "success": Tone("PRONTO", "#16A34A", "#4ADE80", "ok"),
    "info": Tone("AVISO", "#2C4BFA", "#8EA2FF", "info"),
    "warning": Tone("ATENÇÃO", "#F97316", "#FDBA74", "warn"),
    "danger": Tone("NÃO DEU CERTO", "#E5322D", "#FCA5A5", "no"),
    "welcome": Tone("BOAS-VINDAS", "#2C4BFA", "#FFFFFF", "hi"),
}


def tone_of(name: str) -> Tone:
    return TONES.get(name, TONES["info"])


def greeting(hour: int) -> str:
    if 5 <= hour < 12:
        return "BOM DIA"
    if 12 <= hour < 18:
        return "BOA TARDE"
    return "BOA NOITE"


def welcome_title(name: str, hour: int) -> str:
    first = (name or "").strip().split(" ")[0]
    return f"{greeting(hour)}, {first.upper()}!" if first else f"{greeting(hour)}!"


# --------------------------------------------------------------------------
# O caderno das notificações recentes
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Notice:
    tone: str
    text: str
    at: str
    title: str = ""
    seen: bool = False

    @property
    def when(self) -> datetime:
        try:
            return datetime.fromisoformat(self.at)
        except ValueError:
            return datetime.now()

    @property
    def heading(self) -> str:
        return self.title or tone_of(self.tone).title


def person_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or NOBODY


@dataclass
class NoticeBook:
    """As últimas notificações de quem está usando o SR Studio, a mais nova primeiro."""

    folder: Path | None = None
    person: str = NOBODY
    items: list[Notice] = field(default_factory=list)
    on_change: Callable[[], None] | None = None

    @property
    def path(self) -> Path | None:
        return None if self.folder is None else self.folder / f"{self.person}.json"

    def use(self, person: str) -> None:
        """Troca para o caderno de outra pessoa (depois do login). O que foi avisado antes do login vai junto."""
        # Só o de antes do login não tem dono: o aviso de quem saiu é de quem saiu.
        before = [item for item in self.items if not item.seen] if self.person == NOBODY else []
        self.person = person_slug(person)
        self.items = self._load()
        known = {(item.at, item.text) for item in self.items}
        self.items = [item for item in before if (item.at, item.text) not in known] + self.items
        self._trim_and_save()

    def leave(self) -> None:
        """A pessoa saiu: o que chegar na tela de login é de quem entrar."""
        self.person, self.items = NOBODY, []
        if self.on_change is not None:
            self.on_change()

    def add(self, tone: str, text: str, *, title: str = "", now: datetime | None = None) -> Notice:
        notice = Notice(tone=tone, text=str(text), at=(now or datetime.now()).isoformat(timespec="seconds"), title=title)
        self.items.insert(0, notice)
        self._trim_and_save()
        return notice

    @property
    def unseen(self) -> int:
        return sum(1 for item in self.items if not item.seen)

    def mark_seen(self) -> None:
        if any(not item.seen for item in self.items):
            for item in self.items:
                item.seen = True
            self._trim_and_save()

    def clear(self) -> None:
        self.items = []
        self._trim_and_save()

    def groups(self, today: datetime | None = None) -> list[tuple[str, list[Notice]]]:
        """Separa por dia: Hoje, Ontem, o dia da semana (até 6 dias) ou a data."""
        today = (today or datetime.now()).date()
        result: list[tuple[str, list[Notice]]] = []
        for item in self.items:
            label = day_label(item.when.date(), today)
            if result and result[-1][0] == label:
                result[-1][1].append(item)
            else:
                result.append((label, [item]))
        return result

    def _load(self) -> list[Notice]:
        path = self.path
        if path is None or not path.is_file():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return [Notice(**{key: entry[key] for key in ("tone", "text", "at", "title", "seen") if key in entry})
                    for entry in raw.get("items", []) if isinstance(entry, dict) and entry.get("text")][:LIMIT]
        except (OSError, ValueError, TypeError, AttributeError):
            return []

    def _trim_and_save(self) -> None:
        del self.items[LIMIT:]
        path = self.path
        if path is not None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps({"items": [asdict(item) for item in self.items]}, ensure_ascii=False), encoding="utf-8")
                temp.replace(path)
            except OSError:
                pass  # o sininho é ajuda, não pode atrapalhar quem está trabalhando
        if self.on_change is not None:
            self.on_change()


WEEKDAYS = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")


def day_label(day, today) -> str:
    gap = (today - day).days
    if gap <= 0:
        return "Hoje"
    if gap == 1:
        return "Ontem"
    if gap < 7:
        return WEEKDAYS[day.weekday()]
    return day.strftime("%d/%m/%Y")


# --------------------------------------------------------------------------
# Desenho
# --------------------------------------------------------------------------
def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


@lru_cache(maxsize=16)
def _face(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = {"title": "SRAnton-Regular.ttf", "body": "SRBarlow-Regular.ttf"}
    paths = [shell.fonts_dir() / names[kind], shell.brand_dir().parent / "fonts" / names[kind]]
    if kind == "body":  # a mesma letra do resto do programa no Windows; a Barlow fica de reserva
        windir = Path(__import__("os").environ.get("WINDIR", "C:/Windows")) / "Fonts"
        paths = [windir / "segoeui.ttf", windir / "SegoeUI.ttf", *paths]
    for path in paths:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:  # Pillow antigo
        return ImageFont.load_default()


def wrap(text: str, face, width: int, lines: int = 4) -> list[str]:
    words, rows, row = str(text).split(), [], ""
    for word in words:
        trial = f"{row} {word}".strip()
        if face.getlength(trial) <= width or not row:
            row = trial
        else:
            rows.append(row)
            row = word
    if row:
        rows.append(row)
    if len(rows) > lines:
        rows = rows[:lines]
        while rows[-1] and face.getlength(rows[-1] + "…") > width:
            rows[-1] = rows[-1][:-1]
        rows[-1] = rows[-1].rstrip() + "…"
    return rows


def _icon(name: str, size: int, color: str = "#FFFFFF") -> Image.Image:
    """Os ícones brancos dos quadradinhos, desenhados em 4x e reduzidos (bordas lisas)."""
    s = size * 4
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    w = max(4, round(s * .1))
    ink = (*_rgb(color), 255)

    def p(x: float, y: float) -> tuple[float, float]:
        return x * s / 24, y * s / 24

    if name == "ok":
        d.line([p(5, 12.5), p(9.5, 17), p(19, 7)], fill=ink, width=w, joint="curve")
    elif name == "info":
        d.ellipse([p(2.5, 2.5), p(21.5, 21.5)], outline=ink, width=w)
        d.line([p(12, 11), p(12, 17)], fill=ink, width=w)
        d.ellipse([p(10.6, 5.8), p(13.4, 8.6)], fill=ink)
    elif name == "warn":
        d.line([p(12, 3), p(2, 21), p(22, 21), p(12, 3)], fill=ink, width=w, joint="curve")
        d.line([p(12, 10), p(12, 15)], fill=ink, width=w)
        d.ellipse([p(10.6, 17), p(13.4, 19.8)], fill=ink)
    elif name == "no":
        d.line([p(6, 6), p(18, 18)], fill=ink, width=w)
        d.line([p(18, 6), p(6, 18)], fill=ink, width=w)
    elif name == "hi":
        d.line([p(5, 12), p(10, 17), p(19, 7)], fill=ink, width=w, joint="curve")
        d.line([p(3, 5), p(3, 5)], fill=ink, width=w)
    elif name == "bell":
        d.line([p(10, 21), p(14, 21)], fill=ink, width=w)
        d.arc([p(6, 2), p(18, 14)], 180, 360, fill=ink, width=w)
        d.line([p(6, 8), p(6, 13), p(3, 17), p(21, 17), p(18, 13), p(18, 8)], fill=ink, width=w, joint="curve")
    # pontas redondas
    return image.resize((size, size), Image.LANCZOS)


def _tile(color: str, icon: str, size: int) -> Image.Image:
    tile = shell.rounded(size, size, max(3, round(size * .28)), (*_rgb(color), 255))
    mark = _icon(icon, round(size * .54))
    tile.alpha_composite(mark, ((size - mark.width) // 2, (size - mark.height) // 2))
    return tile


def _card(width: int, height: int, radius: int, under: str) -> Image.Image:
    """O fundo azul-marinho com cantos redondos, sobre a cor que fica atrás (para a transparência)."""
    base = Image.new("RGBA", (width, height), (*_rgb(under), 255))
    # Bordas sem suavizar: no Windows a cor de trás fica transparente e o canto sai limpo, sem pontinhos.
    ImageDraw.Draw(base).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=(*_rgb(NAVY), 255))
    return base


TOAST_W = 400
WELCOME_W = 430
CLOSE_BOX = 30


@dataclass(slots=True)
class Drawn:
    image: Image.Image
    bar: tuple[int, int, int, int]  # onde fica a barrinha do tempo
    close: tuple[int, int, int, int]
    bar_colors: tuple[str, ...]


def toast_drawing(tone: str, text: str, under: str, *, title: str = "") -> Drawn:
    t = tone_of(tone)
    pad, tile, gap = 16, 36, 14
    text_x = pad + tile + gap
    text_w = TOAST_W - text_x - CLOSE_BOX - 8
    body = _face("body", 15)
    head = _face("title", 18)
    rows = wrap(text, body, text_w)
    line = 20
    height = max(pad + tile + 18, pad + 24 + line * len(rows) + 14) + 4
    image = _card(TOAST_W, height, 14, under)
    d = ImageDraw.Draw(image)
    image.alpha_composite(_tile(t.color, t.icon, tile), (pad, pad - 1))
    d.text((text_x, pad - 3), title or t.title, font=head, fill=t.title_color)
    for index, row in enumerate(rows):
        d.text((text_x, pad + 24 + index * line), row, font=body, fill=TEXT_BODY)
    _close_mark(d, TOAST_W - CLOSE_BOX - 4, 8)
    bar = (14, height - 4, TOAST_W - 14, height)
    return Drawn(image, bar, (TOAST_W - CLOSE_BOX - 6, 4, TOAST_W - 4, 4 + CLOSE_BOX), (t.color,))


def welcome_drawing(name: str, under: str, hour: int | None = None) -> tuple[Drawn, list[tuple[Image.Image, int, int]]]:
    """A boas-vindas: o título grande, a frase e a barra das sete cores. Os quadradinhos vêm à parte, para balançar."""
    hour = datetime.now().hour if hour is None else hour
    pad, tile = 20, 32
    tiles_w = tile * 3 + 6 * 2
    text_x = pad + tiles_w + 16
    text_w = WELCOME_W - text_x - CLOSE_BOX - 6
    title = welcome_title(name, hour)
    size = 32
    while size > 20 and _face("title", size).getlength(title) > text_w:
        size -= 1
    rows = wrap("Tudo pronto para criar as ofertas de hoje.", _face("body", 15), text_w, 2)
    height = 18 + size + 10 + 20 * len(rows) + 22
    image = _card(WELCOME_W, height, 18, under)
    d = ImageDraw.Draw(image)
    d.text((text_x, 16), title, font=_face("title", size), fill="#FFFFFF")
    for index, row in enumerate(rows):
        d.text((text_x, 16 + size + 10 + index * 20), row, font=_face("body", 15), fill=TEXT_SOFT)
    _close_mark(d, WELCOME_W - CLOSE_BOX - 4, 10)
    tiles = [(_area_tile(label, shell.TONES[label], tile) or _tile(shell.TONES[label], "hi", tile), pad + i * (tile + 6), (height - 6 - tile) // 2)
             for i, label in enumerate(("Promoções", "Encartes Studio", "Central 5.0"))]
    bar = (18, height - 6, WELCOME_W - 18, height)
    return Drawn(image, bar, (WELCOME_W - CLOSE_BOX - 6, 6, WELCOME_W - 4, 6 + CLOSE_BOX), SEVEN), tiles


def _area_tile(label: str, color: str, size: int) -> Image.Image | None:
    try:
        return shell.solid_tile(label, color, size)
    except Exception:  # noqa: BLE001 - sem o ícone da área, fica o quadradinho desenhado aqui
        return None


def _close_mark(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    c = CLOSE_BOX / 2
    for a, b in (((-5, -5), (5, 5)), ((5, -5), (-5, 5))):
        d.line([(x + c + a[0], y + c + a[1]), (x + c + b[0], y + c + b[1])], fill=CLOSE, width=2)


def row_drawing(notice: Notice, width: int, *, unread: bool) -> Image.Image:
    """Uma linha do painel do sininho, com o fundo transparente (o destaque do mouse fica por baixo)."""
    t = tone_of(notice.tone)
    pad, tile, gap = 10, 32, 12
    text_x = pad + tile + gap
    text_w = width - text_x - 26
    body = _face("body", 15)
    rows = wrap(notice.text, body, text_w, 5)
    height = pad + 22 + 19 * len(rows) + pad
    image = Image.new("RGBA", (width, max(height, tile + pad * 2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    image.alpha_composite(_tile(t.color, t.icon, tile), (pad, pad))
    when = notice.when.strftime("%H:%M")
    small = _face("body", 13)
    d.text((width - 26 - small.getlength(when), pad + 3), when, font=small, fill=TEXT_DAY)
    d.text((text_x, pad - 1), notice.heading, font=_face("title", 16), fill=t.title_color)
    for index, row in enumerate(rows):
        d.text((text_x, pad + 22 + index * 19), row, font=body, fill="#FFFFFF" if unread else TEXT_SOFT)
    if unread:
        d.ellipse((width - 14, pad + 6, width - 6, pad + 14), fill=UNREAD_DOT)
    return image


def bell_drawing(size: int, *, light: bool, count: int, angle: float = 0.0, open_: bool = False) -> Image.Image:
    """O sininho da barra de cima, com a bolinha vermelha de quantas ainda não foram vistas."""
    room = size + 12
    image = Image.new("RGBA", (room, room), (0, 0, 0, 0))
    if open_:
        face, edge, ink = NAVY, NAVY, "#FFFFFF"
    elif light:
        face, edge, ink = "#FFFFFF", "#D5DBE8", NAVY
    else:
        face, edge, ink = "#1B2739", "#344258", "#FFFFFF"
    image.alpha_composite(shell.rounded(size, size, round(size * .28), (*_rgb(face), 255), (*_rgb(edge), 255)), (0, 12))
    mark = _icon("bell", round(size * .5), ink)
    if angle:
        mark = mark.rotate(angle, resample=Image.BICUBIC, center=(mark.width / 2, mark.height * .1))
    image.alpha_composite(mark, ((size - mark.width) // 2, 12 + (size - mark.height) // 2))
    if count and not open_:
        label = "9+" if count > 9 else str(count)
        font = _face("body", 13)
        w = max(22, round(font.getlength(label)) + 12)
        x0 = size - w // 2 - 2
        d = ImageDraw.Draw(image)
        d.rounded_rectangle((x0 - 2, 4, x0 + w + 2, 28), radius=12, fill=(*_rgb("#FFFFFF" if light else "#111A28"), 255))
        d.rounded_rectangle((x0, 6, x0 + w, 26), radius=10, fill=(*_rgb("#E5322D"), 255))
        d.text((x0 + w / 2, 16), label, font=font, fill="#FFFFFF", anchor="mm")
    return image


# --------------------------------------------------------------------------
# As janelinhas
# --------------------------------------------------------------------------
def _ease_back(t: float) -> float:
    t = min(1.0, max(0.0, t))
    c = 1.4
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def _behind(master: tk.Misc) -> str:
    """A cor que fica atrás das notificações: o fundo da página no tema em uso."""
    from srstudio.app.design import COLORS
    from srstudio.app.ui_theme import color_for_theme
    root = master.winfo_toplevel()
    return color_for_theme(COLORS.bg, "background", getattr(root, "_ui_theme", "light"))


class _Toast:
    FRAME_MS = 30
    SLIDE_MS = 320

    def __init__(self, manager: ToastManager, drawn: Drawn, duration: int, tiles=()) -> None:
        self.manager = manager
        self.drawn = drawn
        self.duration = max(2600, int(duration))
        self.left = float(self.duration)
        self.started = time.monotonic()
        self.last = self.started
        self.paused = False
        self.window = window = tk.Toplevel(manager.master)
        window._sr_theme_keep = True
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        under = drawn.image.getpixel((0, 0))
        key = "#%02X%02X%02X" % under[:3]
        try:
            window.attributes("-transparentcolor", key)  # cantos redondos de verdade no Windows
        except tk.TclError:
            pass
        width, height = drawn.image.size
        self.width, self.height = width, height
        canvas = tk.Canvas(window, width=width, height=height, highlightthickness=0, bd=0, bg=key)
        canvas._sr_theme_keep = True
        canvas.pack()
        self.canvas = canvas
        self.photo = ImageTk.PhotoImage(drawn.image, master=window)
        canvas.create_image(0, 0, image=self.photo, anchor="nw")
        x0, y0, x1, y1 = drawn.bar
        canvas.create_rectangle(x0, y0, x1, y1, fill=NAVY_LINE, width=0)
        step = (x1 - x0) / len(drawn.bar_colors)
        self.bars = [canvas.create_rectangle(x0 + i * step, y0, x0 + (i + 1) * step, y1, fill=color, width=0)
                     for i, color in enumerate(drawn.bar_colors)]
        self.tile_items = []
        self.tile_photos = []
        for image, x, y in tiles:
            photo = ImageTk.PhotoImage(image, master=window)
            self.tile_photos.append(photo)
            self.tile_items.append((canvas.create_image(x, y, image=photo, anchor="nw"), x, y))
        canvas.bind("<Button-1>", self._click)
        canvas.bind("<Enter>", lambda _e: self._pause(True))
        canvas.bind("<Leave>", lambda _e: self._pause(False))
        canvas.configure(cursor="hand2")
        window.bind("<Destroy>", lambda e: e.widget is window and manager._forget(self), add="+")
        self.x = self.y = 0
        self.shown_at = time.monotonic()
        self.alive = True

    def place(self, x: int, y: int) -> None:
        self.x, self.y = x, y
        self._move(self._slide())

    def _slide(self) -> float:
        t = (time.monotonic() - self.shown_at) * 1000 / self.SLIDE_MS
        return 1.0 if t >= 1 else _ease_back(t)

    def _move(self, slide: float) -> None:
        try:
            offset = round((1 - slide) * 70)
            self.window.geometry(f"{self.width}x{self.height}+{self.x + offset}+{self.y}")
            self.window.attributes("-alpha", max(0.0, min(1.0, slide * 1.4)))
        except tk.TclError:
            pass

    def start(self) -> None:
        self.shown_at = time.monotonic()
        self._move(0)
        self.window.deiconify()
        self._tick()

    def _pause(self, value: bool) -> None:
        self.paused = value

    def _click(self, event) -> None:
        x0, y0, x1, y1 = self.drawn.close
        if x0 <= event.x <= x1 and y0 <= event.y <= y1:
            self.close()
            return
        self.close()
        if self.manager.on_open is not None:
            self.manager.on_open()

    def _tick(self) -> None:
        if not self.alive:
            return
        now = time.monotonic()
        if not self.paused:
            self.left -= (now - self.last) * 1000
        self.last = now
        if self.left <= 0:
            self.close()
            return
        if now - self.shown_at < self.SLIDE_MS / 1000 + .05:
            self._move(self._slide())
        share = self.left / self.duration
        x0, y0, x1, y1 = self.drawn.bar
        end = x0 + (x1 - x0) * share
        step = (x1 - x0) / len(self.bars)
        for index, item in enumerate(self.bars):
            left = x0 + index * step
            self.canvas.coords(item, left, y0, max(left, min(left + step, end)), y1)
        phase = (now - self.shown_at) * 2 * math.pi / 2.4
        for index, (item, x, y) in enumerate(self.tile_items):
            self.canvas.coords(item, x, y - 5 * max(0.0, math.sin(phase - index * .8)))
        self.window.after(self.FRAME_MS, self._tick)

    def close(self) -> None:
        if not self.alive:
            return
        self.alive = False
        try:
            self.window.destroy()
        except tk.TclError:
            pass


class ToastManager:
    """Notificações não bloqueantes dentro da janela principal, no visual do estúdio."""

    def __init__(self, master: tk.Misc, book: NoticeBook | None = None) -> None:
        self.master = master
        self.active: list[_Toast] = []
        self.book = book if book is not None else NoticeBook()
        self.on_open: Callable[[], None] | None = None
        self.top_offset = 84
        self.sounder: Sounder | None = None  # sem ele as notificações são mudas (como nas janelas auxiliares)
        self.stay = 1.0  # quanto tempo o aviso fica na tela (Configurações)

    def _ring(self, tone: str) -> None:
        if self.sounder is not None:
            self.sounder.ring(tone)

    def show(self, message: str, tone: str = "info", duration: int = 3200, *, title: str = "", sound: str = "") -> None:
        self.book.add(tone if tone in TONES else "info", message, title=title)
        self._ring(sound or tone)
        duration = round(duration * self.stay)
        try:
            toast = _Toast(self, toast_drawing(tone, message, _behind(self.master), title=title), duration)
        except tk.TclError:
            return
        self._add(toast)

    def welcome(self, name: str, duration: int = 4200, hour: int | None = None) -> None:
        hour = datetime.now().hour if hour is None else hour
        first = (name or "").strip().split(" ")[0]
        said = greeting(hour).capitalize()
        self._ring("welcome")
        self.book.add("welcome", f"{said}, {first}! Entrou no SR Studio." if first else f"{said}! Entrou no SR Studio.", title="BOAS-VINDAS")
        try:
            drawn, tiles = welcome_drawing(name, _behind(self.master), hour)
            toast = _Toast(self, drawn, duration, tiles)
        except tk.TclError:
            return
        self._add(toast)

    def _add(self, toast: _Toast) -> None:
        self.active.append(toast)
        while len(self.active) > 4:  # no máximo quatro na tela; o resto fica no sininho
            self.active.pop(0).close()
        self._reposition()
        toast.start()

    def _forget(self, toast: _Toast) -> None:
        if toast in self.active:
            self.active.remove(toast)
            toast.alive = False
        self._reposition()

    def _reposition(self) -> None:
        try:
            self.master.update_idletasks()
            right = self.master.winfo_rootx() + self.master.winfo_width() - 24
            y = self.master.winfo_rooty() + self.top_offset
        except tk.TclError:
            return
        for toast in self.active:
            if toast.alive:
                toast.place(right - toast.width, y)
                y += toast.height + 10


class NoticePanel:
    """O painel que abre no sininho: as notificações recentes, por dia."""

    WIDTH = 420
    MAX_H = 520

    def __init__(self, master: tk.Misc, book: NoticeBook, anchor: tk.Widget, on_close: Callable[[], None]) -> None:
        self.master, self.book, self.anchor, self.on_close = master, book, anchor, on_close
        self.unread = {id(item) for item in book.items if not item.seen}
        book.mark_seen()
        self.window = window = tk.Toplevel(master)
        window._sr_theme_keep = True
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        under = _behind(master)
        try:
            window.attributes("-transparentcolor", under)
        except tk.TclError:
            pass
        self.under = under
        self.canvas = tk.Canvas(window, width=self.WIDTH, height=200, bg=under, highlightthickness=0, bd=0)
        self.canvas._sr_theme_keep = True
        self.canvas.pack()
        self.photos: list[ImageTk.PhotoImage] = []
        self.rows: list[tuple[int, int, int]] = []  # (destaque, topo, fundo)
        self.scroll = 0
        self.content_h = 0
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda _e: self._hover(None))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<MouseWheel>", lambda e: self._wheel(-1 if e.delta > 0 else 1))
        self.canvas.bind("<Button-4>", lambda _e: self._wheel(-1))
        self.canvas.bind("<Button-5>", lambda _e: self._wheel(1))
        window.bind("<Escape>", lambda _e: self.close())
        self.draw()
        x = anchor.winfo_rootx() + anchor.winfo_width() - self.WIDTH
        y = anchor.winfo_rooty() + anchor.winfo_height() + 8
        window.geometry(f"+{max(0, x)}+{y}")
        window.deiconify()
        window.lift()
        try:
            window.focus_force()
        except tk.TclError:
            pass
        self.alive = True

    def news(self) -> None:
        """Chegou aviso com o painel aberto: ele entra na lista na hora."""
        self.unread |= {id(item) for item in self.book.items if not item.seen}
        self.book.mark_seen()
        self.draw()

    def draw(self) -> None:
        c = self.canvas
        c.delete("all")
        self.photos.clear()
        self.rows.clear()
        header_h = 62
        width = self.WIDTH
        rows: list[tuple[str, object]] = []
        for label, items in self.book.groups():
            rows.append(("day", label))
            rows.extend(("item", item) for item in items)
        images = []
        for kind, value in rows:
            if kind == "day":
                images.append(("day", value, 30))
            else:
                image = row_drawing(value, width - 20, unread=id(value) in self.unread)
                images.append(("item", image, image.height))
        body_h = sum(h for _k, _v, h in images) + 12 if images else 120
        visible = min(self.MAX_H - header_h, body_h)
        height = header_h + visible
        self.content_h = body_h
        self.view_h = visible
        self.scroll = max(0, min(self.scroll, body_h - visible))
        card = _card(width, height, 18, self.under)
        d = ImageDraw.Draw(card)
        d.text((20, 16), "NOTIFICAÇÕES", font=_face("title", 25), fill="#FFFFFF")
        if self.book.items:
            link = _face("body", 15)
            d.text((width - 20 - link.getlength("Limpar"), 22), "Limpar", font=link, fill=LINK)
            self.clear_box = (width - 30 - link.getlength("Limpar"), 10, width - 8, 50)
        else:
            self.clear_box = (0, 0, 0, 0)
        if not images:
            for index, row in enumerate(wrap("Nada por aqui ainda. Quando o SR Studio terminar alguma coisa, o aviso fica guardado neste lugar.",
                                             _face("body", 15), width - 40, 3)):
                d.text((20, header_h + 14 + index * 20), row, font=_face("body", 15), fill=TEXT_SOFT)
        self.base = ImageTk.PhotoImage(card, master=self.window)
        self.photos.append(self.base)
        c.configure(width=width, height=height)
        c.create_image(0, 0, image=self.base, anchor="nw")
        y = header_h - self.scroll
        for kind, value, h in images:
            if header_h - 40 <= y + h and y <= height:
                if kind == "day":
                    c.create_text(20, y + 14, text=value, anchor="w", fill=TEXT_DAY,
                                  font=("Segoe UI", 10, "bold"), tags=("body",))
                else:
                    glow = c.create_rectangle(10, y, width - 10, y + h, fill=NAVY, outline="", tags=("body",))
                    photo = ImageTk.PhotoImage(value, master=self.window)
                    self.photos.append(photo)
                    c.create_image(10, y, image=photo, anchor="nw", tags=("body",))
                    self.rows.append((glow, y, y + h))
            y += h
        # o que rolou para cima do cabeçalho fica escondido atrás dele
        c.create_image(0, 0, image=self._header(card, header_h), anchor="nw")

    def _header(self, card: Image.Image, header_h: int) -> ImageTk.PhotoImage:
        photo = ImageTk.PhotoImage(card.crop((0, 0, card.width, header_h)), master=self.window)
        self.photos.append(photo)
        return photo

    def _hover(self, event) -> None:
        for glow, top, bottom in self.rows:
            on = event is not None and top <= event.y < bottom and event.y > 62
            self.canvas.itemconfigure(glow, fill=ITEM_HOVER if on else NAVY)

    def _wheel(self, direction: int) -> None:
        if self.content_h <= self.view_h:
            return
        self.scroll = max(0, min(self.content_h - self.view_h, self.scroll + direction * 60))
        self.draw()

    def _click(self, event) -> None:
        x0, y0, x1, y1 = self.clear_box
        if x0 <= event.x <= x1 and y0 <= event.y <= y1:
            self.book.clear()
            self.unread.clear()
            self.scroll = 0
            self.draw()

    def close(self) -> None:
        if not getattr(self, "alive", False):
            return
        self.alive = False
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self.on_close()


class Bell:
    """O sininho: abre e fecha o painel e mostra quantas notificações ainda não foram vistas."""

    SIZE = 40

    def __init__(self, parent: tk.Widget, book: NoticeBook, theme: Callable[[], str]) -> None:
        self.parent, self.book, self.theme = parent, book, theme
        room = self.SIZE + 12
        self.canvas = tk.Canvas(parent, width=room, height=room, highlightthickness=0, bd=0, cursor="hand2",
                                bg=parent.cget("background"))
        self.canvas.bind("<Button-1>", lambda _e: self.toggle())
        self.panel: NoticePanel | None = None
        self.photo = None
        self.item = None
        self._shaking = 0.0
        self._count = book.unseen
        book.on_change = self.refresh
        root = parent.winfo_toplevel()
        root.bind("<Button-1>", self._clicked_somewhere, add="+")
        root.bind("<Unmap>", lambda e: e.widget is root and self.close(), add="+")
        self.refresh()

    def _open(self) -> bool:
        """O painel está na tela. A janela dele também some sem passar pelo ``close``."""
        try:
            return self.panel is not None and self.panel.alive and bool(self.panel.window.winfo_exists())
        except tk.TclError:
            return False

    def _clicked_somewhere(self, event) -> None:
        if event.widget is not self.canvas:
            self.close()

    def close(self) -> None:
        if self._open():
            self.panel.close()

    def toggle(self) -> None:
        if self._open():
            self.panel.close()
            return
        self.panel = NoticePanel(self.parent.winfo_toplevel(), self.book, self.canvas, self._closed)
        self.refresh()

    def _closed(self) -> None:
        self.panel = None
        self.refresh()

    def refresh(self, angle: float = 0.0) -> None:
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return
        if self._open() and self.book.unseen:
            self.panel.news()
        count = self.book.unseen
        if count > self._count:
            self._shake()
        self._count = count
        image = bell_drawing(self.SIZE, light=self.theme() != "dark", count=count, angle=angle,
                             open_=self._open())
        self.photo = ImageTk.PhotoImage(image, master=self.canvas)
        if self.item is None:
            self.item = self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        else:
            self.canvas.itemconfigure(self.item, image=self.photo)

    def _shake(self) -> None:
        if self._shaking:
            return
        self._shaking = time.monotonic()

        def step() -> None:
            t = time.monotonic() - self._shaking
            if t > 1.2:
                self._shaking = 0.0
                self.refresh()
                return
            self.refresh(angle=16 * math.sin(t * 2 * math.pi * 2.5) * (1 - t / 1.2))
            self.canvas.after(30, step)

        self.canvas.after(30, step)


__all__ = ["Bell", "Notice", "NoticeBook", "NoticePanel", "TONES", "ToastManager", "day_label", "greeting", "person_slug",
           "row_drawing", "toast_drawing", "welcome_drawing", "welcome_title"]
