"""Visual novo do SR Studio: menu lateral azul-marinho e a abertura animada.

Só desenha. As áreas, os atalhos e o que cada botão abre continuam iguais;
o Estúdio de Encartes não muda por causa deste módulo.
"""
from __future__ import annotations

import math
import sys
import tkinter as tk
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

from srstudio.app.brand import brand_dir
from srstudio.app.look import rounded, tile_image

# Cores do menu lateral (aprovadas no conceito).
NAVY = "#0B1C3F"
NAVY_ACTIVE = "#16295A"
NAVY_HOVER = "#11244D"
NAVY_CARD = "#132651"
TEXT = "#FFFFFF"
TEXT_SOFT = "#B7C3E3"
TEXT_SECTION = "#7F8FB8"
TEXT_CARD = "#DCE3F5"
BRAND = "#6B86FF"  # "Supermercado Rodrigues", na cor do tema
LOGO_BLUE = "#2C4BFA"

# Cada área tem a sua cor cheia, com o ícone branco.
TONES = {
    "Promoções": "#E5322D",
    "Atacado": "#7C3AED",
    "Montador": "#0891B2",
    "Cartaz manual": "#CA8A04",
    "Verduras": "#4D7C0F",
    "Scanntech": "#4338CA",
    "Clube SR": "#BE185D",
    "Início": "#1E4FD8",
    "Encartes Studio": "#F97316",
    "Biblioteca": "#16A34A",
    "Central 5.0": "#0EA5A4",
    "SR IA": "#DB2777",
    "Configurações": "#64748B",
    "Validação": "#2C4BFA",
    "Exportação": "#EA580C",
}
ICONS = {
    "Promoções": "promocao",
    "Atacado": "atacado",
    "Montador": "planilha",
    "Cartaz manual": "precos",
    "Verduras": "verduras",
    "Scanntech": "scanntech",
    "Clube SR": "celular",
    "Início": "inicio",
    "Encartes Studio": "encartes",
    "Biblioteca": "biblioteca",
    "Central 5.0": "central",
    "SR IA": "varinha",
    "Configurações": "ajustes",
    "Validação": "conferir",
    "Exportação": "exportar",
}
# O nome que a pessoa lê no menu; o nome interno da área continua o mesmo.
SHOWN = {"Encartes Studio": "Estúdio de Encartes", "Clube SR": "Mandar para o Clube"}
SUBTITLES = {"Promoções": "Cartaz de oferta", "Atacado": "Varejo + atacado"}
MORE_SUBTITLES = {"Montador": "Monte a promoção", "Cartaz manual": "Preencha e imprima", "Verduras": "E preços da loja toda", "Scanntech": "As promoções aceitas", "Clube SR": "A lista toda, com data"}  # Beta 1.20 e 1.48

# As sete cores que aparecem na abertura e na barra de progresso.
OPENING_TILES = tuple((ICONS[name], TONES[name]) for name in (
    "Promoções", "Atacado", "Início", "Encartes Studio", "Biblioteca", "Central 5.0", "SR IA"))


def shown_name(label: str) -> str:
    return SHOWN.get(label, label)


def subtitle_of(label: str) -> str:
    return SUBTITLES.get(label) or MORE_SUBTITLES.get(label, "")


def tone_of(label: str) -> str:
    return TONES.get(label, LOGO_BLUE)


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def fonts_dir() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen) / "srstudio" / "assets" / "fonts"
    return brand_dir().parent / "fonts"


@lru_cache(maxsize=8)
def _anton(size: int) -> ImageFont.FreeTypeFont | None:
    for path in (fonts_dir() / "SRAnton-Regular.ttf", brand_dir().parent / "fonts" / "SRAnton-Regular.ttf"):
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    return None


