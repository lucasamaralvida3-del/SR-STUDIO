"""Aparência do SR Studio: a mesma do estúdio de encartes.

Ícones coloridos em quadradinhos arredondados, botões e cartões de cantos
redondos. Só desenha; nenhuma tela muda de função por causa deste módulo.
"""
from __future__ import annotations

import tkinter as tk
from functools import lru_cache
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from srstudio.app.brand import brand_dir
from srstudio.app.design import COLORS, FONT

CARD_RADIUS = 12

# Cada área tem a sua cor, como no estúdio de encartes.
AREAS = {
    "Promoções": ("promocao", "#2C4BFA"),
    "Atacado": ("atacado", "#7C3AED"),
    "Montador": ("planilha", "#0891B2"),
    "Cartaz manual": ("precos", "#CA8A04"),
    "Verduras": ("verduras", "#4D7C0F"),
    "Scanntech": ("scanntech", "#4338CA"),
    "Clube SR": ("celular", "#BE185D"),
    "Início": ("inicio", "#0284C7"),
    "Encartes Studio": ("encartes", "#EA6A0C"),
    "Central 5.0": ("central", "#0D9488"),
    "Biblioteca": ("biblioteca", "#16A34A"),
    "SR IA": ("varinha", "#DB2777"),
    "Configurações": ("ajustes", "#5B6E96"),
    "Validação": ("conferir", "#2C4BFA"),
    "Exportação": ("exportar", "#EA580C"),
}

# Símbolos usados como texto nas telas e o ícone que entra no lugar.
GLYPHS = {
    "⌂": "inicio", "◈": "central", "▣": "encartes", "▧": "fundos", "✓": "certo", "⇧": "exportar", "✦": "varinha",
    "⚙": "ajustes", "⚡": "promocao", "▦": "planilha", "◇": "produtos", "▤": "paginas", "!": "aviso", "○": "vazio",
}


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


@lru_cache(maxsize=64)
def _mask(name: str, size: int) -> Image.Image | None:
    path = brand_dir() / "icones" / f"{name}.png"
    if not path.is_file():
        return None
    with Image.open(path) as source:
        return source.convert("L").resize((size, size), Image.Resampling.LANCZOS)


def icon_image(name: str, color: str, size: int) -> Image.Image | None:
    mask = _mask(name, size)
    if mask is None:
        return None
    image = Image.new("RGBA", (size, size), (*_rgb(color), 0))
    image.putalpha(mask)
    return image


def rounded(width: int, height: int, radius: int, fill, outline=None) -> Image.Image:
    """Retângulo de cantos redondos, desenhado em 4x e reduzido para a borda sair lisa."""
    k = 4
    mask = Image.new("L", (width * k, height * k), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * k - 1, height * k - 1), radius * k, fill=255)
    image = Image.new("RGBA", mask.size, (*(outline or fill)[:3], 0))
    image.paste(outline or fill, (0, 0, *mask.size), mask)
    if outline:
        inner = Image.new("L", mask.size, 0)
        ImageDraw.Draw(inner).rounded_rectangle((k, k, width * k - 1 - k, height * k - 1 - k), (radius - 1) * k, fill=255)
        image.paste(fill, (0, 0, *mask.size), inner)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def tile_image(name: str, color: str, size: int, *, strength: float = .10) -> Image.Image | None:
    """Ícone dentro do quadradinho. ``strength`` 1 é a área aberta: fundo cheio, ícone branco."""
    icon = icon_image(name, "#FFFFFF" if strength >= 1 else color, round(size * .62))
    if icon is None:
        return None
    image = rounded(size, size, round(size * .29), (*_rgb(color), round(255 * strength)))
    offset = (size - icon.width) // 2
    layer = Image.new("RGBA", image.size, (*_rgb(color), 0))
    layer.paste(icon, (offset, offset))
    return Image.alpha_composite(image, layer)


def _keep(widget: tk.Misc, key: tuple, build) -> ImageTk.PhotoImage | None:
    """O Tk só mostra a imagem enquanto alguém a guarda: fica na janela principal."""
    root = widget._root()
    kept = root.__dict__.setdefault("_sr_look_images", {})
    if key not in kept:
        image = build()
        kept[key] = None if image is None else ImageTk.PhotoImage(image, master=root)
    return kept[key]


def icon_photo(widget: tk.Misc, name: str, color: str, size: int = 18) -> ImageTk.PhotoImage | None:
    return _keep(widget, ("icon", name, color, size), lambda: icon_image(name, color, size))


