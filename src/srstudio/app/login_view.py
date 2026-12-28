"""Tela de login do SR Studio (visual aprovado na Beta 1.11).

Aparece toda vez que o programa abre. Guarda só o nome do último usuário; o PIN é digitado sempre.
Sem internet, entra quem já entrou neste PC: o ``access.Door`` guarda uma conferência embaralhada do PIN,
nunca o PIN.
"""
from __future__ import annotations

import math
import time
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from typing import Any

from PIL import Image, ImageDraw

from srstudio import access
from srstudio.app import shell_look as shell
from srstudio.app.background import run_background
from srstudio.app.design import FONT
from srstudio.app.look import icon_image, polish
from srstudio.mobile.cloud import WrongStoreCode

SIZE = (1200, 720)
PANEL = 500
LIGHT = "#F4F6FB"
INK = "#0B1C3F"
MUTED = "#5B6B8C"
FIELD_EDGE = "#D5DBE8"
ERROR_BG = "#FDECEC"
ERROR_INK = "#8A1C1A"
WARN_BG = "#FFF4D6"
WARN_INK = "#6B4A00"
# As palavras que trocam na frase, cada uma com a cor da sua área.
WORDS = (("os cartazes", "#FF6B66"), ("os encartes", "#FF9A4D"), ("as ofertas da TV", "#2DD4BF"))
WORD_MS = 2000
# Formas apagadas que passeiam no fundo: cor, tamanho, posição (no desenho de 500 px), duração e atraso.
SHAPES = (("#2C4BFA", 220, (500 - 70 - 220 + 110, 90 + 110), 9000, 0),
          ("#F97316", 140, (-50 + 70, 720 - 110 - 70), 11000, 3000),
          ("#DB2777", 90, (500 - 60 - 45, 720 - 40 - 45), 7500, 5500))


def greeting(hour: int) -> str:
    if 5 <= hour < 12:
        return "BOM DIA!"
    if 12 <= hour < 18:
        return "BOA TARDE!"
    return "BOA NOITE!"