def title_image(text: str, size: int, color: str = TEXT) -> Image.Image | None:
    """Título em Anton, a letra do conceito, como imagem (o Tk não enxerga a fonte do programa)."""
    face = _anton(size)
    if face is None:
        return None
    left, top, right, bottom = face.getbbox(text)
    image = Image.new("RGBA", (right - left + 2, bottom - top + 2), (*_rgb(color), 0))
    ImageDraw.Draw(image).text((1 - left, 1 - top), text, font=face, fill=(*_rgb(color), 255))
    return image


def logo_square(size: int) -> Image.Image:
    """O quadrado azul da logo, com os cantos levemente arredondados. O "SR" é escrito por cima."""
    return rounded(size, size, max(2, round(size * .15)), (*_rgb(LOGO_BLUE), 255))


def solid_tile(label_or_icon: str, color: str, size: int) -> Image.Image | None:
    """Quadradinho cheio com o ícone branco, como no conceito."""
    return tile_image(ICONS.get(label_or_icon, label_or_icon), color, size, strength=1)


def keep_photo(widget: tk.Misc, key: tuple, build) -> ImageTk.PhotoImage | None:
    """O Tk só mostra a imagem enquanto alguém a guarda: fica na janela principal."""
    root = widget._root()
    kept = root.__dict__.setdefault("_sr_shell_images", {})
    if key not in kept:
        image = build()
        kept[key] = None if image is None else ImageTk.PhotoImage(image, master=root)
    return kept[key]


# --------------------------------------------------------------------------
# Abertura
# --------------------------------------------------------------------------
OPENING_SIZE = (880, 500)
OPENING_SCALE = .82
OPENING_MS = 2300


