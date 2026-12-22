"""Shared visual theme helpers for the SR Studio interfaces.

Only widget chrome passes through this module. Scene colors remain untouched.
"""

from __future__ import annotations

try:
    from tkinter import TclError
except ImportError:  # The headless test runtime has no Tcl installation.
    TclError = RuntimeError


def normalized_theme(value: object) -> str:
    return "dark" if value == "dark" else "light"


_EXACT = {
    "background": {
        "#FFFFFF": "#111A28",
        "#F3F6FA": "#101827",
        "#F8FAFD": "#172235",
        "#F3F7FC": "#202D42",
        "#EAF0F8": "#27364B",
        "#1559D6": "#1559D6",
        "#EEF2FE": "#101827",
        "#FCFDFF": "#111A28",
        "#F1F4FF": "#1B2739",
        "#F7F9FF": "#172235",
        "#E6EBFA": "#27364B",
        "#EAEEFF": "#202D4D",
        "#D9E0FF": "#2A3A63",
        "#BFCBE8": "#46587A",
    },
    "foreground": {
        "#152033": "#E8EFFA",
        "#657186": "#B6C4D8",
        "#8C98AA": "#9EADC3",
        "#FFFFFF": "#FFFFFF",
    },
    "border": {
        "#DFE6EF": "#344258",
        "#DCE3F4": "#2C3A50",
        "#C3CEE8": "#455570",
        "#C9D4E3": "#455570",
    },
}


def color_for_theme(color: str, role: str, theme: str) -> str:
    """Return a dark UI swatch for a Tk/QML color, leaving artwork alone."""
    if normalized_theme(theme) == "light" or role == "artwork":
        return color
    named = {"white": "#FFFFFF", "black": "#000000"}
    source = named.get(color.lower(), color).upper()
    if not source.startswith("#") or len(source) not in (7, 9):
        return color
    try:
        rgb = tuple(int(source[i:i + 2], 16) for i in (1, 3, 5))
    except ValueError:
        return color
    alpha = source[7:] if len(source) == 9 else ""
    if role == "auto":
        luminance = sum(rgb) / 3
        role = "background" if luminance >= 198 else "foreground"
    exact = _EXACT.get(role, {}).get(source[:7])
    if exact is not None:
        return exact + alpha
    high, low = max(rgb), min(rgb)
    luminance = sum(rgb) / 3
    saturation = high - low
    if role == "background":
        if luminance < 175:
            return color
        if saturation < 22:
            return ("#1D293B" if luminance < 239 else "#172235") + alpha
        # Pale colored badges become tinted dark surfaces.
        tinted = tuple(round(25 + channel * 0.16) for channel in rgb)
        return "#" + "".join(f"{channel:02X}" for channel in tinted) + alpha
    if role == "border":
        return ("#344258" if luminance >= 175 else "#536580") + alpha
    if role == "foreground":
        if luminance >= 180:
            return color
        if saturation < 45:
            return ("#E8EFFA" if luminance < 90 else "#B6C4D8") + alpha
        if luminance < 155:
            bright = tuple(round(channel * 0.55 + 105) for channel in rgb)
            return "#" + "".join(f"{min(255, channel):02X}" for channel in bright) + alpha
    return color


