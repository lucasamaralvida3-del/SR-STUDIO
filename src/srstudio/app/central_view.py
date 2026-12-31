"""Central 5.0: o que precisa de atenção hoje, consulta de preço e os cartazes já feitos (Beta 1.20)."""
from __future__ import annotations

import sqlite3
import tkinter as tk
from datetime import date, datetime
from tkinter import messagebox, ttk

from srstudio import access
from srstudio.app.background import run_background
from srstudio.app.ciss_login import CissLoginWindow
from srstudio.app.components import TONE_COLORS, card, page_header
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.fitting import wrap
from srstudio.app.look import icon_label
from srstudio.app.manual_poster_view import open_file
from srstudio.diagnostics.day_panel import day_items, errors_today, plural, queue, search_past, search_prices
from srstudio.diagnostics.error_log import NAME as ERROR_LOG, explain
from srstudio.diagnostics.error_log import note_error
from srstudio.posters import made, manual, printing
from srstudio.products.offers import history_line, past_offers

SHOWN_ITEMS = 6
WATCH_MS = 3000
ICONS = {"phone_requests": "◈", "ended": "!", "ending": "!", "unpriced": "!", "no_promotions": "▦", "report": "▦", "photos": "◇", "phone": "!", "printer": "!",
         "errors": "!", "dearer": "◈", "losses": "!", "ciss_login": "◈", "greens": "◈", "store": "◈", "tv_out": "✓", "phone_list": "☰"}