def login_frame(ms: float) -> dict[str, Any]:
    """Onde está cada parte que se mexe no instante ``ms`` (no desenho de 1200x720)."""
    tiles = [-16 * (0.5 - 0.5 * math.cos(2 * math.pi * ((ms / 2400) - index * .05))) for index in range(7)]
    shapes = []
    for _color, _size, _spot, period, delay in SHAPES:
        phase = ((ms + delay) % (2 * period)) / period
        swing = phase if phase <= 1 else 2 - phase  # vai e volta
        eased = 0.5 - 0.5 * math.cos(math.pi * swing)
        shapes.append({"dx": 70 * eased, "dy": -90 * eased, "angle": 40 * eased})
    shine = ((ms % 2500) / 2500) * 1.6 - 0.3  # de antes da barra até depois dela
    index = int(ms // WORD_MS) % len(WORDS)
    within = (ms % WORD_MS) / WORD_MS
    # Entra subindo, fica, sai subindo.
    if within < .15:
        word_y, word_alpha = 1 - within / .15, within / .15
    elif within > .85:
        word_y, word_alpha = -(within - .85) / .15, 1 - (within - .85) / .15
    else:
        word_y, word_alpha = 0.0, 1.0
    return {"tiles": tiles, "shapes": shapes, "shine": shine, "word": index, "word_y": word_y, "word_alpha": word_alpha}


def _rgb(color: str) -> tuple[int, int, int]:
    return shell._rgb(color)


def _soft_square(color: str, size: int, angle: float, scale: float) -> Image.Image:
    """Quadrado de cantos redondos, bem apagado sobre o azul-marinho (16%), girado."""
    side = max(4, round(size * scale))
    base = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    ImageDraw.Draw(base).rounded_rectangle((0, 0, side - 1, side - 1), radius=round(28 * scale), fill=(*_rgb(color), 41))
    return base.rotate(angle, resample=Image.BICUBIC, expand=True)


def _bar(width: int, height: int, shine: float | None) -> Image.Image:
    bar = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=height // 2, fill=255)
    colors = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(colors)
    step = width / 7
    for index, (_icon, color) in enumerate(shell.OPENING_TILES):
        draw.rectangle((round(index * step), 0, round((index + 1) * step), height), fill=(*_rgb(color), 255))
    if shine is not None:
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        center, half = shine * width, width * .15
        pixels = glow.load()
        for x in range(width):
            amount = max(0.0, 1 - abs(x - center) / half)
            for y in range(height):
                pixels[x, y] = (255, 255, 255, round(140 * amount))
        colors = Image.alpha_composite(colors, glow)
    bar.paste(colors, (0, 0), mask)
    return bar


class LoginScreen(tk.Toplevel):
    """A tela de entrar. ``done(pessoa)`` quando entra; fechar a janela chama ``closed`` (o programa fecha)."""

    def __init__(self, parent: tk.Misc, door: access.Door, ask: Callable[[dict[str, Any]], dict[str, Any]], done: Callable[[access.Person], None], *,
                 closed: Callable[[], None] | None = None, connected: Callable[[], bool] | None = None,
                 connect: Callable[[str], None] | None = None, version: str = "", now: datetime | None = None,
                 first_use: Callable[[access.Person, str], None] | None = None) -> None:
        super().__init__(parent)
        self.withdraw()  # só aparece pronta: sem o instante em branco enquanto monta
        self._sr_theme_keep = True  # mesma cara no tema claro e no escuro
        self.door, self.ask, self.done, self.closed = door, ask, done, closed
        self.connected, self.connect = connected or (lambda: True), connect
        self.first_use = first_use  # senha criada por outra pessoa: oferece a troca
        self.title("SR Studio — Entrar")
        self.configure(bg=LIGHT)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.update_idletasks()
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.k = k = max(.6, min(1.0, (screen_w - 60) / SIZE[0], (screen_h - 110) / SIZE[1]))
        width, height = round(SIZE[0] * k), round(SIZE[1] * k)
        self.geometry(f"{width}x{height}+{(screen_w - width) // 2}+{max(0, (screen_h - height) // 2 - 20)}")
        self.resizable(False, False)
        self.username = tk.StringVar(value=door.last)
        self.pin = tk.StringVar()
        self.status = tk.StringVar()
        self._closed = False
        self._busy = False
        self._showing_pin = False
        self._start = time.perf_counter()
        self._images: dict[Any, Any] = {}
        self._build_panel(round(PANEL * k), height, version, now or datetime.now())
        self._build_form()
        self.draw(0)
        polish(self)
        self.update_idletasks()
        self.deiconify()
        self.after(60, lambda: polish(self))
        self.after(80, self._focus_first)
        self._tick()

    # ---- lado azul-marinho, com movimento ---------------------------------------------------
    def _photo(self, key, build):
        if key not in self._images:
            from PIL import ImageTk

            image = build()
            self._images[key] = None if image is None else ImageTk.PhotoImage(image, master=self)
        return self._images[key]

    def _build_panel(self, width: int, height: int, version: str, now: datetime) -> None:
        k = self.k
        self.canvas = c = tk.Canvas(self, width=width, height=height, bg=shell.NAVY, highlightthickness=0, bd=0)
        c.pack(side="left", fill="y")
        self.shape_items = []
        for color, size, (x, y), _period, _delay in SHAPES:
            item = c.create_image(x * k, y * k, image=self._shape(color, size, 0))
            self.shape_items.append((item, color, size, x, y))
        logo = self._photo(("logo", round(52 * k)), lambda: shell.logo_square(round(52 * k)))
        c.create_image(48 * k, 44 * k, image=logo, anchor="nw")
        c.create_text(48 * k + 26 * k, 44 * k + 26 * k, text="SR", fill="#FFFFFF", font=(FONT["family"], -round(25 * k), "bold"))
        name = self._photo(("name", round(25 * k)), lambda: shell.title_image("SR STUDIO", round(25 * k)))
        if name is not None:
            c.create_image(114 * k, 46 * k, image=name, anchor="nw")
        else:
            c.create_text(114 * k, 46 * k, text="SR STUDIO", anchor="nw", fill="#FFFFFF", font=(FONT["family"], -round(22 * k), "bold"))
        c.create_text(114 * k, 76 * k, text="Supermercado Rodrigues", anchor="nw", fill=shell.BRAND, font=(FONT["family"], -round(14 * k), "bold"))
        hello = greeting(now.hour)
        big = self._photo(("hello", hello, round(64 * k)), lambda: shell.title_image(hello, round(64 * k)))
        top = 290 * k
        if big is not None:
            c.create_image(48 * k, top, image=big, anchor="nw")
        else:
            c.create_text(48 * k, top, text=hello, anchor="nw", fill="#FFFFFF", font=(FONT["family"], -round(52 * k), "bold"))
        line_y = top + 92 * k
        body = (FONT["family"], -round(19 * k))
        self.prefix = c.create_text(48 * k, line_y, text="Entre para criar ", anchor="nw", fill=shell.TEXT_SOFT, font=body)
        x0 = c.bbox(self.prefix)[2]
        self.word_x, self.word_y = x0, line_y
        self.word = c.create_text(x0, line_y, text=WORDS[0][0], anchor="nw", fill=WORDS[0][1], font=(FONT["family"], -round(19 * k), "bold"))
        # Cortinas da cor do fundo: a palavra entra e sai sem aparecer fora da linha.
        line_h = 27 * k
        c.create_rectangle(x0 - 2, line_y - line_h, width, line_y, fill=shell.NAVY, outline=shell.NAVY)
        c.create_rectangle(x0 - 2, line_y + line_h, width, line_y + line_h + 40 * k, fill=shell.NAVY, outline=shell.NAVY)
        c.create_text(48 * k, line_y + line_h + 2 * k, text="do Supermercado Rodrigues.", anchor="nw", fill=shell.TEXT_SOFT, font=body)
        self.tile_items = []
        tiles_y = line_y + 86 * k
        size = round(46 * k)
        for index, (icon, color) in enumerate(shell.OPENING_TILES):
            photo = self._photo(("tile", icon, size), lambda i=icon, col=color: shell.solid_tile(i, col, size))
            x = 48 * k + index * (size + 10 * k)
            item = c.create_image(x, tiles_y, image=photo, anchor="nw")
            self.tile_items.append((item, x, tiles_y))
        self.bar_w, self.bar_h = round((PANEL - 96 - 70) * k), max(4, round(8 * k))
        self.bar_frames = [self._photo(("bar", step), lambda s=step: _bar(self.bar_w, self.bar_h, -0.3 + 1.6 * s / 24)) for step in range(25)]
        self.bar_item = c.create_image(48 * k, height - 46 * k, image=self.bar_frames[0], anchor="w")
        c.create_text(48 * k + self.bar_w + 14 * k, height - 46 * k, text=version, anchor="w", fill="#8FA2CF", font=(FONT["family"], -round(13 * k), "bold"))

    def _shape(self, color: str, size: int, angle: float):
        step = round(angle / 4) * 4  # 11 desenhos por forma bastam para girar sem tremer
        return self._photo(("shape", color, size, step), lambda: _soft_square(color, size, step, self.k))

    def _tick(self) -> None:
        if self._closed:
            return
        try:
            self.draw((time.perf_counter() - self._start) * 1000)
        except tk.TclError:
            self._closed = True
            return
        self.after(33, self._tick)

    def draw(self, ms: float) -> None:
        k, c = self.k, self.canvas
        frame = login_frame(ms)
        for (item, color, size, x, y), spot in zip(self.shape_items, frame["shapes"]):
            c.itemconfigure(item, image=self._shape(color, size, spot["angle"]))
            c.coords(item, (x + spot["dx"]) * k, (y + spot["dy"]) * k)
        for (item, x, y), lift in zip(self.tile_items, frame["tiles"]):
            c.coords(item, x, y + lift * k)
        shine = min(24, max(0, round((frame["shine"] + 0.3) / 1.6 * 24)))
        c.itemconfigure(self.bar_item, image=self.bar_frames[shine])
        text, color = WORDS[frame["word"]]
        c.itemconfigure(self.word, text=text, fill=shell._mix(shell.NAVY, color, frame["word_alpha"]))
        c.coords(self.word, self.word_x, self.word_y + frame["word_y"] * 24 * k)

    # ---- formulário -------------------------------------------------------------------------
    def _font(self, size: int, weight: str = "normal"):
        return (FONT["family"], -max(8, round(size * self.k)), weight)

    def _field(self, parent: tk.Frame, label: str, variable: tk.StringVar, icon: str, *, secret: bool = False) -> tuple[tk.Frame, tk.Entry]:
        tk.Label(parent, text=label, bg=LIGHT, fg=INK, font=self._font(14, "bold"), anchor="w").pack(fill="x", pady=(0, round(7 * self.k)))
        box = tk.Frame(parent, bg="#FFFFFF", highlightthickness=1, highlightbackground=FIELD_EDGE, highlightcolor=shell.LOGO_BLUE, height=round(50 * self.k))
        box.pack(fill="x", pady=(0, round(16 * self.k)))
        box.pack_propagate(False)
        symbol = self._photo(("icon", icon), lambda: icon_image(icon, "#8A97B4", round(20 * self.k)))
        if symbol is not None:
            tk.Label(box, image=symbol, bg="#FFFFFF").pack(side="left", padx=(round(14 * self.k), round(8 * self.k)))
        entry = tk.Entry(box, textvariable=variable, relief="flat", bd=0, bg="#FFFFFF", fg=INK, insertbackground=INK,
                         font=self._font(16), show="•" if secret else "", highlightthickness=0)
        entry.pack(side="left", fill="both", expand=True, padx=(0, round(10 * self.k)))
        entry.bind("<FocusIn>", lambda _e: box.configure(highlightbackground=shell.LOGO_BLUE))
        entry.bind("<FocusOut>", lambda _e: box.configure(highlightbackground=ERROR_INK if box is getattr(self, "_wrong", None) else FIELD_EDGE))
        entry.bind("<Return>", lambda _e: self._enter())
        if secret:
            self.show_button = tk.Label(box, text="Mostrar", bg="#FFFFFF", fg=shell.LOGO_BLUE, font=self._font(13, "bold"), cursor="hand2")
            self.show_button.pack(side="right", padx=(0, round(14 * self.k)))
            self.show_button.bind("<Button-1>", lambda _e: self._toggle_pin())
        return box, entry

    def _build_form(self) -> None:
        k = self.k
        right = tk.Frame(self, bg=LIGHT)
        right.pack(side="left", fill="both", expand=True)
        form = tk.Frame(right, bg=LIGHT, width=round(400 * k))
        form.place(relx=.5, rely=.5, anchor="center", width=round(400 * k))
        tk.Label(form, text="Entrar", bg=LIGHT, fg=INK, font=self._font(30, "bold"), anchor="w").pack(fill="x")
        tk.Label(form, text="Use a mesma conta do aplicativo do celular.", bg=LIGHT, fg=MUTED, font=self._font(15), anchor="w",
                 justify="left", wraplength=round(400 * k)).pack(fill="x", pady=(round(2 * k), round(20 * k)))
        self.user_box, self.user_entry = self._field(form, "Usuário", self.username, "usuarios")
        self.pin_box, self.pin_entry = self._field(form, "PIN", self.pin, "conferir", secret=True)
        # Aviso de erro: some quando não há o que dizer.
        self.alert = tk.Frame(form, bg=ERROR_BG, highlightthickness=1, highlightbackground=ERROR_BG)
        dot = tk.Label(self.alert, text="!", bg="#E5322D", fg="#FFFFFF", font=self._font(13, "bold"), width=2)
        dot.pack(side="left", padx=(round(12 * k), round(8 * k)), pady=round(10 * k))
        self.alert_text = tk.Label(self.alert, textvariable=self.status, bg=ERROR_BG, fg=ERROR_INK, font=self._font(14, "bold"),
                                   anchor="w", justify="left", wraplength=round(330 * k))
        self.alert_text.pack(side="left", fill="x", expand=True, pady=round(10 * k), padx=(0, round(10 * k)))
        self.alert_anchor = tk.Frame(form, bg=LIGHT, height=1)
        self.alert_anchor.pack(fill="x")
        self.button = tk.Button(form, text="Entrar", command=self._enter, bg=shell.LOGO_BLUE, fg="#FFFFFF", activebackground="#2440E0",
                                activeforeground="#FFFFFF", relief="flat", bd=0, cursor="hand2", font=self._font(17, "bold"),
                                disabledforeground="#DCE3F5", highlightthickness=0)
        self.button.pack(fill="x", ipady=round(13 * k), pady=(round(6 * k), round(10 * k)))
        self.button.bind("<Enter>", lambda _e: self.button.configure(bg="#3A58FF") if not self._busy else None)
        self.button.bind("<Leave>", lambda _e: self.button.configure(bg=shell.LOGO_BLUE) if not self._busy else None)
        # Este PC ainda não está ligado à loja: sem isso ninguém consegue entrar.
        self.link_box = tk.Frame(form, bg=WARN_BG, highlightthickness=1, highlightbackground=WARN_BG)
        self.link_text = tk.Label(self.link_box, text="Este PC ainda não está ligado à loja. Ligue com o código do PC para poder entrar.", bg=WARN_BG,
                 fg=WARN_INK, font=self._font(13, "bold"), justify="left", anchor="w", wraplength=round(370 * k))
        self.link_text.pack(fill="x", padx=round(12 * k), pady=(round(10 * k), round(4 * k)))
        link = self.link = tk.Label(self.link_box, text="Ligar este PC à loja", bg=WARN_BG, fg=shell.LOGO_BLUE, font=self._font(13, "bold"), cursor="hand2", anchor="w")
        link.pack(fill="x", padx=round(12 * k), pady=(0, round(10 * k)))
        link.bind("<Button-1>", lambda _e: self._link_store())
        self.footer = tk.Label(form, text="Sem internet? Você entra com a conta que já usou neste PC.\nEsqueceu o PIN? Peça para o administrador em Contas e acesso.",
                               bg=LIGHT, fg=MUTED, font=self._font(13), justify="left", anchor="w", wraplength=round(400 * k))
        self.footer.pack(fill="x")
        self._paint_link()

    def _paint_link(self, *, wrong: bool = False) -> None:
        if wrong:  # o código colado antes não serve: sem isto não havia como trocar
            self.link_text.configure(text="No PC principal, clique no seu nome e abra Contas e acesso, PCs da loja, Copiar código.")
            self.link.configure(text="Colar o código certo")
        if self.connected() and not wrong:
            self.link_box.pack_forget()
        elif not self.link_box.winfo_ismapped():
            self.link_box.pack(fill="x", pady=(0, round(10 * self.k)), before=self.footer)

    def _focus_first(self) -> None:
        try:
            self.lift()
            self.focus_force()
            (self.pin_entry if self.username.get() else self.user_entry).focus_set()
        except tk.TclError:
            pass

    def _toggle_pin(self) -> None:
        self._showing_pin = not self._showing_pin
        self.pin_entry.configure(show="" if self._showing_pin else "•")
        self.show_button.configure(text="Esconder" if self._showing_pin else "Mostrar")

    def _say(self, message: str) -> None:
        self.status.set(message)
        if message:
            if not self.alert.winfo_ismapped():
                self.alert.pack(fill="x", pady=(0, round(14 * self.k)), after=self.alert_anchor)
            self._wrong = self.pin_box
            self.pin_box.configure(highlightbackground="#E5322D")
        else:
            self.alert.pack_forget()
            self._wrong = None
            self.pin_box.configure(highlightbackground=FIELD_EDGE)
        self.after(20, lambda: polish(self))

    def _link_store(self) -> None:
        from tkinter import simpledialog

        code = simpledialog.askstring("Ligar este PC à loja", "Cole o código do PC.\n\nEle fica no PC principal: clique no seu nome e abra\nContas e acesso, PCs da loja, Copiar código.\nO código do celular não serve aqui.", show="*", parent=self)
        if not code or self.connect is None:
            return
        try:
            self.connect(code.strip())
        except (OSError, ValueError) as error:
            self._say(str(error) or "Não foi possível ligar este PC à loja.")
            return
        self._say("")
        self._paint_link()

    def _enter(self) -> None:
        if self._busy:
            return
        if not self.connected():
            self._say("Ligue este PC à loja antes de entrar.")
            return
        username, pin = self.username.get(), self.pin.get()
        self._busy = True
        self.button.configure(text="Entrando…", state="disabled", bg="#6D83FB")

        def failed(error: Exception) -> None:
            self._busy = False
            self.button.configure(text="Entrar", state="normal", bg=shell.LOGO_BLUE)
            self.pin.set("")
            self._say(str(error) or "Não foi possível entrar.")
            if isinstance(error, WrongStoreCode) and self.connect is not None:
                self._paint_link(wrong=True)
            self.pin_entry.focus_set()

        def entered(person: access.Person) -> None:
            self._closed = True
            self.destroy()
            self.done(person)
            if person.given_pin and self.first_use is not None:
                self.first_use(person, pin)
        run_background(self, lambda: self.door.enter(username, pin, self.ask), entered, failed, name="sr-login")

    def _close(self) -> None:
        self._closed = True
        self.destroy()
        if self.closed is not None:
            self.closed()
