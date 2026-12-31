from __future__ import annotations

import queue
from datetime import datetime
from functools import partial
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio.diagnostics.error_log import explain
from srstudio import __version__, __version_name__
from srstudio import access
from srstudio.app.background import run_background
from srstudio.app.brand import icon_path
from srstudio.app.ciss_login import ClubLoginWindow, ask_ciss
from srstudio.app.commands import StudioCommand
from srstudio.app.components import action_tile, card, metric_card, page_header
from srstudio.app.design import COLORS, FONT, LAYOUT, NAV_SECTIONS, PAGE_META
from srstudio.app.image_bank_view import ImageBankView
from srstudio.app.look import AREAS, tile_photo
from srstudio.app.shelf_view import ShelfView
from srstudio.app.ui_kit import ToastManager, Tooltip
from srstudio.app.notices import Bell, NoticeBook
from srstudio.app.week_agenda import WeekAgenda
from srstudio.app.workspace import SRStudioWorkspace
from srstudio.diagnostics.day_panel import plural, queue as queue_products
from srstudio.images.library import ImageLibrary
from srstudio.posters import verify
from srstudio.products.costs import OFFERS, read_report
from srstudio.products.live import refresh_offers
from srstudio.templates.corpus import LayoutCorpus
from srstudio.workflows.professional import ProfessionalWorkflow


PRIMARY_WORKFLOWS = {
    "Promoções": {
        "mode": "promotion",
        "template": "promocao",
        "icon": "⚡",
        "title": "PROMOÇÕES",
        "subtitle": "Criar cartaz de ofertas",
        "bg": COLORS.promotion,
        "hover": COLORS.promotion_hover,
    },
    "Atacado": {
        "mode": "wholesale",
        "template": "atacado",
        "icon": "▦",
        "title": "ATACADO",
        "subtitle": "Varejo + atacado",
        "bg": COLORS.wholesale,
        "hover": COLORS.wholesale_hover,
    },
}


# Não entra nos fluxos de cima: ele não troca o modo do projeto nem depende de planilha.
MANUAL_TILE = {"title": "CARTAZ MANUAL", "heading": "CARTAZ MANUAL", "about": "Escolha o modelo e preencha na mão, sem planilha.",
               "bg": "#A16207", "hover": "#854D0E"}
BUILDER_TILE = {"heading": "MONTAR PROMOÇÃO", "about": "Da foto do caderno à planilha, com o CISS.", "bg": "#0E7490"}
GREENS_TILE = {"title": "VERDURAS", "heading": "VERDURAS", "about": "Com o preço do CISS, dois por folha.", "bg": "#4D7C0F", "hover": "#3F6212"}