WIDGET_ROLES = {
    "background": "background",
    "activebackground": "background",
    "disabledbackground": "background",
    "readonlybackground": "background",
    "selectbackground": "background",
    "troughcolor": "background",
    "foreground": "foreground",
    "activeforeground": "foreground",
    "disabledforeground": "foreground",
    "selectforeground": "foreground",
    "insertbackground": "foreground",
    "highlightbackground": "border",
    "highlightcolor": "border",
}
_ALIASES = {"bg": "background", "fg": "foreground"}
TTK_ROLES = {
    "background": "background", "fieldbackground": "background",
    "troughcolor": "background", "selectbackground": "background",
    "foreground": "foreground", "selectforeground": "foreground",
    "arrowcolor": "foreground", "bordercolor": "border", "indicatorcolor": "background",
    "lightcolor": "border", "darkcolor": "border",
}
TTK_DARK = {
    "TFrame": {"background": "#101827"},
    "TLabel": {"background": "#101827", "foreground": "#E8EFFA"},
    "TButton": {"background": "#26364D", "foreground": "#E8EFFA"},
    "TCheckbutton": {"background": "#101827", "foreground": "#E8EFFA"},
    "TRadiobutton": {"background": "#101827", "foreground": "#E8EFFA"},
    "TEntry": {"fieldbackground": "#172235", "foreground": "#E8EFFA"},
    "TCombobox": {"fieldbackground": "#172235", "foreground": "#E8EFFA"},
    "Treeview": {"background": "#172235", "fieldbackground": "#172235", "foreground": "#E8EFFA"},
    "Treeview.Heading": {"background": "#26364D", "foreground": "#E8EFFA"},
    "TLabelframe": {"background": "#101827", "foreground": "#E8EFFA"},
    "TLabelframe.Label": {"background": "#101827", "foreground": "#E8EFFA"},
}
_LIVE = {"theme": "light", "installed": False, "applying": False, "styles": {}}
_STYLES_TOUCHED: set[str] = set()  # estilos que alguma tela configurou depois da última pintura
_BORN: dict[tuple, str] = {}  # cor de nascença de cada tipo de peça, para não perguntar ao Tk toda vez


def _kept(widget) -> bool:
    while widget is not None:
        if getattr(widget, "_sr_theme_keep", False):
            return True
        widget = getattr(widget, "master", None)
    return False


def live_colors(widget, options: dict) -> dict:
    """Guarda a cor clara pedida e devolve a cor do tema em uso.

    É o que tira a piscada branca: no modo noturno a peça já nasce escura, em vez de nascer
    clara e ser pintada depois. Também segura as cores trocadas mais tarde (passar o mouse,
    avisos que mudam de cor), que antes voltavam ao claro.
    """
    if _LIVE["applying"]:
        return options
    keep = None
    result = dict(options)
    for key, value in options.items():
        name = _ALIASES.get(key.rstrip("_"), key.rstrip("_"))
        role = WIDGET_ROLES.get(name)
        if role is None or not isinstance(value, str) or not value:
            continue
        try:
            original = widget.__dict__.setdefault("_sr_theme_original", {})
            widget.__dict__["_sr_theme_tracked"] = True
        except AttributeError:
            return options
        original[name] = value
        if _LIVE["theme"] == "dark":
            if keep is None:
                keep = _kept(widget)
            if not keep:
                result[key] = color_for_theme(value, role, "dark")
        widget.__dict__.setdefault("_sr_theme_sent", {})[name] = result[key]
    return result


def set_live_theme(theme: str, styles: dict | None = None) -> None:
    """``styles``: onde a janela guarda as cores claras dos estilos (uma janela nova começa do zero)."""
    _LIVE["theme"] = normalized_theme(theme)
    if styles is not None:
        _LIVE["styles"] = styles


