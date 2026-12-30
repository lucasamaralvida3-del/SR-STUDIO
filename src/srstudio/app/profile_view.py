"""Quem está usando, no canto de cima: só o nome; clicar abre as opções do perfil (Beta 1.20)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont, ImageTk

from srstudio.app import shell_look as shell
from srstudio.app.design import COLORS, FONT
from srstudio.app.look import icon_photo, rounded


def initials(name: str) -> str:
    words = [word for word in str(name or "").split() if word[:1].isalnum()]
    if not words:
        return "SR"
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()


def avatar_image(name: str, size: int, color: str = shell.LOGO_BLUE) -> Image.Image:
    """Bolinha com as iniciais."""
    image = rounded(size, size, size // 2, (*(int(color[i:i + 2], 16) for i in (1, 3, 5)), 255))
    face = shell._anton(round(size * .42)) or ImageFont.load_default()
    ImageDraw.Draw(image).text((size / 2, size / 2), initials(name), font=face, fill="#FFFFFF", anchor="mm")
    return image


@dataclass(frozen=True, slots=True)
class ProfileOption:
    icon: str
    text: str
    command: Callable[[], object]
    detail: str = ""


class PersonChip:
    """A bolinha com as iniciais e o nome; o nível fica dentro do menu. ``frame`` ganha os cantos redondos dos cartões."""

    def __init__(self, parent: tk.Widget, command: Callable[[], object]) -> None:
        self.frame = frame = tk.Frame(parent, bg=COLORS.surface, highlightthickness=1, highlightbackground=COLORS.border, highlightcolor=COLORS.primary,
                                      cursor="hand2", takefocus=1)
        self.picture = tk.Label(frame, bg=COLORS.surface, bd=0, cursor="hand2")
        self.picture.pack(side="left", padx=(7, 0), pady=4)
        self.name = tk.Label(frame, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 10, "bold"), cursor="hand2")
        self.name.pack(side="left", padx=(8, 4))
        self.arrow = tk.Label(frame, text="▾", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 13), cursor="hand2")
        self.arrow.pack(side="left", padx=(0, 9))
        for part in (frame, self.picture, self.name, self.arrow):
            part.bind("<Button-1>", lambda _event: command())
        for key in ("<Return>", "<space>"):
            frame.bind(key, lambda _event: command())
        self.show("")

    def show(self, name: str) -> None:
        self.shown = name
        self._photo = ImageTk.PhotoImage(avatar_image(name, 30), master=self.frame)
        self.picture.configure(image=self._photo)
        self.name.configure(text=name or "Entrar")


class ProfilePanel:
    """O menu do perfil, logo abaixo do nome. Clicar fora ou Esc fecha."""

    WIDTH = 300

    def __init__(self, anchor: tk.Widget, name: str, level: str, detail: str, options: list[ProfileOption], on_close: Callable[[], None]) -> None:
        self.anchor, self.on_close, self.alive = anchor, on_close, True
        root = anchor.winfo_toplevel()
        self.window = window = tk.Toplevel(root)
        window.withdraw()
        window.overrideredirect(True)
        window.transient(root)
        window.attributes("-topmost", True)
        frame = tk.Frame(window, bg=COLORS.surface, highlightthickness=1, highlightbackground=COLORS.border_strong)
        frame.pack(fill="both", expand=True)
        head = tk.Frame(frame, bg=COLORS.surface)
        head.pack(fill="x", padx=16, pady=(15, 11))
        self._photo = ImageTk.PhotoImage(avatar_image(name, 46), master=window)
        tk.Label(head, image=self._photo, bg=COLORS.surface, bd=0).pack(side="left")
        words = tk.Frame(head, bg=COLORS.surface)
        words.pack(side="left", fill="x", expand=True, padx=(12, 0))
        tk.Label(words, text=name or "Ninguém entrou", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(words, text=f"{level} · {detail}" if level and detail else level or detail, bg=COLORS.surface, fg=COLORS.text_muted,
                 font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=self.WIDTH - 100).pack(fill="x")
        tk.Frame(frame, bg=COLORS.border, height=1).pack(fill="x")
        rows = tk.Frame(frame, bg=COLORS.surface)
        rows.pack(fill="x", padx=6, pady=6)
        self.rows: dict[str, tk.Frame] = {}
        for option in options:
            self._row(rows, option)
        window.update_idletasks()
        height = frame.winfo_reqheight()
        x = anchor.winfo_rootx() + anchor.winfo_width() - self.WIDTH
        window.geometry(f"{self.WIDTH}x{height}+{max(0, x)}+{anchor.winfo_rooty() + anchor.winfo_height() + 6}")
        window.deiconify()
        window.lift()
        window.bind("<Escape>", lambda _event: self.close())
        # O clique que abriu o menu ainda está acontecendo: só depois dele "clicar fora" passa a valer.
        self._bound = root.after(120, self._watch)
        try:
            window.focus_force()
        except tk.TclError:
            pass

    def _row(self, parent: tk.Frame, option: ProfileOption) -> None:
        row = tk.Frame(parent, bg=COLORS.surface, cursor="hand2")
        row.pack(fill="x")
        icon = tk.Label(row, image=icon_photo(self.window, option.icon, COLORS.primary, 18) or "", bg=COLORS.surface, bd=0, cursor="hand2")
        icon.pack(side="left", padx=(12, 11), pady=9)
        text = tk.Label(row, text=option.text, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"]), anchor="w", cursor="hand2")
        text.pack(side="left", fill="x", expand=True)
        parts = [row, icon, text]
        if option.detail:
            value = tk.Label(row, text=option.detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), cursor="hand2")
            value.pack(side="right", padx=(6, 12))
            parts.append(value)

        def paint(color: str) -> None:
            for part in parts:
                part.configure(bg=color)

        def chosen(_event=None) -> None:
            self.close()
            option.command()

        for part in parts:
            part.bind("<Button-1>", chosen)
            part.bind("<Enter>", lambda _event: paint(COLORS.surface_hover))
            part.bind("<Leave>", lambda _event: paint(COLORS.surface))
        self.rows[option.text] = row

    def _watch(self) -> None:
        self._bound = None
        if self.alive and self.window.winfo_exists():
            self.window.bind("<FocusOut>", self._left)
            root = self.anchor.winfo_toplevel()
            first = not hasattr(root, "_person_menu_open")
            root._person_menu_open = self
            if first:  # uma ligação por janela: abrir o menu cem vezes deixava cem avisos em cada clique
                root.bind("<Button-1>", lambda _event: root._person_menu_open.close(), add="+")

    def _left(self, _event=None) -> None:
        """Alt+Tab ou clique em outra janela. O foco que só troca de linha dentro do menu não fecha."""
        self.window.after(60, self._check_focus)

    def _check_focus(self) -> None:
        if not self.alive:
            return
        try:
            now = self.window.focus_get()
        except (KeyError, tk.TclError):
            now = None
        if now is None or not str(now).startswith(str(self.window)):
            self.close()

    def close(self) -> None:
        if not self.alive:
            return
        self.alive = False
        try:
            if self._bound is not None:
                self.anchor.winfo_toplevel().after_cancel(self._bound)
            self.window.destroy()
        except tk.TclError:
            pass
        self.on_close()


__all__ = ["PersonChip", "ProfileOption", "ProfilePanel", "avatar_image", "initials"]
