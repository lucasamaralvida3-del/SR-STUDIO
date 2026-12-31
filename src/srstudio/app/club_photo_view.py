"""Escolher a foto do produto que vai para o Clube: no banco de fotos, no computador ou copiada do Google (Beta 2.13)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, ttk

from PIL import Image, ImageTk

from srstudio.app.background import run_background
from srstudio.app.design import COLORS, FONT
from srstudio.app.fitting import wrap
from srstudio.app.ui_kit import Tooltip
from srstudio.diagnostics.error_log import explain
from srstudio.images.web_search import clipboard_picture, open_image_search
from srstudio.products import club_send
from srstudio.products.club_photos import GROUPS, PhotoBank
from srstudio.products.club_send import Photo

COLUMNS, SHOWN, SIDE = 5, 15, 112


class PhotoChooser(tk.Toplevel):
    def __init__(self, parent, bank: PhotoBank, name: str, use: Callable[[Photo], None]) -> None:
        super().__init__(parent)
        self.bank, self.use = bank, use
        self._images: list[ImageTk.PhotoImage] = []
        self._after, self._asked = None, 0
        self.title("SR Studio · Escolher a foto")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=COLORS.surface)
        top = parent.winfo_toplevel()
        self.geometry(f"740x676+{top.winfo_rootx() + max(0, (top.winfo_width() - 740) // 2)}+{top.winfo_rooty() + max(0, (top.winfo_height() - 676) // 3)}")
        head = tk.Frame(self, bg=COLORS.surface)
        head.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(head, text="Procurar no banco de fotos", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 15, "bold"), anchor="w").pack(fill="x")
        self.query = tk.StringVar(self, name)
        entry = ttk.Entry(head, textvariable=self.query, font=(FONT["family"], 12))
        entry.pack(fill="x", pady=(6, 0))
        entry.bind("<KeyRelease>", lambda _event: self._typed())
        self.note = tk.Label(self, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        self.note.pack(fill="x", padx=20)
        wrap(self.note)
        bar = tk.Frame(self, bg=COLORS.surface)
        bar.pack(side="bottom", fill="x", padx=20, pady=(6, 16))
        ttk.Button(bar, text="Cancelar", style="Ghost.TButton", command=self.destroy).pack(side="right")
        self.file_button = ttk.Button(bar, text="Do computador...", style="Secondary.TButton", command=self.from_file)
        self.file_button.pack(side="left")
        google = ttk.Button(bar, text="Procurar no Google", style="Secondary.TButton", command=self.google)
        google.pack(side="left", padx=8)
        Tooltip(google, "Abre o navegador. Na foto certa, botão direito e Copiar imagem; depois volte e clique em Colar foto.")
        self.paste_button = ttk.Button(bar, text="Colar foto", style="Secondary.TButton", command=self.paste)
        self.paste_button.pack(side="left")
        self.grid_part = tk.Frame(self, bg=COLORS.surface)
        self.grid_part.pack(fill="both", expand=True, padx=20, pady=8)
        self.bind("<Escape>", lambda _event: self.destroy())
        entry.focus_set()
        entry.select_range(0, "end")
        self.after(40, self.search)

    def _say(self, text: str, tone: str = "") -> None:
        self.note.configure(text=text, fg=COLORS.danger if tone == "danger" else COLORS.text_muted)

    def _typed(self) -> None:
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(350, self.search)

    def search(self) -> None:
        self._after = None
        text = " ".join(self.query.get().split())
        self._asked += 1
        asked = self._asked
        if len(text) < 2:
            self._show([])
            return
        self._say("Procurando...")

        def work() -> list[tuple[str, str, bytes]]:
            found, seen = [], set()
            for item in self.bank.ranked(text, 60, .3):
                if item.path in seen or len(found) >= SHOWN:
                    continue
                seen.add(item.path)
                try:
                    found.append((item.name, GROUPS[item.group], club_send.square(Path(item.path).read_bytes())))
                except (OSError, ValueError):
                    continue
            return found
        run_background(self, work, lambda found: self._show(found) if asked == self._asked else None, lambda error: self._say(explain("Banco de fotos", error), "danger"), name="sr-clube-fotos")

    def _show(self, found: list[tuple[str, str, bytes]]) -> None:
        self._images = []
        for child in self.grid_part.winfo_children():
            child.destroy()
        self._say("Clique na foto certa." if found else "Nenhuma foto parecida no banco. Tente só a marca, ou procure no Google.")
        for index, (name, origin, data) in enumerate(found):
            box = tk.Frame(self.grid_part, bg=COLORS.surface, cursor="hand2")
            box.grid(row=index // COLUMNS, column=index % COLUMNS, padx=(0, 14), pady=(0, 6), sticky="n")
            with Image.open(BytesIO(data)) as source:
                image = ImageTk.PhotoImage(source.resize((SIDE, SIDE), Image.Resampling.LANCZOS), master=self)
            self._images.append(image)
            picture = tk.Label(box, image=image, bg="#FFFFFF", highlightthickness=1, highlightbackground=COLORS.border)
            picture._sr_theme_keep = True
            picture.pack()
            label = tk.Label(box, text=name if len(name) <= 34 else name[:33] + "…", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 8), wraplength=SIDE, height=2, justify="center", anchor="n")
            label.pack()
            for widget in (box, picture, label):
                widget.bind("<Button-1>", lambda _event, photo=Photo(data, f"{origin}: {name}"): self.take(photo))

    def take(self, photo: Photo) -> None:
        self.destroy()
        self.use(photo)

    def from_file(self, path: str = "") -> None:
        path = path or filedialog.askopenfilename(parent=self, title="Foto do produto", filetypes=[("Fotos", "*.jpg *.jpeg *.png *.webp *.bmp"), ("Todos", "*.*")])
        if path:
            try:
                photo = Photo(club_send.square(Path(path).read_bytes()), "Do computador")
            except (OSError, ValueError) as error:
                self._say(explain("Foto para o Clube", error), "danger")
                return
            self.take(photo)

    def google(self) -> None:
        try:
            open_image_search(self.query.get())
        except (ValueError, OSError) as error:
            self._say(str(error), "danger")

    def paste(self) -> None:
        try:
            image = clipboard_picture()
            if image is None:
                raise ValueError("Copie uma foto primeiro: na foto, botão direito e Copiar imagem.")
            out = BytesIO()
            image.convert("RGBA").save(out, "PNG")
            photo = Photo(club_send.square(out.getvalue()), "Copiada")
        except (OSError, ValueError) as error:
            self._say(str(error) if isinstance(error, ValueError) else explain("Colar foto", error), "danger")
            return
        self.take(photo)


__all__ = ["PhotoChooser"]