def install_live_theme() -> None:
    """Faz toda peça do Tk passar pelo tema na hora em que nasce ou muda de cor (uma vez por programa)."""
    if _LIVE["installed"]:
        return
    import tkinter

    misc_options = tkinter.Misc._options
    misc_configure = tkinter.Misc._configure
    base_init = tkinter.BaseWidget.__init__

    def _options(self, cnf, kw=None):
        if self.__dict__.get("_sr_live"):
            merged = tkinter._cnfmerge((cnf, kw)) if kw else tkinter._cnfmerge(cnf)
            if isinstance(merged, dict):
                return misc_options(self, live_colors(self, merged))
        return misc_options(self, cnf, kw)

    def _configure(self, cmd, cnf, kw):
        if cmd != "configure" or not (cnf or kw) or isinstance(cnf, str):
            return misc_configure(self, cmd, cnf, kw)
        self.__dict__["_sr_live"] = True
        try:
            return misc_configure(self, cmd, cnf, kw)
        finally:
            self.__dict__.pop("_sr_live", None)

    def __init__(self, master, widgetName, cnf={}, kw={}, extra=()):  # noqa: B006 - mesma assinatura do Tkinter
        self.__dict__["_sr_live"] = self.__dict__["_sr_born_live"] = True
        try:
            base_init(self, master, widgetName, cnf, kw, extra)
        finally:
            self.__dict__.pop("_sr_live", None)

    from tkinter import ttk

    style_configure, style_map, style_use = ttk.Style.configure, ttk.Style.map, ttk.Style.theme_use

    def changed(style, kind: str, name: str, wanted: dict) -> dict:
        """Só o que é diferente do que já está valendo.

        Cada ``configure`` de estilo, mesmo repetindo o mesmo valor, redesenha o programa inteiro.
        """
        sent = style.master._root().__dict__.setdefault("_sr_style_sent", {}).setdefault((kind, name), {})
        fresh = {key: value for key, value in wanted.items() if key not in sent or sent[key] != value}
        sent.update(fresh)
        return fresh

    def configure(self, style, query_opt=None, **kw):
        if not kw or query_opt is not None:
            return style_configure(self, style, query_opt, **kw)
        if not _LIVE["applying"]:
            known = _LIVE["styles"].get(style)
            if known is None:
                _STYLES_TOUCHED.add(style)
            elif _LIVE["theme"] == "dark":  # a tela pediu a cor clara: guarda e usa a do tema, sem piscar
                known[0].update({key: value for key, value in kw.items() if key in TTK_ROLES})
                kw = {key: _style_color(style, key, value, "dark") if key in TTK_ROLES else value for key, value in kw.items()}
        kw = changed(self, "configure", style, kw)
        return style_configure(self, style, None, **kw) if kw else None

    def map_(self, style, query_opt=None, **kw):
        if not kw or query_opt is not None:
            return style_map(self, style, query_opt, **kw)
        if not _LIVE["applying"]:
            known = _LIVE["styles"].get(style)
            if known is None:
                _STYLES_TOUCHED.add(style)
            elif _LIVE["theme"] == "dark":
                known[1].update({key: value for key, value in kw.items() if key in TTK_ROLES})
                kw = {key: [(*states, color_for_theme(str(value), TTK_ROLES[key], "dark")) for *states, value in values]
                      if key in TTK_ROLES else values for key, values in kw.items()}
        kw = changed(self, "map", style, kw)
        return style_map(self, style, None, **kw) if kw else {}

    def theme_use(self, themename=None):
        if themename is not None and style_use(self) != themename:
            self.master._root().__dict__.pop("_sr_style_sent", None)  # os estilos são de cada tema do Tk
        elif themename is not None:
            return None
        return style_use(self, themename)

    ttk.Style.theme_use = theme_use
    ttk.Style.configure, ttk.Style.map = configure, map_
    tkinter.Misc._options = _options
    tkinter.Misc._configure = _configure
    tkinter.BaseWidget.__init__ = __init__
    _LIVE["installed"] = True


def touched_styles() -> set[str]:
    """Estilos mexidos pelas telas desde a última vez (e zera a lista)."""
    found = set(_STYLES_TOUCHED)
    _STYLES_TOUCHED.clear()
    return found


def _theme_new_widget(widget, theme: str) -> None:
    """Pinta uma peça criada com ``install_live_theme`` ligado: só o que ainda não está na cor certa.

    O que o programa escolheu já nasceu na cor do tema; faltam as cores de fábrica do Tk.
    """
    original = widget.__dict__.setdefault("_sr_theme_original", {})
    sent = widget.__dict__.setdefault("_sr_theme_sent", {})
    kind = (type(widget), widget.winfo_class(), widget.widgetName)
    names = _BORN.get(kind)
    if names is None:
        available = widget.configure()
        names = _BORN[kind] = {name: str(widget.cget(name)) if name not in original else None
                               for name in WIDGET_ROLES if name in available}
    updates = {}
    for name in names:
        if name not in original:
            if names[name] is None:
                names[name] = str(widget.cget(name))
            original[name] = sent[name] = names[name]
        wanted = color_for_theme(original[name], WIDGET_ROLES[name], theme)
        if wanted != sent.get(name):
            updates[name] = sent[name] = wanted
    if updates:
        _LIVE["applying"] = True
        try:
            widget.configure(**updates)
        finally:
            _LIVE["applying"] = False
    widget._sr_theme_tracked = True
    widget._sr_theme_done = theme