def tile_photo(widget: tk.Misc, name: str, color: str, size: int = 34, strength: float = .10) -> ImageTk.PhotoImage | None:
    return _keep(widget, ("tile", name, color, size, strength), lambda: tile_image(name, color, size, strength=strength))


def icon_label(parent: tk.Widget, glyph: str, color: str, *, size: int = 36, bg: str | None = None, **options) -> tk.Label:
    """O ícone da tela. Sem o arquivo do ícone, o símbolo em texto continua aparecendo."""
    background = bg or parent.cget("bg")
    photo = tile_photo(parent, GLYPHS.get(glyph, glyph), color, size)
    if photo is not None:
        return tk.Label(parent, image=photo, bg=background, bd=0, **options)
    return tk.Label(parent, text=glyph, width=3, bg=background, fg=color, font=(FONT["family"], 12, "bold"), pady=5, **options)


# --------------------------------------------------------------------------
# Cartões de cantos redondos
# --------------------------------------------------------------------------
def _corner(outside: str, border: str, inside: str, which: int) -> Image.Image:
    r = CARD_RADIUS
    image = Image.new("RGBA", (r * 2, r * 2), (*_rgb(outside), 255))
    image = Image.alpha_composite(image, rounded(r * 2, r * 2, r, (*_rgb(inside), 255), (*_rgb(border), 255)))
    x, y = (which % 2) * r, (which // 2) * r
    return image.crop((x, y, x + r, y + r)).convert("RGB")


def _hex(widget: tk.Misc, option: str) -> str:
    r, g, b = (value >> 8 for value in widget.winfo_rgb(widget.cget(option)))
    return f"#{r:02X}{g:02X}{b:02X}"


def round_card(frame: tk.Frame) -> None:
    """Arredonda um cartão sem mexer no que está dentro dele."""
    colors = (_hex(frame.master, "background"), _hex(frame, "highlightbackground"), _hex(frame, "background"))
    corners = getattr(frame, "_sr_corners", None)
    if corners and all(label.winfo_exists() for label in corners):
        if frame._sr_corner_colors == colors:
            return
    else:
        corners = [tk.Label(frame, bd=0, highlightthickness=0, padx=0, pady=0) for _ in range(4)]
        for which, label in enumerate(corners):
            x, y = which % 2, which // 2
            label._sr_corner = True
            label.place(relx=x, rely=y, anchor=("n" if not y else "s") + ("w" if not x else "e"), bordermode="outside",
                        width=CARD_RADIUS, height=CARD_RADIUS)
        frame._sr_corners = corners
    for which, label in enumerate(corners):
        label.configure(image=_keep(frame, ("corner", *colors, which), lambda w=which: _corner(*colors, w)))
        label.lift()
    frame._sr_corner_colors = colors


def polish_one(widget: tk.Misc) -> bool:
    """Arredonda esta peça, se for um cartão. ``False``: ela já saiu da tela."""
    try:
        if type(widget) is tk.Frame and int(widget.cget("highlightthickness")) == 1 \
                and isinstance(widget.master, (tk.Frame, tk.PanedWindow, tk.Tk, tk.Toplevel)) \
                and widget.winfo_height() >= CARD_RADIUS * 3 and not getattr(widget, "_sr_square", False) \
                and not (isinstance(widget.master, tk.Toplevel) and widget.master.overrideredirect()):
            round_card(widget)
    except (tk.TclError, AttributeError, ValueError):
        return False
    return True


def polish(root: tk.Misc) -> None:
    """Arredonda todo cartão visível: moldura de 1 px em volta de um bloco com algum tamanho."""
    waiting = [root]
    while waiting:
        widget = waiting.pop()
        if polish_one(widget):
            waiting.extend(widget.children.values())  # a lista do próprio Python: perguntar ao Tk por cada peça era a maior parte do trabalho


# --------------------------------------------------------------------------
# Botões, campos, barras e tabelas
# --------------------------------------------------------------------------
_BUTTONS = {
    # estilo: (normal, por cima, apertado, borda)
    "Primary.TButton": ("primary", "primary_hover", "primary_pressed", ""),
    "Secondary.TButton": ("primary_soft", "primary_soft_hover", "primary_soft_hover", ""),
    "Ghost.TButton": ("surface", "surface_hover", "surface_pressed", "border"),
    "TButton": ("surface", "surface_hover", "surface_pressed", "border"),
    "Toolbar.TButton": ("surface_alt", "surface_pressed", "surface_pressed", ""),
}


def _button_image(fill: str, border: str) -> Image.Image:
    return rounded(28, 28, 9, (*_rgb(fill), 255), (*_rgb(border), 255) if border else None)


def style_widgets(root: tk.Misc, style: ttk.Style, theme: str = "light") -> None:
    """Cantos redondos nos botões e o resto dos controles no mesmo desenho."""
    from srstudio.app.ui_theme import color_for_theme

    def shade(token: str, role: str = "background") -> str:
        return color_for_theme(getattr(COLORS, token), role, theme)

    photos = root.__dict__.setdefault("_sr_button_images", {})
    for name, (normal, hover, pressed, border) in _BUTTONS.items():
        edge = shade(border, "border") if border else ""
        states = {
            "normal": _button_image(shade(normal), edge),
            "active": _button_image(shade(hover), edge),
            "pressed": _button_image(shade(pressed), edge),
            "focus": _button_image(shade(normal), shade("primary") if normal != "primary" else shade("primary_pressed")),
            "disabled": _button_image(shade("surface_pressed"), ""),
        }
        created = name in photos
        if created:
            for state, image in states.items():
                photos[name][state].paste(image)
            continue
        kept = photos[name] = {state: ImageTk.PhotoImage(image, master=root) for state, image in states.items()}
        element = f"SR.{name.split('.')[0]}.face"
        style.element_create(element, "image", kept["normal"], ("disabled", kept["disabled"]), ("pressed", kept["pressed"]),
                             ("active", kept["active"]), ("focus", kept["focus"]), border=12, padding=0, sticky="nsew")
        style.layout(name, [(element, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])


def configure_controls(style: ttk.Style) -> None:
    """Campos, barras e tabelas no tema claro; o escuro é recolorido por ``ui_theme``."""
    c = COLORS
    style.configure("TButton", background=c.surface, foreground=c.text, padding=(13, 8), font=(FONT["family"], FONT["small"], "bold"))
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(name, fieldbackground=c.surface, background=c.surface, foreground=c.text, bordercolor=c.border_strong,
                        lightcolor=c.surface, darkcolor=c.surface, arrowcolor=c.primary, insertcolor=c.primary, padding=(7, 5),
                        selectbackground=c.selection, selectforeground=c.text)
        style.map(name, bordercolor=[("focus", c.primary)], lightcolor=[("focus", c.surface)],
                  fieldbackground=[("readonly", c.surface), ("disabled", c.surface_pressed)],
                  foreground=[("disabled", c.text_subtle)], selectbackground=[("!focus", c.surface)])
    for name in ("Horizontal.TProgressbar", "Vertical.TProgressbar", "TProgressbar"):
        style.configure(name, background=c.primary, troughcolor=c.surface_pressed, bordercolor=c.surface_pressed,
                        lightcolor=c.primary, darkcolor=c.primary, borderwidth=0, thickness=7)
    for side in ("Vertical", "Horizontal"):
        name = f"{side}.TScrollbar"
        style.configure(name, background=c.scroll, troughcolor=c.surface_alt, bordercolor=c.surface_alt, lightcolor=c.scroll,
                        darkcolor=c.scroll, arrowcolor=c.text_subtle, gripcount=0, arrowsize=11, borderwidth=0)
        style.map(name, background=[("active", c.text_subtle), ("disabled", c.surface_alt)],
                  lightcolor=[("active", c.text_subtle), ("disabled", c.surface_alt)],
                  darkcolor=[("active", c.text_subtle), ("disabled", c.surface_alt)])
        fill = "ns" if side == "Vertical" else "ew"
        style.layout(name, [(f"{side}.Scrollbar.trough", {"sticky": fill, "children": [
            (f"{side}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    style.configure("Treeview", background=c.surface, fieldbackground=c.surface, foreground=c.text, bordercolor=c.border,
                    lightcolor=c.surface, darkcolor=c.surface, borderwidth=0)
    style.configure("Treeview.Heading", background=c.primary_soft, foreground=c.text, bordercolor=c.border,
                    lightcolor=c.primary_soft, darkcolor=c.primary_soft, relief="flat")
    style.map("Treeview.Heading", background=[("active", c.primary_soft_hover)])
    style.configure("TCheckbutton", background=c.surface, foreground=c.text, indicatorcolor=c.surface, bordercolor=c.border_strong)
    style.map("TCheckbutton", indicatorcolor=[("selected", c.primary)], background=[("active", c.surface)])
    style.configure("TNotebook", background=c.bg, bordercolor=c.border, lightcolor=c.bg, darkcolor=c.bg)
    style.configure("TNotebook.Tab", background=c.surface_alt, foreground=c.text_muted, bordercolor=c.border, lightcolor=c.surface_alt,
                    padding=(14, 8))
    style.map("TNotebook.Tab", background=[("selected", c.surface)], foreground=[("selected", c.primary)],
              lightcolor=[("selected", c.surface)])