class CentralView(tk.Frame):
    """Lê o projeto aberto, a fila do celular e as fichas dos cartazes. ``app`` é a janela do SR Studio."""

    def __init__(self, master: tk.Widget, app) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(20, 18))
        self.app = app
        self.missing: list[str] | None = None
        self.printer: str | None = None
        self._drawn: tuple = (None, None)
        head = page_header(self, "Central 5.0", "O que precisa de atenção hoje, consulta de preço e os cartazes já feitos.")
        head.pack(fill="x", pady=(0, 14))
        ttk.Button(head, text="Atualizar", style="Ghost.TButton", command=self.refresh).pack(side="right")

        body = tk.Frame(self, bg=COLORS.bg)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1, uniform="central")
        body.columnconfigure(1, weight=1, uniform="central")
        body.rowconfigure(1, weight=1)
        left = tk.Frame(body, bg=COLORS.bg)
        left.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 7))
        computer = card(left)
        computer.pack(side="bottom", fill="x", pady=(14, 0))
        self.today_card = card(left)
        self.today_card.pack(fill="both", expand=True)
        search = card(body)
        search.grid(row=0, column=1, sticky="nsew", padx=(7, 0), pady=(0, 14))
        history = card(body)
        history.grid(row=1, column=1, sticky="nsew", padx=(7, 0))
        self._title(self.today_card, "Para resolver hoje", f"{date.today():%d/%m/%Y}")
        self.today = tk.Frame(self.today_card, bg=COLORS.surface)
        self.today.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self._title(computer, "Este computador", "Como está agora")
        self.computer = tk.Frame(computer, bg=COLORS.surface)
        self.computer.pack(fill="x", padx=16, pady=(0, 13))
        self._build_search(search)
        self._title(history, "Últimos cartazes", "Abra o PDF ou imprima de novo sem refazer.")
        self.history = tk.Frame(history, bg=COLORS.surface)
        self.history.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.refresh()
        self.after(WATCH_MS, self._watch)

    @staticmethod
    def _title(parent: tk.Frame, title: str, detail: str) -> None:
        top = tk.Frame(parent, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(13, 8))
        tk.Label(top, text=title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold")).pack(side="left")
        tk.Label(top, text=detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"])).pack(side="left", padx=(10, 0), pady=(4, 0))

    # ---- Para resolver hoje ------------------------------------------------
    def refresh(self) -> None:
        self._show_today()
        self._show_computer()
        self._show_history()
        self._drawn = self._phone(), self.computer_rows()
        products = list(self.app.project.products)

        def look() -> tuple[list[str], str | None]:
            from srstudio.graphics2.product_image_library import read_product_links
            from srstudio.graphics2.studio_gallery import photo_for

            links = read_product_links() if products else {}
            missing = [product.name for product in products if not photo_for(product, links)]
            if not printing.available():
                return missing, None
            names = printing.printers()
            chosen = printing.load_choice(self.app.data_dir).printer
            return missing, chosen if chosen in names else printing.default_printer() or (names[0] if names else "")

        def found(result) -> None:
            self.missing, self.printer = result
            self._show_today()
            self._show_computer()

        run_background(self, look, found, lambda _error: None, name="sr-central")

    def _watch(self) -> None:
        """Pedido atendido, celular conectado, projeto salvo: a tela aberta acompanha, sem precisar do botão Atualizar."""
        if not self.winfo_exists():
            return
        self.after(WATCH_MS, self._watch)
        now = self._phone(), self.computer_rows()
        if now[0] != self._drawn[0]:
            self._show_today()
        if now[1] != self._drawn[1]:
            self._show_computer()
        self._drawn = now

    def _entered_ciss(self) -> None:
        self.refresh()  # o resumo só roda uma vez por dia: o cartão "Entre no CISS" sai já
        self.app.morning.tick()

    def _phone(self) -> tuple[int, int, str]:
        """(aguardando, aprovados, problema de conexão)."""
        receiver, cloud = getattr(self.app, "_mobile_receiver", None), getattr(self.app, "_mobile_cloud", None)
        pending = approved = 0
        if receiver is not None:
            try:
                states = [item["status"] for item in receiver.store.list()]
                pending, approved = states.count("pending"), states.count("approved")
            except Exception:  # noqa: BLE001 - a fila ocupada não pode derrubar a Central
                note_error("Central: pedidos do celular")
        trouble = ""
        if cloud is not None and cloud.settings.get("connection") and not str(cloud.state).startswith("Conect"):
            trouble = str(cloud.state)
        return pending, approved, trouble

    def _items(self):
        app = self.app
        pending, approved, trouble = self._phone()
        status = getattr(app, "_mobile_wholesale_status", None)
        report = status() if status is not None else None
        return day_items(
            promotions=queue(app.project, "promotion"), wholesale=queue(app.project, "wholesale"), today=date.today(), pending=pending, approved=approved,
            report_ready=None if report is None else report.ready, report_reason="" if report is None else report.reason, missing_photos=self.missing,
            phone=trouble, printer=self.printer, errors=errors_today(app.data_dir / "logs" / ERROR_LOG, date.today()),
            dearer=app.project.settings.get("dearer_offers"), losses=self._losses(), extra=app.morning.items(queue(app.project, "promotion")))

    def _show_today(self) -> None:
        for child in self.today.winfo_children():
            child.destroy()
        items = self._items()
        if not items:
            box = tk.Frame(self.today, bg=COLORS.surface)
            box.pack(expand=True, pady=30)
            icon_label(box, "✓", COLORS.success, size=52).pack()
            tk.Label(box, text="Tudo em dia", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 13, "bold")).pack(pady=(8, 2))
            tk.Label(box, text="Nenhuma oferta vencida, pedido parado ou foto faltando.", bg=COLORS.surface, fg=COLORS.text_muted,
                     font=(FONT["family"], FONT["small"])).pack()
            return
        for index, item in enumerate(items[:SHOWN_ITEMS]):
            if index:
                tk.Frame(self.today, bg=COLORS.border, height=1).pack(fill="x")
            row = tk.Frame(self.today, bg=COLORS.surface)
            row.pack(fill="x", pady=9)
            color = TONE_COLORS.get(item.tone, TONE_COLORS["primary"])[0]
            icon_label(row, ICONS.get(item.key, "!"), color, size=36).pack(side="left", padx=(0, 12))
            if item.action:
                ttk.Button(row, text=item.action, style="Secondary.TButton", command=lambda key=item.key: self.act(key)).pack(side="right", padx=(12, 0))
            words = tk.Frame(row, bg=COLORS.surface)
            words.pack(side="left", fill="x", expand=True)
            tk.Label(words, text=item.title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w").pack(fill="x")
            detail = tk.Label(words, text=item.detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left",
                              wraplength=330)
            detail.pack(fill="x", pady=(2, 0))
            wrap(detail, words)
        if len(items) > SHOWN_ITEMS:
            tk.Label(self.today, text=f"E mais {len(items) - SHOWN_ITEMS}. Resolva os de cima e eles aparecem.", bg=COLORS.surface, fg=COLORS.text_subtle,
                     font=(FONT["family"], FONT["small"]), anchor="w").pack(fill="x", pady=(8, 0))

    def computer_rows(self) -> list[tuple[str, str, str]]:
        """(o quê, como está, cor): impressora, celular, fotos e projeto aberto."""
        app = self.app
        cloud = getattr(app, "_mobile_cloud", None)
        connected = cloud is not None and bool(cloud.settings.get("connection"))
        phone = str(cloud.state) if connected else "Não configurado neste computador"
        printer = self.printer if self.printer else "Conferindo..." if self.printer is None and printing.available() else "Nenhuma encontrada" if printing.available() else "Só no Windows"
        path = app.session.state.project_path
        saved = "Alterado, ainda não salvo" if app.session.state.dirty else "Salvo" if path else "Sem alterações"
        photos = str(app.sidebar_status.cget("text"))
        return [
            ("Impressora", printer, "success" if self.printer else "neutral"),
            ("Celular", phone, "neutral" if not connected else "success" if phone.startswith("Conectado") else "warning"),
            ("Projeto aberto", f"{app.project.name} · {plural(len(app.project.products), 'produto', 'produtos')} · {saved}", "warning" if app.session.state.dirty else "success"),
            ("Salvamento e fotos", photos, "warning" if photos.startswith("⚠") or "offline" in photos else "success"),
        ]

    def _show_computer(self) -> None:
        for child in self.computer.winfo_children():
            child.destroy()
        self.computer.columnconfigure(2, weight=1)
        for index, (title, value, tone) in enumerate(self.computer_rows()):
            tk.Label(self.computer, text="●", bg=COLORS.surface, fg=TONE_COLORS[tone][0], font=(FONT["family"], 9)).grid(row=index, column=0, pady=4, padx=(0, 8))
            tk.Label(self.computer, text=title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["small"], "bold"), anchor="w").grid(row=index, column=1, sticky="w")
            tk.Label(self.computer, text=value[:70], bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w").grid(
                row=index, column=2, sticky="w", padx=(16, 0))

    def act(self, key: str) -> None:
        app = self.app
        if key in ("phone_requests", "phone") and hasattr(app, "_open_mobile_requests"):
            app._open_mobile_requests()
        elif key == "photos" and hasattr(app, "show_missing_photos"):
            app.show_missing_photos()
        elif key == "ciss_login":
            CissLoginWindow(self, app.ciss, self._entered_ciss)
        elif key == "phone_list":
            app.open_phone_list()
        elif key in ("greens", "store"):
            app.open_prices(key)
        elif key == "errors":
            open_file(app.data_dir / "logs" / ERROR_LOG)
        else:
            app.navigate({"report": "Atacado", "printer": "Configurações"}.get(key, "Promoções"))

    # ---- Consulta de preço -----------------------------------------------------
    def _build_search(self, panel: tk.Frame) -> None:
        self._title(panel, "Consulta de preço", "Nome, código ou código de barras")
        self.query = tk.StringVar(self)
        entry = ttk.Entry(panel, textvariable=self.query, font=(FONT["family"], 13))
        entry.pack(fill="x", padx=16)
        entry.bind("<KeyRelease>", lambda _event: self._search())
        entry.bind("<Return>", lambda _event: self._search(pick=True))
        columns = (("name", "Produto", 230, True), ("origin", "Onde", 80, False), ("main", "Preço", 80, False), ("second", "Clube / atacado", 110, False))
        self.results = ttk.Treeview(panel, columns=[item[0] for item in columns], show="headings", height=4, selectmode="browse")
        for key, title, width, stretch in columns:
            self.results.heading(key, text=title, anchor="w")
            self.results.column(key, width=width, minwidth=60, stretch=stretch, anchor="w")
        self.results.pack(fill="x", padx=16, pady=(8, 0))
        self.results.bind("<<TreeviewSelect>>", lambda _event: self._show_found())
        self.results.bind("<Double-1>", lambda _event: self._make_poster())
        bottom = tk.Frame(panel, bg=COLORS.surface)
        bottom.pack(fill="x", padx=16, pady=(8, 13))
        self.poster_button = ttk.Button(bottom, text="Fazer cartaz", style="Primary.TButton", command=self._make_poster)
        self.poster_button.pack(side="right", padx=(12, 0))
        self.found = tk.Label(bottom, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=360)
        self.found.pack(side="left", fill="x", expand=True)
        self.rows: list = []
        self._search()

    def _search(self, *, pick: bool = False) -> None:
        text = self.query.get().strip()
        self.rows = search_prices(self.app.project, text) if len(text) >= 2 else []
        if len(text) >= 3 and len(self.rows) < 12:
            self.rows += self._past(text)
        self.results.delete(*self.results.get_children())
        for index, row in enumerate(self.rows):
            main, second = manual.reais(row.main), manual.reais(row.second)
            self.results.insert("", "end", iid=str(index), values=(row.product.name, row.origin, f"R$ {main}" if main else "sem preço", f"R$ {second}" if second else ""))
        if self.rows and (pick or len(self.rows) == 1):
            self.results.selection_set("0")
        self._show_found()

    def _chosen(self):
        chosen = self.results.selection()
        return self.rows[int(chosen[0])] if chosen and int(chosen[0]) < len(self.rows) else None

    def _show_found(self) -> None:
        row = self._chosen()
        self.poster_button.state(["!disabled"] if row else ["disabled"])
        if row:
            text = " · ".join(part for part in (f"Código {row.product.code}" if row.product.code else "", f"por {row.product.unit}", row.condition) if part)
            before = self._before(row)
            text += f"\n{before}" if before else ""
            cost = self._cost(row)
            text += f"\n{cost}" if cost else ""
        elif self.rows:
            text = f"{plural(len(self.rows), 'produto encontrado', 'produtos encontrados')}. Escolha um para ver a validade e o limite."
        elif len(self.query.get().strip()) >= 2:
            text = "Nenhum produto com esse nome na planilha aberta nem nas anteriores."
        else:
            total = len(self.app.project.products)
            text = f"Procura em {plural(total, 'produto', 'produtos')} da planilha aberta." if total else "Importe a planilha em Promoções ou o relatório em Atacado para consultar."
        self.found.configure(text=text)

    def _past(self, text: str) -> list:
        """Produtos de planilhas anteriores, quando o que está aberto não basta."""
        try:
            return search_past(self.app.product_db, text, self.rows)
        except (OSError, sqlite3.Error):
            note_error("Consulta do histórico de preços")
            return []

    def _before(self, row) -> str:
        if row.wholesale:
            return ""
        try:
            return history_line(past_offers(self.app.product_db, row.product, before_current=row.origin != "Já foi oferta"))
        except (OSError, sqlite3.Error):
            note_error("Histórico de preços")
            return ""

    def _cost(self, row) -> str:
        """Só para quem pode mudar preços."""
        if not access.can("prices"):
            return ""
        try:
            return self.app.costs.line(row.product)
        except (OSError, sqlite3.Error):
            note_error("Custo do produto")
            return ""

    def _losses(self) -> list:
        if not access.can("prices"):
            return []
        try:
            return self.app.costs.losses([*queue(self.app.project, "promotion"), *queue(self.app.project, "wholesale")])
        except (OSError, sqlite3.Error):
            note_error("Ofertas abaixo do custo")
            return []

    def _make_poster(self) -> None:
        row = self._chosen()
        if row is not None:
            self.app.open_manual_poster(manual.from_product(row.product, wholesale=row.wholesale))

    # ---- Últimos cartazes --------------------------------------------------------
    def _show_history(self) -> None:
        for child in self.history.winfo_children():
            child.destroy()
        items = made.recent(self.app.data_dir, 6)
        if not items:
            tk.Label(self.history, text="Os cartazes que você gerar em Promoções, Atacado ou Cartaz manual aparecem aqui.", bg=COLORS.surface, fg=COLORS.text_muted,
                     font=(FONT["family"], FONT["small"]), wraplength=420, justify="left", anchor="w").pack(fill="x", pady=6)
            return
        today = datetime.now().astimezone().date()
        for index, item in enumerate(items):
            if index:
                tk.Frame(self.history, bg=COLORS.border, height=1).pack(fill="x")
            row = tk.Frame(self.history, bg=COLORS.surface)
            row.pack(fill="x", pady=5)
            if item.available:
                ttk.Button(row, text="Imprimir", style="Toolbar.TButton", command=lambda one=item: self._print(one)).pack(side="right", padx=(6, 0))
                ttk.Button(row, text="Abrir", style="Toolbar.TButton", command=lambda one=item: self._open(one)).pack(side="right", padx=(10, 0))
            else:
                tk.Label(row, text="PDF não está mais aqui", bg=COLORS.surface, fg=COLORS.text_subtle, font=(FONT["family"], FONT["micro"])).pack(side="right", padx=(10, 0))
            when = f"hoje, {item.at:%H:%M}" if item.at.date() == today else f"{item.at:%d/%m, %H:%M}"
            tk.Label(row, text=f"{item.title} · {plural(item.count, 'cartaz', 'cartazes')} · {when}", bg=COLORS.surface, fg=COLORS.text,
                     font=(FONT["family"], FONT["small"], "bold"), anchor="w").pack(fill="x")
            names = ", ".join(item.names[:3]) + (f" e mais {len(item.names) - 3}" if len(item.names) > 3 else "")
            tk.Label(row, text=names[:90] + ("..." if len(names) > 90 else ""), bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["micro"]), anchor="w").pack(fill="x")

    def _open(self, item: made.MadePosters) -> None:
        if not open_file(item.pdf):
            messagebox.showinfo("Últimos cartazes", str(item.pdf), parent=self)

    def _print(self, item: made.MadePosters) -> None:
        app = self.app
        if not printing.available():
            messagebox.showinfo("Imprimir", "A impressão direta funciona no Windows.", parent=self)
            return
        try:
            choice = printing.resolve(printing.load_choice(app.data_dir))
        except printing.PrintingError as error:
            messagebox.showerror("Imprimir", explain("Imprimir", error), parent=self)
            return
        if not messagebox.askyesno("Imprimir de novo", f"Mandar {plural(item.count, 'cartaz', 'cartazes')} para {choice.printer}?", parent=self):
            return
        run_background(self, lambda: printing.print_pdf(item.pdf, choice, title=item.pdf.stem),
                       lambda sent: app.toast.show(f"{plural(sent, 'folha enviada', 'folhas enviadas')} para {choice.printer}.", "success"),
                       lambda error: app.toast.show(explain("Imprimir", error) if isinstance(error, printing.PrintingError) else f"Não deu para imprimir: {explain('Imprimir', error)}", "danger"),
                       name="sr-imprimir-de-novo")


__all__ = ["CentralView"]