def apply_widget_theme(root, theme: str) -> list:
    """Recolor existing Tk widgets, including screens created after startup.

    Original options are recorded on each widget so switching back to light
    restores the exact pre-theme values, including custom screen colors.
    Devolve as peças que ainda não estavam pintadas neste tema.
    """
    roles = WIDGET_ROLES
    theme = normalized_theme(theme)
    painted: list = []

    def visit(widget) -> None:
        if getattr(widget, "_sr_theme_keep", False):
            return  # já tem cor própria nos dois temas (o menu lateral azul-marinho)
        try:
            live = getattr(widget, "_sr_born_live", False)
            if live and getattr(widget, "_sr_theme_done", None) == theme:
                pass  # já está pintada, e as trocas de cor seguintes passam por ``live_colors``
            elif live:
                painted.append(widget)
                _theme_new_widget(widget, theme)
            else:
                painted.append(widget)
                options = widget.configure()
                original = getattr(widget, "_sr_theme_original", None)
                if original is None:
                    original = {name: str(widget.cget(name)) for name in roles if name in options}
                    widget._sr_theme_original = original
                elif getattr(widget, "_sr_theme_tracked", False):
                    # As cores claras pedidas pelo programa já ficam guardadas na hora (``live_colors``).
                    for name in roles:
                        if name in options and name not in original:
                            original[name] = str(widget.cget(name))
                else:
                    applied = getattr(widget, "_sr_theme_applied", {})
                    for name in original:
                        current = str(widget.cget(name))
                        if name in applied and current != applied[name] and current != original[name]:
                            original[name] = current
                updates = {
                    name: color_for_theme(value, roles[name], theme)
                    for name, value in original.items()
                }
                if updates:
                    _LIVE["applying"] = True
                    try:
                        widget.configure(**updates)
                    finally:
                        _LIVE["applying"] = False
                    widget._sr_theme_applied = updates
            children = widget.winfo_children()
        except (AttributeError, RuntimeError, TclError, ValueError):
            return
        for child in children:
            visit(child)

    visit(root)
    return painted


def apply_ttk_theme(style, theme: str, names: list[str], original: dict) -> None:
    """Recolor ttk style definitions while keeping their light configuration."""
    _LIVE["styles"] = original
    _LIVE["applying"] = True
    try:
        _apply_ttk_theme(style, theme, names, original)
    finally:
        _LIVE["applying"] = False


def _style_color(name: str, key: str, value, theme: str):
    if normalized_theme(theme) == "dark" and key in TTK_DARK.get(name, {}):
        return TTK_DARK[name][key]
    return color_for_theme(str(value), TTK_ROLES[key], theme)


def _apply_ttk_theme(style, theme: str, names: list[str], original: dict) -> None:
    for name in names:
        try:
            current = style.configure(name) or {}
            if name not in original:
                original[name] = (
                    {key: value for key, value in current.items() if key in TTK_ROLES},
                    {key: value for key, value in (style.map(name) or {}).items() if key in TTK_ROLES},
                )
            config, state_map = original[name]
            updates = {key: color_for_theme(str(value), TTK_ROLES[key], theme)
                       for key, value in config.items()}
            if normalized_theme(theme) == "dark":
                updates.update(TTK_DARK.get(name, {}))
            if updates:
                style.configure(name, **updates)
            mapped = {
                key: [(*states, color_for_theme(str(value), TTK_ROLES[key], theme))
                      for *states, value in values]
                for key, values in state_map.items()
            }
            if mapped:
                style.map(name, **mapped)
        except (TclError, ValueError):
            continue