class SRStudioProfessional(SRStudioWorkspace):
    """Entrada visual profissional do SR Studio 5."""

    def __init__(self) -> None:
        self._canva_training_active = False
        self._canva_training_events: queue.Queue[tuple] = queue.Queue()
        self._canva_training_after = None
        self._canva_training_dialog: tk.Toplevel | None = None
        super().__init__()
        self.toast = ToastManager(self, NoticeBook(self.data_dir / "notificacoes"))
        # O sininho fica no canto de cima, à direita; as notificações aparecem logo abaixo dele.
        self.bell = Bell(self.dirty_label.master, self.toast.book, lambda: self._ui_theme)
        self.bell.canvas.pack(side="left", padx=(14, 0))
        self.toast.on_open = self.bell.toggle
        self.apply_settings()
        try:
            if icon_path().is_file():
                self.iconbitmap(default=str(icon_path()))
        except tk.TclError:
            pass
        for label, button in self.nav_buttons.items():
            meta = PAGE_META.get(label, (label, "Abrir área do SR Studio"))
            Tooltip(button, meta[1], delay=520)

    def _attach_project(self, project) -> None:
        super()._attach_project(project)
        if not hasattr(self, "image_library"):
            self.image_library = ImageLibrary(self.data_dir / "images")
        if not hasattr(self, "layout_corpus"):
            self.layout_corpus = LayoutCorpus(self.data_dir / "layout-corpus.json")
        self.workflow = ProfessionalWorkflow(
            project,
            self.session,
            self.product_db,
            self.image_library,
            self.layout_corpus,
        )

    def _build_sidebar(self) -> None:
        self._sidebar_brand()
        self.nav_buttons: dict[str, tk.Button] = {}
        self.nav_indicators: dict[str, tk.Frame] = {}
        self._nav_section("CRIAR")
        for label in PRIMARY_WORKFLOWS:
            self._nav_item(label)
        last = self.nav_indicators[label]
        for section, labels in NAV_SECTIONS:
            if section != "CRIAR":
                self._nav_section(section)
            for label in labels:
                self._nav_item(label)
                if section == "CRIAR":  # Cartaz manual e Verduras ficam junto de Promoções e Atacado
                    self.nav_indicators[label].pack_configure(after=last)
                    last = self.nav_indicators[label]
        self._sidebar_footer()

    def _register_commands(self) -> None:
        super()._register_commands()
        self.commands.extend(
            (
                StudioCommand("cartaz.promocao", "Criar cartaz de Promoção", "Criar cartaz", "Alt+1", ("promocao", "oferta", "cartaz", "campanha"), lambda: self.navigate("Promoções")),
                StudioCommand("cartaz.atacado", "Criar cartaz de Atacado", "Criar cartaz", "Alt+2", ("atacado", "varejo", "quantidade", "dois precos"), lambda: self.navigate("Atacado")),
                StudioCommand("cartaz.manual", "Fazer cartaz manual", "Criar cartaz", "Alt+3", ("manual", "cartaz", "digitar", "avulso", "plaquinha"), lambda: self.navigate("Cartaz manual")),
                StudioCommand("cartaz.verduras", "Fazer cartazes de verduras", "Criar cartaz", "Alt+4", ("verdura", "legume", "fruta", "hortifruti", "208", "meio a meio"), lambda: self.navigate("Verduras")),
                StudioCommand("cartaz.montador", "Montar uma promoção", "Criar cartaz", "Alt+5", ("montador", "promocao", "lista", "caderno", "foto", "planilha", "ciss"), lambda: self.navigate("Montador")),
                StudioCommand("cartaz.scanntech", "Ver as promoções da Scanntech", "Criar cartaz", "Alt+6", ("scanntech", "scan", "clube de promocoes", "aceitas", "ambev"), lambda: self.navigate("Scanntech")),
                StudioCommand("cartaz.clube", "Mandar uma lista para o Clube SR", "Criar cartaz", "Alt+7", ("clube", "aplicativo", "app", "lista", "agendar", "cadeia"), lambda: self.navigate("Clube SR")),
                StudioCommand("canva.train", "Treinar biblioteca com Canva/PPTX", "Encartes", "", ("canva", "treinar", "zip", "imagens", "layouts"), self.train_canva_library),
                StudioCommand("images.bank", "Abrir Banco de Imagens", "Encartes", "", ("imagens", "produtos", "fotos"), lambda: self.navigate("Banco de Imagens")),
            )
        )

    def _bind_shortcuts(self) -> None:
        super()._bind_shortcuts()
        self._shortcut("<Alt-Key-1>", lambda _e=None: self.navigate("Promoções"))
        self._shortcut("<Alt-Key-2>", lambda _e=None: self.navigate("Atacado"))
        self._shortcut("<Alt-Key-3>", lambda _e=None: self.navigate("Cartaz manual"))
        self._shortcut("<Alt-Key-4>", lambda _e=None: self.navigate("Verduras"))
        self._shortcut("<Alt-Key-5>", lambda _e=None: self.navigate("Montador"))
        self._shortcut("<Alt-Key-6>", lambda _e=None: self.navigate("Scanntech"))
        self._shortcut("<Alt-Key-7>", lambda _e=None: self.navigate("Clube SR"))

    def _library_tab_content(self, body: tk.Frame, tab: str) -> None:
        if tab == "Imagens":
            ImageBankView(body, self.image_library)
        else:
            super()._library_tab_content(body, tab)

    def _home(self) -> None:
        launch = tk.Frame(self.content, bg=COLORS.bg)
        launch.pack(fill="x", padx=LAYOUT["page_pad_x"], pady=(LAYOUT["page_pad_y"], 0))
        tk.Label(launch, text="O QUE VOCÊ QUER GERAR AGORA?", bg=COLORS.bg, fg=COLORS.text_subtle, font=(FONT["family"], 8, "bold")).pack(anchor="w", pady=(0, 7))
        row = tk.Frame(launch, bg=COLORS.bg)
        row.pack(fill="x")
        tiles = {**PRIMARY_WORKFLOWS, "Cartaz manual": MANUAL_TILE, "Verduras": GREENS_TILE}
        for column, label in enumerate(tiles):
            row.columnconfigure(column, weight=1, uniform="criar")
            spec = tiles[label]
            panel = tk.Frame(row, bg=spec["bg"], highlightbackground=spec["bg"], highlightthickness=1, cursor="hand2")
            panel.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 5, 0 if column == len(tiles) - 1 else 5))
            icon = tk.Label(panel, image=tile_photo(self, AREAS[label][0], "#FFFFFF", 54, .18) or "", bg=spec["bg"], bd=0, cursor="hand2")
            icon.pack(side="left", padx=(20, 0))
            text = tk.Frame(panel, bg=spec["bg"], cursor="hand2")
            text.pack(side="left", fill="both", expand=True, padx=16, pady=17)
            heading = tk.Label(text, text=spec.get("heading") or f"CARTAZ DE {spec['title']}", bg=spec["bg"], fg="white", font=(FONT["family"], 15, "bold"),
                               cursor="hand2", justify="left")
            heading.pack(anchor="w")
            description = spec.get("about") or ("Ofertas, campanhas semanais, App e preço promocional." if label == "Promoções"
                                                else "Varejo + atacado, quantidade mínima e dois preços.")
            about = tk.Label(text, text=description, bg=spec["bg"], fg="#EEF2FE", font=(FONT["family"], FONT["body"]), cursor="hand2", justify="left")
            about.pack(anchor="w", pady=(5, 0))
            action = tk.Label(panel, text="ABRIR  →", bg=spec["hover"], fg="white", font=(FONT["family"], 9, "bold"), padx=14, pady=9, cursor="hand2")
            action.pack(side="right", padx=16, before=text)

            def fit(event, about=about, heading=heading, action=action, text=text) -> None:
                """Em tela estreita o "ABRIR" sai (o quadro inteiro já abre) e o texto quebra em vez de cortar."""
                wide = event.width >= 440
                if wide != bool(action.winfo_manager()):
                    action.pack(side="right", padx=16, before=text) if wide else action.pack_forget()
                for label in (heading, about):
                    label.configure(wraplength=max(120, event.width - (240 if wide else 115)))

            panel.bind("<Configure>", fit)
            for widget in (panel, icon, text, *text.winfo_children(), action):
                widget.bind("<Button-1>", lambda _e, name=label: self.navigate(name))
        band = tk.Frame(launch, bg=BUILDER_TILE["bg"], cursor="hand2")
        band.pack(fill="x", pady=(9, 0))
        icon = tk.Label(band, image=tile_photo(self, AREAS["Montador"][0], "#FFFFFF", 40, .18) or "", bg=BUILDER_TILE["bg"], bd=0, cursor="hand2")
        icon.pack(side="left", padx=(20, 14), pady=9)
        heading = tk.Label(band, text=BUILDER_TILE["heading"], bg=BUILDER_TILE["bg"], fg="white", font=(FONT["family"], 15, "bold"), cursor="hand2")
        heading.pack(side="left")
        about = tk.Label(band, text=BUILDER_TILE["about"], bg=BUILDER_TILE["bg"], fg="#EEF2FE", font=(FONT["family"], FONT["body"]), cursor="hand2")
        about.pack(side="left", padx=(16, 0))
        for widget in (band, icon, heading, about):
            widget.bind("<Button-1>", lambda _e: self.navigate("Montador"))
        tk.Label(launch, text="Atalhos:  Alt+1 Promoções   ·   Alt+2 Atacado   ·   Alt+3 Cartaz manual   ·   Alt+4 Verduras   ·   Alt+5 Montador   ·   Alt+6 Scanntech   ·   Alt+7 Clube", bg=COLORS.bg, fg=COLORS.text_muted, font=(FONT["family"], 8)).pack(anchor="w", pady=(7, 0))
        WeekAgenda(launch, self.data_dir, lambda: self.project.products, on_import=lambda: self.navigate("Promoções"),
                   on_open_studio=lambda: self.navigate("Encartes Studio")).pack(fill="x", pady=(14, 0))
        super()._home()

    def _imports_view(self) -> None:
        root = self._page_root()
        page_header(root, "Planilhas e Importação", "Entrada de dados, artes e treinamento da memória visual do SR Studio.").pack(fill="x", pady=(0, 18))
        actions = tk.Frame(root, bg=COLORS.bg)
        actions.pack(fill="x", pady=(0, 14))
        for column in range(4 if access.can("prices") else 3):
            actions.columnconfigure(column, weight=1, uniform="entrada")
        action_tile(
            actions,
            title="Importar Excel / XLSM",
            detail="Produtos, preços, limite e validade.",
            icon="▦",
            command=self.import_source,
            tone="primary",
        ).grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        action_tile(
            actions,
            title="Importar Canva / PPTX",
            detail="A arte pronta, com tudo editável.",
            icon="▣",
            command=self.import_source,
            tone="purple",
        ).grid(row=0, column=1, sticky="nsew", padx=6)
        training = action_tile(
            actions,
            title="Treinar biblioteca Canva",
            detail="Aprende fotos e posições de um PPTX ou ZIP.",
            icon="✦",
            command=self.train_canva_library,
            tone="success",
        )
        training.grid(row=0, column=2, sticky="nsew", padx=6)
        Tooltip(training, "O Studio aprende só o que dá para reutilizar: a foto de cada produto, as posições da arte, a paleta e as letras. "
                          "Preços e produtos de uma campanha não viram regra. O que ficar em dúvida espera revisão no Banco de Imagens.")
        if access.can("prices"):
            last = f"{len(self.costs)} produtos, de {datetime.fromisoformat(self.costs.report_at):%d/%m/%Y}." if self.costs.report_at else "Avisa oferta abaixo do custo."
            action_tile(
                actions,
                title="Importar custos (CISS 208)",
                detail=f"{last} Só neste computador.",
                icon="◈",
                command=self.import_costs,
                tone="warning",
            ).grid(row=0, column=3, sticky="nsew", padx=(6, 0))
            self._ciss_bar(root)
        ShelfView(root, self, self.sheet_shelf).pack(fill="both", expand=True, pady=(0, 14))

        stats = self.image_library.stats()
        layouts = self.layout_corpus.stats()
        metrics = tk.Frame(root, bg=COLORS.bg)
        metrics.pack(fill="x", pady=(0, 14))
        data = (
            ("Imagens aprendidas", stats["products"], "◇", "primary"),
            ("Pendentes de revisão", stats["pending"], "!", "warning" if stats["pending"] else "success"),
            ("Layouts SR", layouts["profiles"], "▤", "purple"),
            ("Amostras aprendidas", layouts["samples"], "✓", "success"),
        )
        for index, (label, value, icon, tone) in enumerate(data):
            metrics.columnconfigure(index, weight=1)
            metric_card(metrics, label=label, value=str(value), icon=icon, tone=tone).grid(row=0, column=index, sticky="nsew", padx=5)

    def _ciss_bar(self, root: tk.Misc) -> None:
        """O custo das ofertas abertas, direto do CISS (Beta 1.53)."""
        bar = card(root)
        bar.pack(fill="x", pady=(0, 14))
        self.ciss_button = ttk.Button(bar, text="Atualizar do CISS", style="Primary.TButton", command=self.update_costs)
        self.ciss_button.pack(side="right", padx=16, pady=12)
        Tooltip(self.ciss_button, "Busca o custo e o preço dos produtos em Promoções e Atacado, sem PDF. Só consulta: não muda nada no CISS.")
        if self.ciss.ready():
            leave = ttk.Button(bar, text=f"Sair ({self.ciss.user})", style="Toolbar.TButton", command=self._leave_ciss)
            leave.pack(side="right", pady=12)
            Tooltip(leave, "Apaga o acesso de hoje deste computador, para outra pessoa entrar com o dela.")
        last = self.costs.updated_at(OFFERS)
        self.ciss_note = tk.Label(bar, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"]), anchor="w", justify="left",
                                  text="Custo das ofertas abertas. " + (f"Última atualização: {datetime.fromisoformat(last):%d/%m/%Y às %H:%M}." if last else "Ainda não foi buscado no CISS."))
        self.ciss_note.pack(side="left", fill="x", expand=True, padx=16, pady=12)

    def _leave_ciss(self) -> None:
        self.ciss.leave()
        self.navigate("Biblioteca")

    def update_costs(self) -> None:
        products = [*queue_products(self.project, "promotion"), *queue_products(self.project, "wholesale")]
        if not products:
            self.toast.show("Importe uma planilha de Promoções ou o relatório do Atacado primeiro: o custo é buscado para os produtos em oferta.", "info", 6000)
            return
        button, note = self.ciss_button, self.ciss_note
        before = note.cget("text")
        button.state(["disabled"])

        def say(text: str) -> None:
            if note.winfo_exists():
                note.configure(text=text)

        def stop() -> None:
            say(before)
            if button.winfo_exists():
                button.state(["!disabled"])

        def done(result) -> None:
            stop()
            below = len(self.costs.losses(products))
            extra = f" {result.without_cost} sem custo no CISS." if result.without_cost else ""
            extra += f" Não achei {len(result.unknown)}: {', '.join(result.unknown[:3])}{'...' if len(result.unknown) > 3 else ''}." if result.unknown else ""
            self.toast.show(f"Custo de {result.found} produtos atualizado.{extra}" + (f" ATENÇÃO: {below} abaixo do custo (veja na Central)." if below else ""),
                            "warning" if below or result.unknown else "success", 9000)
            if self._active_nav == "Biblioteca":
                self.navigate("Biblioteca")

        def failed(error: Exception) -> None:
            stop()
            messagebox.showwarning("Atualizar do CISS", explain("Biblioteca", error), parent=self)

        ask_ciss(self, self.ciss, lambda tell: refresh_offers(self.ciss, self.costs, products, tell), done, failed, stop, progress=say, name="sr-custos-ciss")

    def check_offers(self, *, quiet: bool = False, club: bool = True) -> None:
        """Os cartazes de Promoções contra o CISS e o Clube. ``quiet`` é a conferência que roda sozinha depois de importar a planilha."""
        products = queue_products(self.project, "promotion")
        if not products or getattr(self, "_checking_offers", False):
            if not products and not quiet:
                self.toast.show("Importe a planilha de Promoções primeiro.", "info", 5000)
            return
        if not quiet and club and not self.club.ready() and any(verify.prices_of(product)[1] for product in products):
            again = partial(self.check_offers, club=False)
            ClubLoginWindow(self, self.club, again, again)  # quem desiste do Clube confere só o CISS
            return
        self._checking_offers = True

        def say(text: str) -> None:
            if (view := getattr(self, "_active_poster_view", None)) is not None and hasattr(view, "status_label") and view.winfo_exists():
                view.status_label.configure(text=text)

        def stop() -> None:
            self._checking_offers = False
            say("Pronto para gerar cartazes.")

        def done(result) -> None:
            stop()
            verify.keep(products, result)
            if not quiet:  # a conferência que roda sozinha não deixa o projeto "alterado"
                self._mark_changed()
            if (view := getattr(self, "_active_poster_view", None)) is not None and hasattr(view, "refresh_products") and view.winfo_exists():
                view.refresh_products()
            self.refresh_central()
            parts = [plural(result.wrong, "cartaz diferente", "cartazes diferentes")] if result.wrong else []
            parts += [plural(result.doubts, "para olhar", "para olhar")] if result.doubts else []
            text = f"Conferi {plural(len(result.notes), 'cartaz', 'cartazes')} com o CISS{'' if result.club else ' e o Clube'}: " + (" e ".join(parts) if parts else "tudo certo") + "."
            self.toast.show(f"{text} {result.club}".strip(), "warning" if parts or result.club else "success", 9000)

        def failed(error: Exception) -> None:
            stop()
            if not quiet:
                messagebox.showwarning("Conferir no CISS", explain("Cartazes", error), parent=self)

        def work(tell):
            return verify.look(self.ciss, self.club, products, tell)

        if quiet:
            run_background(self, work, done, failed, progress=say, name="sr-conferir")
        else:
            ask_ciss(self, self.ciss, work, done, failed, stop, progress=say, name="sr-conferir")

    def import_costs(self) -> None:
        """Relatório 208 do CISSPoder: custo, varejo e atacado de cada produto."""
        path = filedialog.askopenfilename(parent=self, title="Relatório 208 do CISSPoder", filetypes=[("Relatório 208 (PDF)", "*.pdf")])
        if not path:
            return
        self.toast.show("Lendo o relatório 208. Pode continuar usando o SR Studio.", "info", 4000)

        def work() -> tuple[int, int, int]:
            report = read_report(path)
            return (len(report.rows), *self.costs.apply(report))

        def done(result) -> None:
            total, new, changed = result
            below = len(self.costs.losses(queue_products(self.project, "promotion")))
            self.toast.show(f"Custos de {total} produtos guardados: {new} novos, {changed} com mudança."
                            + (f" {below} oferta(s) aberta(s) abaixo do custo: veja na Central." if below else ""), "warning" if below else "success", 7000)
            if self._active_nav == "Biblioteca":
                self.navigate("Biblioteca")

        run_background(self, work, done, lambda error: messagebox.showwarning("Relatório 208", explain("Projeto", error), parent=self), name="sr-custos")

    def save_project(self, _event=None) -> str:
        path = self.session.state.project_path
        if not path:
            path = self._ask_project_file()
        if not path:
            return "break"
        try:
            saved = self.session.save(path)
            self.recent.touch(saved, self.project.name)
            self._refresh_dirty()
            self.toast.show("Projeto salvo com segurança.", "success")
        except Exception as exc:
            messagebox.showerror("Salvar projeto", f"Não foi possível salvar.\n\n{explain('Projeto', exc)}")
        return "break"

    def import_source(self, _event=None) -> str:
        path = filedialog.askopenfilename(
            filetypes=[("Excel / Canva", "*.xlsx *.xlsm *.pptx *.zip"), ("Todos", "*.*")]
        )
        if not path:
            return "break"
        source = Path(path)
        if source.suffix.lower() == ".zip":
            self._start_canva_training(source)
            return "break"
        try:
            result = self.workflow.import_source(source)
            self.navigate("Encartes Studio")
            self._refresh_dirty()
            self.toast.show(result.message or "Importação concluída.", "success", 5200)
        except Exception as exc:
            messagebox.showerror("Importação", f"Falha na importação.\n\n{explain('Projeto', exc)}")
        return "break"

    def train_canva_library(self, _event=None) -> str:
        path = filedialog.askopenfilename(
            title="Treinar biblioteca do Encartes Studio",
            filetypes=[("Projetos Canva", "*.zip *.pptx"), ("ZIP", "*.zip"), ("PowerPoint", "*.pptx"), ("Todos", "*.*")],
        )
        if path:
            self._start_canva_training(Path(path))
        return "break"

    def _start_canva_training(self, source: Path) -> None:
        if self._canva_training_active:
            self.toast.show("Já existe um treinamento Canva em andamento.", "warning", 3000)
            return
        self._canva_training_active = True
        dialog = tk.Toplevel(self)
        dialog.title("Treinando Encartes Studio")
        dialog.transient(self)
        dialog.resizable(False, False)
        dialog.configure(bg=COLORS.surface)
        dialog.geometry("520x190")
        self._canva_training_dialog = dialog
        tk.Label(dialog, text="Treinando com seus projetos Canva", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 13, "bold")).pack(anchor="w", padx=20, pady=(20, 5))
        self._canva_training_text = tk.StringVar(value=f"Preparando {source.name}...")
        tk.Label(dialog, textvariable=self._canva_training_text, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 9), wraplength=470, justify="left").pack(anchor="w", padx=20)
        self._canva_training_value = tk.DoubleVar(value=0)
        ttk.Progressbar(dialog, variable=self._canva_training_value, maximum=100, mode="determinate").pack(fill="x", padx=20, pady=(18, 8))
        self._canva_training_detail = tk.StringVar(value="Analisando imagens, cards e padrões de layout...")
        tk.Label(dialog, textvariable=self._canva_training_detail, bg=COLORS.surface, fg=COLORS.text_subtle, font=(FONT["family"], 8)).pack(anchor="w", padx=20)
        dialog.protocol("WM_DELETE_WINDOW", lambda: dialog.withdraw())
        self._ensure_canva_training_poll()

        def worker() -> None:
            def progress(event: str, index: int, total: int, detail: str) -> None:
                self._canva_training_events.put(("progress", event, index, total, detail))
            try:
                result = self.workflow.train_canva(source, on_progress=progress)
                self._canva_training_events.put(("finished", result))
            except Exception as exc:
                self._canva_training_events.put(("error", explain("Projeto", exc)))

        threading.Thread(target=worker, name="sr-canva-training", daemon=True).start()

    def _ensure_canva_training_poll(self) -> None:
        if self._canva_training_after is None:
            self._canva_training_after = self.after(120, self._poll_canva_training)

    def _poll_canva_training(self) -> None:
        self._canva_training_after = None
        while True:
            try:
                event = self._canva_training_events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "progress":
                _, phase, index, total, detail = event
                percent = ((index - 1) / max(total, 1)) * 100 if phase == "file_start" else (index / max(total, 1)) * 100
                if hasattr(self, "_canva_training_value"):
                    self._canva_training_value.set(percent)
                    self._canva_training_text.set(f"{index}/{total} · {detail}")
                    self._canva_training_detail.set("Extraindo imagens e aprendendo cards..." if phase != "file_error" else "Um arquivo teve erro; continuando os demais.")
            elif event[0] == "finished":
                self._canva_training_active = False
                result = event[1]
                if self._canva_training_dialog is not None and self._canva_training_dialog.winfo_exists():
                    self._canva_training_dialog.destroy()
                self._canva_training_dialog = None
                self.toast.show(result.message, "success", 7000)
                self.navigate("Banco de Imagens")
            elif event[0] == "error":
                self._canva_training_active = False
                if self._canva_training_dialog is not None and self._canva_training_dialog.winfo_exists():
                    self._canva_training_dialog.destroy()
                self._canva_training_dialog = None
                messagebox.showerror("Treinamento Canva", event[1])
        if self._canva_training_active or not self._canva_training_events.empty():
            self._canva_training_after = self.after(160, self._poll_canva_training)

    def create_portable_package(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".srpack", filetypes=[("Pacote SR", "*.srpack")])
        if not path:
            return
        try:
            result = self.package.create(self.project, path)
            self.toast.show(f"Pacote portátil criado: {Path(result).name}", "success", 4200)
        except Exception as exc:
            messagebox.showerror("Pacote portátil", explain("Projeto", exc))


def _show_splash(app: SRStudioProfessional) -> None:
    """Abertura animada: os ícones das áreas se juntam na logo SR e o programa abre."""
    from srstudio.app.shell_look import Opening

    app.withdraw()

    def finish() -> None:
        hook = getattr(app, "_opening_done", None)
        if hook is not None and hook():
            return  # a tela de login aparece primeiro e mostra o programa depois
        try:
            app.present()
            app.after(300, lambda: app.toast.show("SR Studio pronto para trabalhar.", "success", 2200))
        except tk.TclError:
            pass

    if not app._ui_theme_settings.opening_animation:
        app.after(10, finish)
        return
    try:
        opening = Opening(app, __version_name__ or f"v{__version__}", finish)
    except (tk.TclError, OSError, ValueError):
        finish()  # sem a abertura o programa abre do mesmo jeito
        return
    app._sr_opening = opening
    opening.start()


def run() -> None:
    app = SRStudioProfessional()
    _show_splash(app)
    app.mainloop()


if __name__ == "__main__":
    run()