def _ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def _ease_back(t: float) -> float:
    t = min(1.0, max(0.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def _span(ms: float, start: float, length: float) -> float:
    return min(1.0, max(0.0, (ms - start) / length))


def opening_frame(ms: float, shift: float = 178) -> dict:
    """Onde está cada parte da abertura no instante ``ms``, no tamanho do conceito (880x500).

    Os quadradinhos caem um a um, se juntam no meio, a logo aparece, anda para a
    esquerda e o nome se revela enquanto a barra das sete cores enche.
    """
    width, height = OPENING_SIZE
    cx, cy = width / 2, 205
    tiles = []
    for index in range(len(OPENING_TILES)):
        fall = _span(ms, index * 70, 380)
        drop = _ease_back(fall)
        gather = _ease_out(_span(ms, 760, 280))
        x = cx + (index - 3) * 82 * (1 - gather)
        y = -60 + (cy + 60) * drop
        visible = ms < 1060 and fall > 0
        tiles.append({"x": x, "y": y, "visible": visible, "scale": 1 - .55 * gather})
    pop = _span(ms, 980, 260)
    logo_scale = 0.0 if pop <= 0 else (_ease_back(pop) if pop < 1 else 1.0)
    slide = _ease_out(_span(ms, 1260, 420))
    logo_x = cx - shift * slide  # termina à esquerda, deixando logo e nome no centro
    reveal = _ease_out(_span(ms, 1400, 450))
    subtitle = _span(ms, 1650, 250)
    bar = _ease_out(_span(ms, 1350, 900))
    return {
        "tiles": tiles,
        "logo": {"x": logo_x, "y": cy, "scale": logo_scale},
        "reveal": reveal,
        "subtitle": subtitle,
        "bar": bar,
        "done": ms >= OPENING_MS,
    }


def bar_segments(progress: float, width: float) -> list[tuple[float, float, str]]:
    """Pedaços da barra das sete cores já cheios: (início, fim, cor)."""
    filled = max(0.0, min(1.0, progress)) * width
    step = width / len(OPENING_TILES)
    parts = []
    for index, (_icon, color) in enumerate(OPENING_TILES):
        start = index * step
        end = min(start + step, filled)
        if end > start:
            parts.append((start, end, color))
    return parts


class Opening:
    """A janela da abertura. Clicar nela pula a animação."""

    STATUS = ("Abrindo o banco de fotos…", "Preparando os projetos…", "Quase pronto…")

    def __init__(self, app: tk.Tk, version: str, finish) -> None:
        self.app = app
        self.finish_callback = finish
        k = OPENING_SCALE
        self.k = k
        self.width, self.height = round(OPENING_SIZE[0] * k), round(OPENING_SIZE[1] * k)
        self.window = tk.Toplevel(app)
        self.window._sr_theme_keep = True  # a abertura é igual nos dois temas
        self.window.overrideredirect(True)
        self.window.configure(bg=NAVY)
        try:
            self.window.attributes("-topmost", True)
        except tk.TclError:
            pass
        app.update_idletasks()
        x = (app.winfo_screenwidth() - self.width) // 2
        y = (app.winfo_screenheight() - self.height) // 2
        self.window.geometry(f"{self.width}x{self.height}+{x}+{y}")
        self.canvas = tk.Canvas(self.window, width=self.width, height=self.height, bg=NAVY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", lambda _e: self.close())
        self.version = version
        self._closed = False
        self._start = None
        self._build()

    def _photo(self, key: tuple, build):
        return keep_photo(self.app, ("opening", *key), build)

    def _build(self) -> None:
        k, c = self.k, self.canvas
        # Nome e loja, revelados por uma cortina da cor do fundo. Logo e nome terminam no centro.
        self.logo_size = round(120 * k)
        name = self._photo(("name", round(72 * k)), lambda: title_image("SR STUDIO", round(72 * k)))
        name_width = name.width() if name is not None else round(330 * k)
        group = self.logo_size + 24 * k + name_width
        shift_px = group / 2 - self.logo_size / 2
        self.shift = shift_px / k
        left = self.width / 2 - shift_px + self.logo_size / 2 + 24 * k
        top = 205 * k
        if name is not None:
            self.name_item = c.create_image(left, top - 8 * k, image=name, anchor="sw")
        else:
            self.name_item = c.create_text(left, top - 8 * k, text="SR STUDIO", anchor="sw", fill=TEXT,
                                           font=("Segoe UI", -round(54 * k), "bold"))
        self.store_item = c.create_text(left + 2, top + 8 * k, text="Supermercado Rodrigues", anchor="nw",
                                        fill=NAVY, font=("Segoe UI", -round(20 * k), "bold"))
        self.curtain = c.create_rectangle(left - 2, top - 90 * k, left + name_width + 4, top + 1, fill=NAVY, outline=NAVY)
        self.curtain_left = left - 2
        self.curtain_right = left + name_width + 4
        tile = round(64 * k)
        self.tile_items = []
        for icon, color in OPENING_TILES:
            sizes = {}
            for step in range(0, 11):
                size = max(4, round(tile * (1 - .055 * step)))
                sizes[step] = self._photo(("tile", icon, color, size), lambda i=icon, col=color, s=size: solid_tile(i, col, s))
            item = c.create_image(-100, -100, image=sizes[0], state="hidden")
            self.tile_items.append((item, sizes))
        self.logo_steps = {}
        for step in range(1, 13):
            size = max(4, round(self.logo_size * step / 10))
            self.logo_steps[step] = (self._photo(("logo", size), lambda s=size: logo_square(s)), size)
        self.logo_item = c.create_image(-200, -200, image=self.logo_steps[10][0], state="hidden")
        self.logo_text = c.create_text(-200, -200, text="SR", fill=TEXT, font=("Segoe UI", -round(58 * k), "bold"), state="hidden")
        # Barra das sete cores e o recado.
        self.bar_left = self.width / 2 - 180 * k
        self.bar_width = 360 * k
        self.bar_top = 352 * k
        bar_h = 8 * k
        c.create_rectangle(self.bar_left, self.bar_top, self.bar_left + self.bar_width, self.bar_top + bar_h,
                           fill=NAVY_ACTIVE, outline=NAVY_ACTIVE)
        self.bar_items = [
            c.create_rectangle(0, 0, 0, 0, fill=color, outline=color, state="hidden") for _icon, color in OPENING_TILES
        ]
        self.status_item = c.create_text(self.width / 2, self.bar_top + 30 * k, text=self.STATUS[0], fill=TEXT_SOFT,
                                         font=("Segoe UI", -round(15 * k)))
        c.create_text(self.width / 2, self.bar_top + 54 * k, text=self.version, fill=TEXT_SECTION,
                      font=("Segoe UI", -round(13 * k)))

    def start(self) -> None:
        import time

        self._clock = time.perf_counter
        self._start = self._clock()
        self._tick()

    def _tick(self) -> None:
        if self._closed:
            return
        try:
            ms = (self._clock() - self._start) * 1000
            self.draw(ms)
        except tk.TclError:
            self._closed = True
            return
        if ms >= OPENING_MS:
            self.close()
            return
        self.window.after(16, self._tick)

    def draw(self, ms: float) -> None:
        k, c = self.k, self.canvas
        frame = opening_frame(ms, self.shift)
        for (item, sizes), spot in zip(self.tile_items, frame["tiles"]):
            if not spot["visible"]:
                c.itemconfigure(item, state="hidden")
                continue
            step = min(10, max(0, round((1 - spot["scale"]) / .055)))
            c.itemconfigure(item, image=sizes[step], state="normal")
            c.coords(item, spot["x"] * k, spot["y"] * k)
        logo = frame["logo"]
        if logo["scale"] <= 0:
            c.itemconfigure(self.logo_item, state="hidden")
            c.itemconfigure(self.logo_text, state="hidden")
        else:
            step = min(12, max(1, round(logo["scale"] * 10)))
            photo, size = self.logo_steps[step]
            c.itemconfigure(self.logo_item, image=photo, state="normal")
            c.coords(self.logo_item, logo["x"] * k, logo["y"] * k)
            c.coords(self.logo_text, logo["x"] * k, logo["y"] * k)
            c.itemconfigure(self.logo_text, state="normal",
                            font=("Segoe UI", -max(4, round(58 * k * size / self.logo_size)), "bold"))
        reveal = frame["reveal"]
        x0 = self.curtain_left + (self.curtain_right - self.curtain_left) * reveal
        coords = c.coords(self.curtain)
        c.coords(self.curtain, x0, coords[1], self.curtain_right, coords[3])
        c.itemconfigure(self.store_item, fill=_mix(NAVY, BRAND, frame["subtitle"]))
        for item, (start, end, _color) in zip(self.bar_items, bar_segments(frame["bar"], self.bar_width)):
            c.coords(item, self.bar_left + start, self.bar_top, self.bar_left + end, self.bar_top + 8 * k)
            c.itemconfigure(item, state="normal")
        status = self.STATUS[min(len(self.STATUS) - 1, int(frame["bar"] * len(self.STATUS)))]
        c.itemconfigure(self.status_item, text=status)

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass
        callback, self.finish_callback = self.finish_callback, None
        if callback is not None:
            callback()


def _mix(a: str, b: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02X%02X%02X" % (round(ra + (rb - ra) * amount), round(ga + (gb - ga) * amount), round(ba + (bb - ba) * amount))


# --------------------------------------------------------------------------
# Abertura do Estúdio de Encartes (Beta 1.11)
# --------------------------------------------------------------------------
STUDIO_ORANGE = "#F97316"
STUDIO_INTRO_MS = 2500   # quadradinhos giram, o laranja aparece, o nome entra
STUDIO_OUTRO_MS = 700    # a janela do estúdio se abre e a abertura sai
STUDIO_LONGEST_MS = 12000  # se a janela do estúdio não for vista, a abertura sai sozinha (e avisa)
ORBIT_COLORS = ("#E5322D", "#7C3AED", "#1E4FD8", "#16A34A", "#0EA5A4", "#DB2777", "#2C4BFA")


def studio_frame(ms: float, outro: float | None = None) -> dict:
    """Onde está cada parte da abertura do estúdio (no desenho de 880x500).

    ``outro`` é ``None`` enquanto o estúdio carrega; depois vai de 0 a 1 enquanto a janela aparece."""
    cx, cy = 440, 200
    tiles = []
    for index in range(len(ORBIT_COLORS)):
        start = index * 50
        grow = _ease_out(_span(ms, start, 450))
        spin = _ease_out(_span(ms, 500, 1000))
        angle = math.radians(index * 360 / len(ORBIT_COLORS) + 200 * spin)
        radius = 150 - 40 * _span(ms, 500, 600) - 110 * _ease_out(_span(ms, 1100, 400))
        scale = grow * (1 - _span(ms, 1350, 250))
        tiles.append({"x": cx + radius * math.cos(angle), "y": cy + radius * math.sin(angle), "scale": scale})
    pop = _span(ms, 1500, 420)
    hero = 0.0 if pop <= 0 else (_ease_back(pop) if pop < 1 else 1.0)
    ring = _span(ms, 1550, 750)
    name = _span(ms, 1900, 450)
    waiting = ms > STUDIO_INTRO_MS and outro is None
    if waiting:  # o estúdio ainda está carregando: o laranja respira
        hero = 1 + .045 * math.sin((ms - STUDIO_INTRO_MS) / 260)
    hero_y = cy
    page = 0.0
    if outro is not None:
        out = _ease_out(min(1.0, max(0.0, outro)))
        hero = (hero or 1.0) * (1 - .58 * out)
        hero_y = cy - 118 * out
        name = max(0.0, 1 - out * 1.6)
        page = out
    return {"tiles": tiles, "hero": hero, "hero_y": hero_y, "ring": ring, "name": name, "page": page, "waiting": waiting}


def _studio_page(width: int, height: int) -> Image.Image:
    """A janela do estúdio em miniatura: barra de cima, ferramentas, encarte vermelho e painel."""
    scale = width / 520
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def box(x0, y0, x1, y1, fill, radius=8):
        draw.rounded_rectangle([round(v * scale) for v in (x0, y0, x1, y1)], radius=max(1, round(radius * scale)), fill=fill)
    box(0, 0, 520, 340, "#F4F6FB", 14)
    box(0, 0, 520, 42, "#FFFFFF", 14)
    draw.rectangle([0, round(28 * scale), width, round(42 * scale)], fill="#FFFFFF")
    box(14, 10, 36, 32, STUDIO_ORANGE, 6)
    box(436, 10, 506, 32, LOGO_BLUE, 7)
    for row in range(4):
        box(14, 56 + row * 48, 104, 96 + row * 48, "#FFFFFF")
    box(118, 56, 402, 326, "#E5322D")
    box(128, 66, 392, 88, "#FFD23F", 5)
    box(128, 96, 300, 206, "#FFFFFF", 6)
    box(308, 96, 392, 206, "#FFFFFF", 6)
    draw.ellipse([round(v * scale) for v in (270, 176, 306, 212)], fill="#FFD23F", outline="#E5322D", width=max(1, round(2 * scale)))
    for column in range(3):
        box(128 + column * 90, 214, 210 + column * 90, 316, "#FFFFFF", 6)
    box(416, 56, 506, 146, "#FFFFFF")
    box(416, 154, 506, 214, "#FFFFFF")
    try:
        face = ImageFont.truetype(str(fonts_dir().parent / "fonts" / "SRBarlow-Regular.ttf"), max(8, round(14 * scale)))
    except OSError:
        face = None
    if face is not None:
        draw.text((round(46 * scale), round(13 * scale)), "Estúdio de Encartes", font=face, fill="#0B1C3F")
    return image


def _over_navy(image: Image.Image, amount: float) -> Image.Image:
    """A imagem aparecendo sobre o azul-marinho (o Tk não faz transparência parcial em todo lugar)."""
    back = Image.new("RGBA", image.size, (*_rgb(NAVY), 255))
    faded = image.copy()
    alpha = faded.getchannel("A").point(lambda value: round(value * max(0.0, min(1.0, amount))))
    faded.putalpha(alpha)
    return Image.alpha_composite(back, faded).convert("RGB")


def _ring(size: int, color: str, fade: float) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    width = max(2, round(size * .028))
    ImageDraw.Draw(image).rounded_rectangle((width, width, size - width - 1, size - width - 1), radius=round(size * .27),
                                            outline=(*_rgb(_mix(NAVY, color, fade)), 255), width=width)
    return image


class StudioOpening:
    """Abertura do Estúdio de Encartes: fica na tela até a janela do estúdio aparecer.

    ``ready()`` diz se o estúdio já apareceu; ``finish()`` é chamado quando a abertura sai."""

    def __init__(self, app: tk.Tk, finish=None) -> None:
        import time

        self.app = app
        self.finish_callback = finish
        self.k = k = OPENING_SCALE
        self.width, self.height = round(OPENING_SIZE[0] * k), round(OPENING_SIZE[1] * k)
        self.window = tk.Toplevel(app)
        self.window._sr_theme_keep = True  # a abertura é igual nos dois temas
        self.window.overrideredirect(True)
        self.window.configure(bg=NAVY)
        try:
            self.window.attributes("-topmost", True)
        except tk.TclError:
            pass
        app.update_idletasks()
        x = (app.winfo_screenwidth() - self.width) // 2
        y = (app.winfo_screenheight() - self.height) // 2
        self.window.geometry(f"{self.width}x{self.height}+{x}+{y}")
        self.canvas = tk.Canvas(self.window, width=self.width, height=self.height, bg=NAVY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", lambda _e: self.close())
        self._clock = time.perf_counter
        self._start = self._clock()
        self._ready = None
        self.timed_out = False  # a janela do estúdio não apareceu a tempo
        self._outro_start = None
        self._closed = False
        self._build()

    def _photo(self, key, build):
        return keep_photo(self.app, ("studio-opening", *key), build)

    def _build(self) -> None:
        k, c = self.k, self.canvas
        tile = round(40 * k)
        self.tile_items = []
        for color in ORBIT_COLORS:
            steps = {}
            for step in range(11):
                size = max(2, round(tile * step / 10))
                steps[step] = self._photo(("tile", color, size), lambda s=size, col=color: rounded(s, s, max(1, round(s * .28)), (*_rgb(col), 255)))
            self.tile_items.append((c.create_image(-50, -50, image=steps[10], state="hidden"), steps))
        page_w, page_h = round(520 * k), round(340 * k)
        page = _studio_page(page_w, page_h)
        self.page_steps = {}
        for step in range(11):
            amount = step / 10
            scale = .6 + .4 * amount
            size = (max(2, round(page_w * scale)), max(2, round(page_h * scale)))
            self.page_steps[step] = self._photo(("page", step), lambda a=amount, sz=size: _over_navy(page.resize(sz, Image.LANCZOS), a))
        self.page_item = c.create_image(self.width / 2, 94 * k, image=self.page_steps[10], anchor="n", state="hidden")
        hero = round(110 * k)
        self.hero_size = hero
        self.ring_steps = {}
        for step in range(11):
            size = max(4, round(hero * (1 + .9 * step / 10)))
            self.ring_steps[step] = self._photo(("ring", size), lambda s=size, f=1 - step / 10: _ring(s, STUDIO_ORANGE, f * .8))
        self.ring_item = c.create_image(self.width / 2, 200 * k, image=self.ring_steps[0], state="hidden")
        self.hero_steps = {}
        for step in range(1, 25):
            size = max(4, round(hero * step / 20))
            self.hero_steps[step] = self._photo(("hero", size), lambda s=size: solid_tile("encartes", STUDIO_ORANGE, s))
        self.hero_item = c.create_image(self.width / 2, 200 * k, image=self.hero_steps[20], state="hidden")
        title = title_image("ESTÚDIO DE ENCARTES", round(48 * k))
        if title is not None:
            self.name_steps = {step: self._photo(("title", step), lambda a=step / 6: _over_navy(title, a)) for step in range(7)}
            self.name_item = c.create_image(self.width / 2, 282 * k, image=self.name_steps[6], anchor="n", state="hidden")
            self.name_is_image = True
        else:
            self.name_item = c.create_text(self.width / 2, 282 * k, text="ESTÚDIO DE ENCARTES", anchor="n", fill=NAVY,
                                           font=("Segoe UI", -round(40 * k), "bold"))
            self.name_is_image = False
        self.sub_item = c.create_text(self.width / 2, 356 * k, text="SR Studio · Supermercado Rodrigues", fill=NAVY, state="hidden",
                                      font=("Segoe UI", -round(17 * k), "bold"))
        self.status_item = c.create_text(self.width / 2, self.height - 26 * k, text="Abrindo o projeto…", fill=TEXT_SOFT,
                                         font=("Segoe UI", -round(14 * k)))

    def start(self, ready) -> None:
        """Começa a abertura; ``ready()`` deve dizer quando a janela do estúdio já está na tela."""
        self._ready = ready
        self._tick()

    def done_waiting(self) -> None:
        """O estúdio apareceu (ou não vai aparecer): a abertura termina mostrando a janela."""
        if self._outro_start is None:
            self._outro_start = self._clock()

    def _tick(self) -> None:
        if self._closed:
            return
        try:
            ms = (self._clock() - self._start) * 1000
            if self._outro_start is None and ms >= STUDIO_INTRO_MS and (ms >= STUDIO_LONGEST_MS or (self._ready is not None and self._ready())):
                self.timed_out = ms >= STUDIO_LONGEST_MS and not (self._ready is not None and self._ready())
                self.done_waiting()
            outro = None if self._outro_start is None else (self._clock() - self._outro_start) * 1000 / STUDIO_OUTRO_MS
            self.draw(ms, outro)
        except tk.TclError:
            self._closed = True
            return
        if outro is not None and outro >= 1.4:
            self.close()
            return
        self.window.after(16, self._tick)

    def draw(self, ms: float, outro: float | None = None) -> None:
        k, c = self.k, self.canvas
        frame = studio_frame(ms, outro)
        for (item, steps), spot in zip(self.tile_items, frame["tiles"]):
            step = min(10, max(0, round(spot["scale"] * 10)))
            if step == 0:
                c.itemconfigure(item, state="hidden")
                continue
            c.itemconfigure(item, image=steps[step], state="normal")
            c.coords(item, spot["x"] * k, spot["y"] * k)
        if frame["page"] > 0:
            c.itemconfigure(self.page_item, image=self.page_steps[min(10, round(frame["page"] * 10))], state="normal")
        ring = frame["ring"]
        if 0 < ring < 1 and outro is None:
            c.itemconfigure(self.ring_item, image=self.ring_steps[min(10, round(ring * 10))], state="normal")
        else:
            c.itemconfigure(self.ring_item, state="hidden")
        hero = frame["hero"]
        if hero <= 0:
            c.itemconfigure(self.hero_item, state="hidden")
        else:
            step = min(24, max(1, round(hero * 20)))
            c.itemconfigure(self.hero_item, image=self.hero_steps[step], state="normal")
            c.coords(self.hero_item, self.width / 2, frame["hero_y"] * k)
            c.tag_raise(self.hero_item)
        name = frame["name"]
        if self.name_is_image:
            step = min(6, max(0, round(name * 6)))
            c.itemconfigure(self.name_item, image=self.name_steps[step], state="normal" if step else "hidden")
        else:
            c.itemconfigure(self.name_item, fill=_mix(NAVY, TEXT, name), state="normal" if name > .05 else "hidden")
        c.itemconfigure(self.sub_item, fill=_mix(NAVY, BRAND, name), state="normal" if name > .05 else "hidden")
        if outro is not None and outro >= .8:
            c.itemconfigure(self.status_item, text="Pronto para editar")
        elif frame["waiting"]:
            dots = int(ms / 400) % 4
            c.itemconfigure(self.status_item, text="Abrindo o projeto" + "." * dots)

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass
        callback, self.finish_callback = self.finish_callback, None
        if callback is not None:
            callback()
