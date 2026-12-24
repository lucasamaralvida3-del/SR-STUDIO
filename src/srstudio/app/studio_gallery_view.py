"""Biblioteca de fotos do estúdio de encartes dentro do SR Studio."""
from __future__ import annotations

import shutil
import tkinter as tk
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from srstudio.diagnostics.error_log import explain
from srstudio.app import photo_cutout
from srstudio.app.background import run_background
from srstudio.app.components import card, pill
from srstudio.images import web_search
from srstudio.app.design import COLORS, FONT
from srstudio.app.look import icon_photo
from srstudio.graphics2.studio_gallery import GROUPS, Gallery, GalleryItem, choose_photo, forget_photo, load_gallery

TILE = 136
PHOTO = 112
PAGE = 40
IMAGE_TYPES = [("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"), ("Todos", "*.*")]
TONES = {"studio": "primary", "bank": "success", "chosen": "purple", "pending": "warning", "missing": "danger"}


def thumbnail(path: str, size: int) -> Image.Image:
    """Foto centralizada num quadrado transparente: todas ocupam o mesmo espaço na grade."""
    with Image.open(path) as source:
        source.draft("RGB", (size * 2, size * 2))
        image = source.convert("RGBA")
    image.thumbnail((size, size), Image.Resampling.LANCZOS)
    square = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    square.paste(image, ((size - image.width) // 2, (size - image.height) // 2))
    return square


class StudioGalleryView(tk.Frame):
    def __init__(self, master: tk.Widget, library, products: Callable[[], list], *, on_changed=None,
                 on_review: Callable[[], None] | None = None, group: str = "") -> None:
        super().__init__(master, bg=COLORS.bg)
        self.library = library
        self.products = products
        self.on_changed = on_changed
        self.on_review = on_review
        self.gallery = Gallery()
        self.group = group
        self.page = 0
        self.results: list[GalleryItem] = []
        self.selected: GalleryItem | None = None
        self.target: GalleryItem | None = None  # produto sem foto que está sendo resolvido
        self._photos: OrderedDict[str, ImageTk.PhotoImage] = OrderedDict()
        self._turn = 0
        self._search_after: str | None = None
        self._columns = 0
        self._ready = False
        self.bind("<Destroy>", self._closed)
        self.pack(fill="both", expand=True)
        self._build()
        self.reload()

    # ------------------------------------------------------------------ tela
    def _build(self) -> None:
        top = card(self)
        top.pack(fill="x", pady=(0, 10))
        line = tk.Frame(top, bg=COLORS.surface)
        line.pack(fill="x", padx=14, pady=(12, 6))
        photo = icon_photo(self, "buscar", COLORS.primary, 18)
        if photo is not None:
            tk.Label(line, image=photo, bg=COLORS.surface).pack(side="left", padx=(0, 8))
        self.search = tk.StringVar()
        entry = ttk.Entry(line, textvariable=self.search, width=40)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", self._typed)
        entry.bind("<Escape>", lambda _e: self._search_for(""))
        self.summary = tk.Label(line, text="Carregando fotos...", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]))
        self.summary.pack(side="left", padx=14)
        ttk.Button(line, text="Adicionar foto", style="Primary.TButton", command=self._add).pack(side="right")
        if self.on_review is not None:
            ttk.Button(line, text="Revisar e sincronizar", command=self.on_review).pack(side="right", padx=8)

        self.chips = tk.Frame(top, bg=COLORS.surface)
        self.chips.pack(fill="x", padx=14, pady=(0, 12))
        self._chip_buttons: dict[str, tk.Button] = {}
        for key, text in (("", "Todas"), *((key, value[0]) for key, value in GROUPS.items())):
            button = tk.Button(self.chips, text=text, command=lambda k=key: self._show_group(k), relief="flat", bd=0,
                               bg=COLORS.primary_soft, fg=COLORS.text, padx=12, pady=6, cursor="hand2", font=(FONT["family"], FONT["small"]))
            button.pack(side="left", padx=(0, 6))
            self._chip_buttons[key] = button

        self.banner = tk.Frame(self, bg=COLORS.primary_soft)
        self.banner_text = tk.Label(self.banner, bg=COLORS.primary_soft, fg=COLORS.text, font=(FONT["family"], FONT["small"], "bold"), anchor="w")
        self.banner_text.pack(side="left", padx=14, pady=9)
        ttk.Button(self.banner, text="Cancelar", command=self._stop_choosing).pack(side="right", padx=10, pady=6)

        self.body = tk.Frame(self, bg=COLORS.bg)
        self.body.pack(fill="both", expand=True)
        self.side = card(self.body)
        self.side.pack(side="right", fill="y", padx=(10, 0))
        self.side.pack_propagate(False)
        self.side.configure(width=300)
        grid_card = card(self.body)
        grid_card.pack(side="left", fill="both", expand=True)

        pager = tk.Frame(grid_card, bg=COLORS.surface)
        pager.pack(side="bottom", fill="x", padx=12, pady=(4, 10))
        self.back = ttk.Button(pager, text="Anterior", command=lambda: self._turn_page(-1))
        self.back.pack(side="left")
        self.next = ttk.Button(pager, text="Próxima", command=lambda: self._turn_page(1))
        self.next.pack(side="right")
        self.page_label = tk.Label(pager, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]))
        self.page_label.pack()

        self.canvas = tk.Canvas(grid_card, bg=COLORS.surface, highlightthickness=0, bd=0)
        scroll = ttk.Scrollbar(grid_card, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 6), pady=12)
        self.canvas.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=(12, 0))
        self.grid_frame = tk.Frame(self.canvas, bg=COLORS.surface)
        self._window = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resized)
        self._blank = ImageTk.PhotoImage(Image.new("RGBA", (PHOTO, PHOTO), (0, 0, 0, 0)), master=self)
        # As mesmas peças servem todas as páginas: trocar de página não cria nem destrói nada.
        self.tiles = []
        for index in range(PAGE):
            tile = tk.Label(self.grid_frame, image=self._blank, compound="top", bg=COLORS.surface_alt, fg=COLORS.text,
                            font=(FONT["family"], 8), wraplength=TILE - 10, width=TILE, height=PHOTO + 46, anchor="n", pady=6,
                            highlightthickness=2, highlightbackground=COLORS.surface_alt, cursor="hand2")
            tile._sr_square = True
            tile.bind("<Button-1>", lambda _e, i=index: self._pick(i))
            self.tiles.append(tile)
        self.empty = tk.Label(self.grid_frame, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["body"]), justify="left")
        for widget in (self.canvas, self.grid_frame, self.empty, *self.tiles):
            widget.bind("<MouseWheel>", self._wheel)
            widget.bind("<Button-4>", lambda _e: self.canvas.yview_scroll(-2, "units"))
            widget.bind("<Button-5>", lambda _e: self.canvas.yview_scroll(2, "units"))
        self._show_detail(None)

    def _closed(self, event) -> None:
        """Solta as fotos aqui: descartadas por outra tarefa, elas travariam essa tarefa."""
        if event.widget is self:
            self._photos.clear()
            self._big = self._blank = None

    def _wheel(self, event) -> str:
        if self.grid_frame.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-int(event.delta / 120) * 2 or (-1 if event.delta > 0 else 1), "units")
        return "break"

    def _resized(self, event) -> None:
        columns = max(2, event.width // (TILE + 18))
        if columns != self._columns:
            self._columns = columns
            self._place()

    # --------------------------------------------------------------- conteúdo
    def reload(self) -> None:
        products = list(self.products())
        self._turn += 1
        turn = self._turn
        run_background(self, lambda: load_gallery(products), lambda gallery: self._loaded(gallery, turn), self._load_failed, name="sr-gallery")

    def _loaded(self, gallery: Gallery, turn: int) -> None:
        if turn < self._turn:
            return  # já pediram outra atualização depois desta
        self.gallery = gallery
        self._ready = True
        if self.group == "missing" and not gallery.count("missing"):
            self.group = ""
        self._refresh(keep_page=True)

    def _load_failed(self, error: Exception) -> None:
        self.summary.configure(text="Não consegui abrir a biblioteca de fotos.")
        messagebox.showerror("Biblioteca de fotos", explain("Biblioteca de fotos", error), parent=self)

    def _typed(self, _event=None) -> None:
        if self._search_after is not None:
            self.after_cancel(self._search_after)
        self._search_after = self.after(160, self._refresh)

    def _search_for(self, text: str) -> None:
        self.search.set(text)
        self._refresh()

    def _show_group(self, group: str) -> None:
        self.group = group
        self._refresh()

    def _turn_page(self, step: int) -> None:
        self.page += step
        self._show_page()

    def _refresh(self, keep_page: bool = False) -> None:
        self._search_after = None
        self.results = self.gallery.find(self.search.get(), self.group)
        if not keep_page:
            self.page = 0
        for key, button in self._chip_buttons.items():
            count = self.gallery.count(key)
            active = key == self.group
            button.configure(text=f"{GROUPS[key][0] if key else 'Todas'}  {count}",
                             bg=COLORS.primary if active else COLORS.primary_soft, fg="#FFFFFF" if active else COLORS.text,
                             activebackground=COLORS.primary_hover if active else COLORS.primary_soft_hover,
                             activeforeground="#FFFFFF" if active else COLORS.text)
            if key not in ("", "studio") and not count and not active:
                button.pack_forget()
            elif not button.winfo_manager():
                button.pack(side="left", padx=(0, 6))
        found = len(self.results)
        self.summary.configure(text=f"{found} produto(s) sem foto" if self.group == "missing" else f"{found} foto(s)")
        ids = {item.id: item for item in self.results}
        chosen = ids.get(self.selected.id) if self.selected is not None else None
        self._show_detail(chosen or (self.results[0] if self.results else None))
        self._show_page()

    def _page_items(self) -> list[GalleryItem]:
        return self.results[self.page * PAGE:(self.page + 1) * PAGE]

    def _show_page(self) -> None:
        pages = max(1, (len(self.results) + PAGE - 1) // PAGE)
        self.page = min(max(0, self.page), pages - 1)
        self.page_label.configure(text=f"Página {self.page + 1} de {pages}")
        self.back.state(["!disabled"] if self.page else ["disabled"])
        self.next.state(["!disabled"] if self.page < pages - 1 else ["disabled"])
        items = self._page_items()
        for tile, item in zip(self.tiles, items):
            name = " ".join(item.name.split())
            tile.configure(text=name if len(name) <= 52 else name[:50].rstrip() + "…", image=self._photos.get(item.path) or self._blank)
        self._mark_selected()
        self._place()
        self.canvas.yview_moveto(0)
        self._turn_photos(items)

    def _place(self) -> None:
        if not self._columns:
            return
        count = len(self._page_items())
        for index, tile in enumerate(self.tiles):
            if index < count:
                tile.grid(row=index // self._columns, column=index % self._columns, padx=5, pady=5)
            else:
                tile.grid_remove()
        if count:
            self.empty.grid_remove()
            return
        if not self._ready:
            text = "Abrindo as fotos..."
        elif self.group == "missing":
            text = "Nenhum produto do projeto está sem foto."
        elif self.search.get().strip():
            text = "Nenhuma foto com essas palavras.\nTente só o nome principal, por exemplo: PICANHA."
        else:
            text = "Nenhuma foto aqui ainda."
        self.empty.configure(text=text)
        self.empty.grid(row=0, column=0, columnspan=self._columns, padx=24, pady=40)

    def _turn_photos(self, items: list[GalleryItem]) -> None:
        """Abre as fotos da página fora da janela e mostra cada uma assim que fica pronta."""
        wanted = [item.path for item in items if item.path and item.path not in self._photos]
        if not wanted:
            return
        page = tuple(item.id for item in items)

        def work(progress) -> None:
            for path in wanted:
                if tuple(item.id for item in self._page_items()) != page:
                    return  # a pessoa já mudou de página
                try:
                    progress((path, thumbnail(path, PHOTO)))
                except (OSError, ValueError):
                    continue

        run_background(self, work, lambda _none: None, lambda _error: None, progress=self._photo_ready, name="sr-gallery-photos")

    def _photo_ready(self, ready: tuple[str, Image.Image]) -> None:
        if self._blank is None:
            return
        path, image = ready
        photo = self._photos[path] = ImageTk.PhotoImage(image, master=self)
        items = self._page_items()
        for tile, item in zip(self.tiles, items):
            if item.path == path:
                tile.configure(image=photo)
        visible = {item.path for item in items}
        while len(self._photos) > PAGE * 5:
            oldest = next((key for key in self._photos if key not in visible), None)
            if oldest is None:
                break
            del self._photos[oldest]

    def _mark_selected(self) -> None:
        for tile, item in zip(self.tiles, self._page_items()):
            active = self.selected is not None and item.id == self.selected.id
            tile.configure(highlightbackground=COLORS.primary if active else COLORS.surface_alt,
                           bg=COLORS.primary_soft if active else COLORS.surface_alt)

    def _pick(self, index: int) -> None:
        items = self._page_items()
        if index < len(items):
            self._show_detail(items[index])
            self._mark_selected()

    # ------------------------------------------------------------------ foto
    def _show_detail(self, item: GalleryItem | None) -> None:
        self.selected = item
        for child in self.side.winfo_children():
            if not getattr(child, "_sr_corner", False):
                child.destroy()
        box = tk.Frame(self.side, bg=COLORS.surface)
        box.pack(fill="both", expand=True, padx=16, pady=16)
        buttons = tk.Frame(box, bg=COLORS.surface)  # primeiro o lugar dos botões: em tela baixa eles ficavam sem espaço
        if item is not None:
            buttons.pack(side="bottom", fill="x")
        if item is None:
            tk.Label(box, text="Clique em uma foto para ver maior, trocar ou salvar.", bg=COLORS.surface, fg=COLORS.text_muted,
                     font=(FONT["family"], FONT["small"]), wraplength=250, justify="left").pack(anchor="w", pady=20)
            return
        if item.path:
            preview = tk.Label(box, bg=COLORS.surface_alt, image=self._blank, width=264, height=230)
            preview.pack()
            try:
                self._big = ImageTk.PhotoImage(thumbnail(item.path, 220), master=self)
                preview.configure(image=self._big)
            except (OSError, ValueError):
                preview.configure(image="", text="Esta foto não pôde ser aberta.", fg=COLORS.text_muted)
        tk.Label(box, text=" ".join(item.name.split()), bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 11, "bold"), wraplength=262,
                 justify="left").pack(anchor="w", pady=(12, 6))
        title, detail = GROUPS[item.group]
        pill(box, title, TONES[item.group]).pack(anchor="w")
        tk.Label(box, text=detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), wraplength=262,
                 justify="left").pack(anchor="w", pady=(6, 12))

        def action(text: str, command: Callable[[], None], style: str = "TButton") -> None:
            ttk.Button(buttons, text=text, style=style, command=command).pack(fill="x", pady=3)

        if item.group == "missing":
            action("Escolher na biblioteca", lambda: self._choose_for(item), "Primary.TButton")
            action("Pesquisar no Google Imagens", lambda: self._search_web(item))
            action("Colar imagem copiada", lambda: self._paste(item))
            action("Usar foto do computador", lambda: self._replace(item))
            tk.Label(buttons, text="No Google, clique com o botão direito na foto e escolha \"Copiar imagem\". Depois volte aqui e cole.",
                     bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), wraplength=262,
                     justify="left").pack(anchor="w", pady=(8, 0))
            return
        if self.target is not None and item.group != "pending":
            action("Usar esta foto no produto", self._use_for_target, "Primary.TButton")
        if item.group == "pending":
            action("Aprovar para os encartes", lambda: self._approve(item), "Primary.TButton")
        else:
            action("Trocar a foto", lambda: self._replace(item), "TButton" if self.target else "Primary.TButton")
            action("Usar em outro produto", lambda: self._use_elsewhere(item))
        if item.group == "chosen":
            action("Voltar à foto do banco", lambda: self._forget(item))
        action("Salvar no computador", lambda: self._save_copy(item))

    def _changed(self, message: str) -> None:
        self._notify(message, "success")
        if self.on_changed is not None:
            self.on_changed()
        self.reload()

    def _notify(self, message: str, tone: str) -> None:
        toast = getattr(self._root(), "toast", None)
        if toast is not None:
            toast.show(message, tone, 4200)

    def _import(self, name: str, photo: str, product_id: str = "") -> None:
        """Foto que veio de fora: o fundo sai antes de ela ser guardada."""
        if not photo_cutout.wanted(photo):
            self._apply(name, photo, product_id)
            return
        self._notify(f"{name}: tirando o fundo da foto…", "info")

        def done(made: photo_cutout.Made) -> None:
            if self._apply(name, made.path, product_id) and made.note:
                self._notify(f"{name}: {made.note}", "success" if made.cut else "info")
        run_background(self, lambda: photo_cutout.cut(photo), done, lambda _error: self._apply(name, photo, product_id), name="sr-recorte")

    def _apply(self, name: str, photo: str, product_id: str = "") -> bool:
        try:
            choose_photo(name, photo, product_id=product_id)
        except Exception as error:  # noqa: BLE001 - arquivo que não é foto, disco cheio
            messagebox.showerror("Biblioteca de fotos", f"Não consegui usar esta foto.\n\n{explain('Biblioteca de fotos', error)}", parent=self)
            return False
        self._changed(f"{name}: foto atualizada nos próximos encartes.")
        return True

    def _ask_photo(self) -> str:
        return filedialog.askopenfilename(parent=self, title="Foto do produto", filetypes=IMAGE_TYPES)

    def _add(self) -> None:
        path = self._ask_photo()
        if not path:
            return
        name = simpledialog.askstring("Adicionar foto", "Nome do produto, como aparece na planilha:", parent=self)
        if name and name.strip():
            self._import(name.strip(), path)

    def _search_web(self, item: GalleryItem) -> None:
        try:
            web_search.open_image_search(item.name)
        except ValueError as error:
            self._notify(explain("Biblioteca de fotos", error), "warning")
            return
        self._notify("Google Imagens aberto com o nome do produto. Copie a foto e use \"Colar imagem copiada\".", "info")

    def _paste(self, item: GalleryItem) -> None:
        try:
            path = web_search.save_clipboard_image(web_search.clipboard_picture())
        except (ValueError, OSError) as error:
            self._notify(explain("Biblioteca de fotos", error), "warning")
            return
        self._import(item.name, str(path), item.product_id)

    def _replace(self, item: GalleryItem) -> None:
        path = self._ask_photo()
        if path:
            self._import(item.name, path, item.product_id)

    def _use_elsewhere(self, item: GalleryItem) -> None:
        name = simpledialog.askstring("Usar em outro produto", "Nome do outro produto, como aparece na planilha:", parent=self)
        if name and name.strip():
            self._apply(name.strip(), item.path)

    def _choose_for(self, item: GalleryItem) -> None:
        """Procura as parecidas e deixa o produto esperando a escolha."""
        self.target = item
        self.banner_text.configure(text=f"Escolhendo a foto de {' '.join(item.name.split())}")
        self.banner.pack(fill="x", pady=(0, 10), before=self.body)
        self.group = ""
        words = [word for word in item.words.split() if word.isalpha() and len(word) > 2]
        # Do mais específico ao mais geral, até aparecer alguma foto.
        query = next((" ".join(words[:size]) for size in (3, 2, 1) if words[:size] and self.gallery.find(" ".join(words[:size]))), "")
        self._search_for(query)

    def _use_for_target(self) -> None:
        item, target = self.selected, self.target
        if item is not None and target is not None and self._apply(target.name, item.path, target.product_id):
            self._stop_choosing(group="missing")

    def _stop_choosing(self, group: str = "missing") -> None:
        self.target = None
        self.banner.pack_forget()
        self.group = group
        self._search_for("")

    def _approve(self, item: GalleryItem) -> None:
        try:
            self.library.set_review_status(item.id, "accepted")
        except (KeyError, OSError, ValueError) as error:
            messagebox.showerror("Biblioteca de fotos", f"Não consegui aprovar esta foto.\n\n{explain('Biblioteca de fotos', error)}", parent=self)
            return
        self._changed("Foto aprovada: o estúdio já pode usar.")

    def _forget(self, item: GalleryItem) -> None:
        if messagebox.askyesno("Voltar à foto do banco", f"Desfazer a foto que você escolheu para {item.name}?", parent=self):
            forget_photo(item)
            self._changed("O produto voltou a usar a foto do banco.")

    def _save_copy(self, item: GalleryItem) -> None:
        source = Path(item.path)
        name = "".join(c for c in " ".join(item.name.split()) if c not in '\\/:*?"<>|').strip() or "foto"
        path = filedialog.asksaveasfilename(parent=self, title="Salvar foto", initialfile=f"{name}.png", defaultextension=".png",
                                            filetypes=[("PNG", "*.png"), ("JPG", "*.jpg")])
        if not path:
            return
        try:
            target = Path(path)
            if target.suffix.lower() == source.suffix.lower():
                shutil.copyfile(source, target)
            else:
                with Image.open(source) as opened:
                    image = opened.convert("RGBA")
                if target.suffix.lower() in (".jpg", ".jpeg"):
                    white = Image.new("RGB", image.size, "white")
                    white.paste(image, mask=image.getchannel("A"))
                    white.save(target, quality=95)
                else:
                    image.save(target)
        except (OSError, ValueError) as error:
            messagebox.showerror("Salvar foto", explain("Biblioteca de fotos", error), parent=self)
            return
        self._notify(f"Foto salva em {target.name}.", "success")
