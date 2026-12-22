from __future__ import annotations

import gc
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio import __release_label__, __version__, __version_name__
from srstudio.app.ai_view import SRIAView
from srstudio.app.commands import CommandRegistry, StudioCommand
from srstudio.app.components import action_tile, card, divider, eyebrow, metric_card, page_header, pill
from srstudio.app import shell_look as shell
from srstudio.app.design import COLORS, FONT, LAYOUT, NAV_ICONS, NAV_SECTIONS, PAGE_META
from srstudio.app.background import run_background
from srstudio.app.look import GLYPHS, configure_controls, icon_label, icon_photo, polish, style_widgets
from srstudio.app.ui_theme import apply_ttk_theme, apply_widget_theme, install_live_theme, normalized_theme, set_live_theme, touched_styles
from srstudio.app.encartes_view import EncartesStudioView
from srstudio.app.export_view import ExportView
from srstudio.app.palette import CommandPalette
from srstudio.app.proof_view import ProofView
from srstudio.app.validation_view import ValidationView
from srstudio.assets.catalog import AssetCatalog
from srstudio.core.models import StudioProject
from srstudio.diagnostics.audit import ProjectAudit
from srstudio.diagnostics.crash_guard import CrashGuard
from srstudio.diagnostics.error_log import NAME as ERROR_LOG
from srstudio.diagnostics.error_log import log_error, watch_threads
from srstudio.images.quality import ImageQualityAnalyzer
from srstudio.intelligence.suggestions import SuggestionEngine
from srstudio.products.database import ProductDatabase
from srstudio.projects.package import ProjectPackage
from srstudio.projects.recent import RecentProjectsStore
from srstudio.projects.session import ProjectSession
from srstudio.projects.store import ProjectStore
from srstudio.settings.store import SettingsStore
from srstudio.templates.learning import LayoutLearningEngine
from srstudio.templates.registry import TemplateRegistry
from srstudio.workflows.professional import ProfessionalWorkflow


NAV_ICONS_FALLBACK = NAV_ICONS
NAV_BG = {True: shell.NAVY_ACTIVE, False: shell.NAVY}


class SRStudioWorkspace(tk.Tk):
    """Shell oficial do SR Studio 5.0 Professional."""

    def __init__(self) -> None:
        super().__init__()
        self._ui_theme_store = SettingsStore()
        self._ui_theme_settings = self._ui_theme_store.load()
        self._ui_theme = normalized_theme(self._ui_theme_settings.theme)
        install_live_theme()  # cada peça já nasce na cor do tema: sem piscada branca ao trocar de menu
        self._ui_theme_style_original: dict = {}
        set_live_theme(self._ui_theme, self._ui_theme_style_original)
        self._ui_theme_styles: set[str] = set()
        self._ui_theme_refresh_queued = False
        self._polish_queued = False
        self.title(f"SR Studio {__version_name__ or __version__} Professional")
        self.geometry("1580x960")
        self.minsize(1280, 800)
        self.configure(bg=COLORS.bg)

        self.data_dir = Path.home() / ".srstudio5"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        watch_threads(self.data_dir / "logs")
        self.store = ProjectStore(self.data_dir / "autosave")
        self.recent = RecentProjectsStore(self.data_dir / "recent-projects.json")
        self.assets = AssetCatalog(self.data_dir / "assets")
        self.product_db = ProductDatabase(self.data_dir / "products.sqlite3")
        self.crash_guard = CrashGuard(self.data_dir / "crashes", __version__)
        self.crash_guard.install(lambda: self.session.state.project_path if hasattr(self, "session") else "")
        self.audit = ProjectAudit()
        self.suggestions = SuggestionEngine()
        self.image_quality = ImageQualityAnalyzer()
        self.templates = TemplateRegistry(self.data_dir / "templates")
        self.layout_learning = LayoutLearningEngine()
        self.commands = CommandRegistry()
        self.project = StudioProject(name="Novo Projeto SR")
        self._attach_project(self.project)
        self._active_nav = "Início"

        self._style()
        self._shell()
        self.bind_all("<Map>", self._queue_ui_theme_refresh, add="+")
        self.bind_all("<Map>", self._queue_polish, add="+")
        self.bind("<FocusIn>", self._sync_ui_theme_from_disk, add="+")
        self._register_commands()
        self._bind_shortcuts()
        self._offer_recovery()
        self.navigate("Início")
        self.after_idle(self._apply_ui_theme)
        self.after(12000, self._maintenance_tick)
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _attach_project(self, project: StudioProject) -> None:
        self.project = project
        self.session = ProjectSession(project, self.store, self.data_dir / "autosave", autosave_interval=30)
        self.workflow = ProfessionalWorkflow(project, self.session)
        self.package = ProjectPackage(self.store)

    def _style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=COLORS.bg)
        style.configure(
            "TLabel",
            background=COLORS.bg,
            foreground=COLORS.text,
            font=(FONT["family"], FONT["body"]),
        )
        style.configure(
            "Primary.TButton",
            background=COLORS.primary,
            foreground=COLORS.text_on_primary,
            padding=(17, 10),
            borderwidth=0,
            font=(FONT["family"], FONT["body"], "bold"),
        )
        style.map("Primary.TButton", foreground=[("disabled", COLORS.text_subtle)])
        style.configure(
            "Secondary.TButton",
            background=COLORS.primary_soft,
            foreground=COLORS.primary,
            padding=(15, 9),
            borderwidth=0,
            font=(FONT["family"], FONT["body"], "bold"),
        )
        style.configure(
            "Ghost.TButton",
            background=COLORS.surface,
            foreground=COLORS.text,
            padding=(14, 9),
            borderwidth=1,
            bordercolor=COLORS.border,
            font=(FONT["family"], FONT["body"]),
        )
        style.configure(
            "Toolbar.TButton",
            background=COLORS.surface_alt,
            foreground=COLORS.text_muted,
            padding=(11, 7),
            borderwidth=0,
            font=(FONT["family"], FONT["small"]),
        )
        # A cor do botão vem da imagem de cantos redondos; o fundo do estilo é só o que aparece atrás dos cantos.
        for name in ("Primary.TButton", "Secondary.TButton", "Ghost.TButton", "Toolbar.TButton"):
            style.configure(name, background=COLORS.surface)
        configure_controls(style)
        style_widgets(self, style, self._ui_theme)

    def _queue_ui_theme_refresh(self, _event=None) -> None:
        if self._ui_theme != "dark" or self._ui_theme_refresh_queued:
            return
        self._ui_theme_refresh_queued = True
        self.after_idle(self._refresh_ui_theme)

    def _queue_polish(self, _event=None) -> None:
        if not self._polish_queued:
            self._polish_queued = True
            self.after_idle(self._polish)

    def _polish(self) -> None:
        self._polish_queued = False
        polish(self)

    def _apply_ui_theme(self) -> None:
        """Troca de tema: repinta tudo."""
        self._ui_theme_refresh_queued = False
        style_widgets(self, ttk.Style(self), self._ui_theme)
        self._ui_theme_styles = {
            "TFrame", "TLabel", "TButton", "TEntry", "TCombobox", "TCheckbutton",
            "TRadiobutton", "Treeview", "Treeview.Heading", "TScrollbar", "TLabelframe",
            "TLabelframe.Label", "TNotebook", "TNotebook.Tab", "TSpinbox",
            "Vertical.TScrollbar", "Horizontal.TScrollbar", "Horizontal.TProgressbar", "Vertical.TProgressbar",
            "Primary.TButton", "Secondary.TButton", "Ghost.TButton", "Toolbar.TButton",
        }
        apply_widget_theme(self, self._ui_theme)
        everything: list = [self]
        for widget in everything:
            everything.extend(widget.winfo_children())
        self._ui_theme_styles |= self._styles_of(everything)
        touched_styles()
        self._paint_styles(self._ui_theme_styles)
        bell = getattr(self, "bell", None)
        if bell is not None:
            bell.refresh()  # o desenho do sininho muda com o tema

    def _refresh_ui_theme(self) -> None:
        """Tela nova no modo noturno: pinta só o que chegou agora.

        Mexer num estilo faz o Tk redesenhar o programa inteiro. Refazer todos a cada troca de
        menu deixava o modo noturno três vezes mais lento que o claro.
        """
        self._ui_theme_refresh_queued = False
        names = self._styles_of(apply_widget_theme(self, self._ui_theme))
        self._paint_styles((names - self._ui_theme_styles) | (touched_styles() & (names | self._ui_theme_styles)))
        self._ui_theme_styles |= names

    @staticmethod
    def _styles_of(widgets) -> set[str]:
        names: set[str] = set()
        for widget in widgets:
            if isinstance(widget, ttk.Widget):
                try:
                    chosen = str(widget.cget("style"))
                    names.add(widget.winfo_class())
                except tk.TclError:
                    continue
                if chosen:
                    names.add(chosen)
                    if isinstance(widget, ttk.Treeview):
                        names.add(f"{chosen}.Heading")
        return names

    def _paint_styles(self, names) -> None:
        if names:
            apply_ttk_theme(ttk.Style(self), self._ui_theme, sorted(names), self._ui_theme_style_original)
        self._queue_polish()

    def _sync_ui_theme_from_disk(self, _event=None) -> None:
        settings = self._ui_theme_store.load()
        chosen = normalized_theme(settings.theme)
        if chosen != self._ui_theme:
            self._ui_theme_settings = settings
            self._ui_theme = chosen
            set_live_theme(chosen)
            self._apply_ui_theme()
            self.navigate(self._active_nav)

    def set_ui_theme(self, value: str) -> None:
        chosen = normalized_theme(value)
        if chosen == self._ui_theme:
            return
        self._ui_theme_settings.theme = chosen
        self._ui_theme_store.save(self._ui_theme_settings)
        self._ui_theme = chosen
        set_live_theme(chosen)
        if chosen == "light":
            self._style()
        self._apply_ui_theme()
        self.navigate(self._active_nav)

    def _shell(self) -> None:
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self.sidebar = tk.Frame(self, bg=shell.NAVY, width=LAYOUT["sidebar_width"])
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)
        self.sidebar._sr_theme_keep = True  # o menu é azul-marinho no tema claro e no escuro
        self._build_sidebar()

        self.main = tk.Frame(self, bg=COLORS.bg)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)
        self._build_topbar()

        self.content = tk.Frame(self.main, bg=COLORS.bg)
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.bind("<<SRProjectChanged>>", lambda _e: self._refresh_dirty())

    def _build_sidebar(self) -> None:
        self._sidebar_brand()
        self.nav_buttons: dict[str, tk.Button] = {}
        self.nav_indicators: dict[str, tk.Frame] = {}
        for section, labels in NAV_SECTIONS:
            self._nav_section(section)
            for label in labels:
                self._nav_item(label)
        self._sidebar_footer()

    def _sidebar_brand(self) -> None:
        brand = tk.Frame(self.sidebar, bg=shell.NAVY)
        brand.pack(fill="x", padx=18, pady=(20, 6))
        square = shell.keep_photo(self, ("logo", 46), lambda: shell.logo_square(46))
        logo = tk.Label(brand, image=square, text="SR", compound="center", bg=shell.NAVY, fg=shell.TEXT, bd=0,
                        font=(FONT["family"], -22, "bold"))
        logo.pack(side="left")
        text = tk.Frame(brand, bg=shell.NAVY)
        text.pack(side="left", padx=(12, 0))
        name = shell.keep_photo(self, ("name", 22), lambda: shell.title_image("SR STUDIO", 22))
        if name is not None:
            tk.Label(text, image=name, bg=shell.NAVY, bd=0).pack(anchor="w")
        else:
            tk.Label(text, text="SR STUDIO", bg=shell.NAVY, fg=shell.TEXT, font=(FONT["family"], 13, "bold")).pack(anchor="w")
        tk.Label(text, text="Supermercado Rodrigues", bg=shell.NAVY, fg=shell.BRAND,
                 font=(FONT["family"], 8, "bold")).pack(anchor="w", pady=(3, 0))

    def _nav_section(self, title: str) -> None:
        tk.Label(self.sidebar, text=title, bg=shell.NAVY, fg=shell.TEXT_SECTION, font=(FONT["family"], 7, "bold"),
                 anchor="w").pack(fill="x", padx=24, pady=(14, 4))

    def _nav_item(self, label: str, text: str = "", *, size: int = 32) -> None:
        """Um item do menu: quadradinho colorido com ícone branco e o nome ao lado.

        O fundo de 1 px de moldura deixa o item com cantos redondos (``polish``)."""
        row = tk.Frame(self.sidebar, bg=shell.NAVY)
        row.pack(fill="x", padx=10, pady=1)
        item = tk.Frame(row, bg=shell.NAVY, highlightthickness=1, highlightbackground=shell.NAVY,
                        highlightcolor=shell.BRAND, takefocus=1, cursor="hand2")
        item.pack(fill="x")
        subtitle = shell.SUBTITLES.get(label, "")
        tile_size = 36 if subtitle else 32
        tile = shell.keep_photo(self, ("tile", label, tile_size), lambda: shell.solid_tile(label, shell.tone_of(label), tile_size))
        icon = tk.Label(item, image=tile, bg=shell.NAVY, bd=0, cursor="hand2") if tile is not None else \
            tk.Label(item, text=NAV_ICONS_FALLBACK.get(label, "•"), width=3, bg=shell.tone_of(label), fg=shell.TEXT,
                     font=(FONT["family"], 11, "bold"), cursor="hand2")
        icon.pack(side="left", padx=(10, 0), pady=6 if subtitle else 5)
        words = tk.Frame(item, bg=shell.NAVY, cursor="hand2")
        words.pack(side="left", fill="x", expand=True, padx=(11, 8))
        title = tk.Label(words, text=shell.shown_name(label), bg=shell.NAVY, fg=shell.TEXT, anchor="w",
                         font=(FONT["family"], 10 if subtitle else 9, "bold"), cursor="hand2")
        title.pack(fill="x")
        parts = [item, icon, words, title]
        if subtitle:
            small = tk.Label(words, text=subtitle, bg=shell.NAVY, fg=shell.TEXT_SOFT, anchor="w",
                             font=(FONT["family"], 8), cursor="hand2")
            small.pack(fill="x")
            parts.append(small)
        item._sr_nav_parts = parts
        item._sr_nav_label = label
        for part in parts:
            part.bind("<Button-1>", lambda _e, name=label: self.navigate(name), add="+")
            part.bind("<Enter>", lambda _e, b=item, name=label: self._nav_hover(b, name, True), add="+")
            part.bind("<Leave>", lambda _e, b=item, name=label: self._nav_hover(b, name, False), add="+")
        for key in ("<Return>", "<space>"):
            item.bind(key, lambda _e, name=label: self.navigate(name))
        self.nav_buttons[label] = item
        self.nav_indicators[label] = row

    def _nav_tile(self, label: str, strength: float) -> None:
        """O quadradinho já é cheio o tempo todo; quem muda é o fundo do item."""
        self._nav_paint_item(label, NAV_BG.get(strength >= 1, shell.NAVY))

    def _nav_paint_item(self, label: str, color: str) -> None:
        item = self.nav_buttons.get(label)
        if item is None or not item.winfo_exists():
            return
        item.configure(highlightbackground=color)
        for part in getattr(item, "_sr_nav_parts", (item,)):
            part.configure(bg=color)
        self._queue_polish()

    def _paint_nav(self, name: str) -> None:
        """A área aberta fica com o fundo mais claro; as cores dos ícones ficam sempre cheias."""
        for label in self.nav_buttons:
            self._nav_paint_item(label, shell.NAVY_ACTIVE if label == name else shell.NAVY)

    def _sidebar_footer(self) -> None:
        footer = tk.Frame(self.sidebar, bg=shell.NAVY_CARD, highlightbackground=shell.NAVY_CARD, highlightthickness=1)
        footer.pack(side="bottom", fill="x", padx=14, pady=14)
        top = tk.Frame(footer, bg=shell.NAVY_CARD)
        top.pack(fill="x", padx=14, pady=(11, 3))
        tk.Label(top, text="●", bg=shell.NAVY_CARD, fg="#22C55E", font=(FONT["family"], 8)).pack(side="left")
        tk.Label(top, text="Studio protegido", bg=shell.NAVY_CARD, fg=shell.TEXT, font=(FONT["family"], 8, "bold")).pack(side="left", padx=(5, 0))
        self.sidebar_status = tk.Label(footer, text="Autosave ativo", bg=shell.NAVY_CARD, fg=shell.TEXT_CARD,
                                       font=(FONT["family"], 8), anchor="w", justify="left", wraplength=196)
        self.sidebar_status.pack(fill="x", padx=14)
        tk.Label(footer, text=__version_name__ or f"v{__version__}", bg=shell.NAVY_CARD, fg=shell.TEXT_SOFT,
                 font=(FONT["family"], 7), anchor="w").pack(fill="x", padx=14, pady=(3, 11))

    def _build_topbar(self) -> None:
        topbar = tk.Frame(
            self.main,
            bg=COLORS.surface,
            height=LAYOUT["topbar_height"],
            highlightbackground=COLORS.border,
            highlightthickness=1,
        )
        topbar._sr_square = True
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.grid_propagate(False)
        topbar.columnconfigure(1, weight=1)

        page_context = tk.Frame(topbar, bg=COLORS.surface)
        page_context.grid(row=0, column=0, sticky="w", padx=(24, 16), pady=12)
        self.topbar_title = tk.Label(
            page_context,
            text="Início",
            bg=COLORS.surface,
            fg=COLORS.text,
            font=(FONT["family"], 11, "bold"),
        )
        self.topbar_title.pack(anchor="w")
        self.topbar_subtitle = tk.Label(
            page_context,
            text="Visão geral do projeto",
            bg=COLORS.surface,
            fg=COLORS.text_subtle,
            font=(FONT["family"], 8),
        )
        self.topbar_subtitle.pack(anchor="w", pady=(2, 0))

        search = tk.Frame(topbar, bg=COLORS.surface_alt, highlightbackground=COLORS.border, highlightthickness=1)
        search.grid(row=0, column=1, padx=18, pady=14, sticky="ew")
        command = tk.Button(
            search,
            text="   Buscar comandos, projetos e ações                         Ctrl + K",
            image=icon_photo(self, "buscar", COLORS.primary, 18) or "",
            compound="left",
            anchor="w",
            command=self.open_palette,
            relief="flat",
            bd=0,
            bg=COLORS.surface_alt,
            activebackground=COLORS.surface_pressed,
            fg=COLORS.text_muted,
            activeforeground=COLORS.text,
            font=(FONT["family"], FONT["small"]),
            padx=14,
            cursor="hand2",
        )
        command.pack(fill="both", expand=True, padx=3, pady=3, ipady=5)

        right = tk.Frame(topbar, bg=COLORS.surface)
        right.grid(row=0, column=2, padx=(12, 22), pady=12, sticky="e")
        self.dirty_label = tk.Label(
            right,
            text="●  Salvo",
            bg=COLORS.success_soft,
            fg=COLORS.success,
            font=(FONT["family"], 8, "bold"),
            padx=9,
            pady=5,
        )
        self.dirty_label.pack(side="left", padx=(0, 12))
        avatar = tk.Label(
            right,
            text="SR",
            bg=COLORS.primary_soft,
            fg=COLORS.primary,
            font=(FONT["family"], 9, "bold"),
            padx=8,
            pady=6,
        )
        avatar.pack(side="left")
        tk.Label(
            right,
            text="Administrador",
            bg=COLORS.surface,
            fg=COLORS.text,
            font=(FONT["family"], 9, "bold"),
        ).pack(side="left", padx=(8, 0))

    def _nav_hover(self, button: tk.Widget, name: str, entering: bool) -> None:
        if name == self._active_nav:
            return
        if not entering:
            try:  # passar de uma parte do item para outra não é sair dele
                x, y = button.winfo_pointerxy()
                inside = button.winfo_containing(x, y)
            except (tk.TclError, KeyError):
                inside = None
            while inside is not None and inside is not button:
                inside = getattr(inside, "master", None)
            if inside is button:
                return
        self._nav_paint_item(name, shell.NAVY_HOVER if entering else shell.NAVY)

    def _register_commands(self) -> None:
        commands = (
            StudioCommand("project.new", "Novo projeto", "Projeto", "Ctrl+N", ("novo", "criar"), self.new_project),
            StudioCommand("project.open", "Abrir projeto", "Projeto", "Ctrl+O", ("srproject", "srpack"), self.open_project),
            StudioCommand("project.save", "Salvar projeto", "Projeto", "Ctrl+S", ("salvar",), self.save_project),
            StudioCommand("project.package", "Criar pacote portátil SR", "Projeto", "", ("srpack", "portatil", "backup"), self.create_portable_package),
            StudioCommand("import.source", "Importar Excel ou Canva/PPTX", "Importação", "Ctrl+I", ("xlsx", "pptx", "canva"), self.import_source),
            StudioCommand("view.editor", "Abrir Encartes Studio", "Navegação", "Ctrl+2", ("editor",), lambda: self.navigate("Encartes Studio")),
            StudioCommand("view.ai", "Abrir SR IA", "Navegação", "Ctrl+3", ("ia", "assistente"), lambda: self.navigate("SR IA")),
            StudioCommand("view.validation", "Abrir validação", "Navegação", "Ctrl+4", ("qualidade", "erros"), lambda: self.navigate("Validação")),
            StudioCommand("view.proof", "Abrir Modo Prova", "Qualidade", "Ctrl+5", ("aprovar", "revisar paginas"), self.show_proof),
            StudioCommand("view.export", "Abrir exportação", "Navegação", "Ctrl+6", ("pdf", "png", "instagram"), lambda: self.navigate("Exportação")),
            StudioCommand("layout.learn", "Aprender layout da página atual", "Modelos", "", ("template", "padrao"), self.learn_current_layout),
            StudioCommand("project.review", "Revisar campanha", "Qualidade", "Ctrl+R", ("preflight", "validar"), lambda: self.navigate("Validação")),
        )
        self.commands.extend(commands)

    def _bind_shortcuts(self) -> None:
        bindings = {
            "<Control-k>": self.open_palette,
            "<Control-n>": self.new_project,
            "<Control-o>": self.open_project,
            "<Control-s>": self.save_project,
            "<Control-i>": self.import_source,
            "<Control-Key-1>": lambda _e=None: self.navigate("Início"),
            "<Control-Key-2>": lambda _e=None: self.navigate("Encartes Studio"),
            "<Control-Key-3>": lambda _e=None: self.navigate("SR IA"),
            "<Control-Key-4>": lambda _e=None: self.navigate("Validação"),
            "<Control-Key-5>": lambda _e=None: self.show_proof(),
            "<Control-Key-6>": lambda _e=None: self.navigate("Exportação"),
        }
        for sequence, handler in bindings.items():
            self.bind_all(sequence, handler)

    def navigate(self, name: str) -> None:
        library_routes = {
            "Banco de Produtos": "Produtos",
            "Banco de Imagens": "Imagens",
            "Planilhas": "Planilhas",
            "Modelos": "Modelos",
        }
        if name in library_routes:
            self._library_tab = library_routes[name]
            name = "Biblioteca"
        self._active_nav = name
        self._paint_nav(name)
        title, subtitle = PAGE_META.get(name, (name, "SR Studio Professional"))
        self.topbar_title.configure(text=title)
        self.topbar_subtitle.configure(text=subtitle)
        self._clear()
        factories = {
            "Início": self._home,
            "Central 5.0": self._central,
            "Encartes Studio": lambda: EncartesStudioView(self.content, self.project),
            "Biblioteca": self._library_view,
            "Banco de Produtos": self._products_view,
            "Planilhas": self._imports_view,
            "Modelos": self._templates_view,
            "Validação": lambda: ValidationView(self.content, self.project),
            "Exportação": lambda: ExportView(self.content, self.project),
            "SR IA": lambda: SRIAView(self.content, self.project, self._mark_changed),
            "Configurações": self._settings_view,
        }
        factories.get(name, self._home)()

    def _clear(self) -> None:
        for child in self.content.winfo_children():
            child.destroy()
        # As imagens da tela fechada precisam ser soltas por esta thread: soltas por
        # uma tarefa em segundo plano, elas fazem essa tarefa esperar a janela.
        self.after_idle(gc.collect)

    def _page_root(self) -> tk.Frame:
        root = tk.Frame(self.content, bg=COLORS.bg)
        root.pack(
            fill="both",
            expand=True,
            padx=LAYOUT["page_pad_x"],
            pady=LAYOUT["page_pad_y"],
        )
        return root

    def _home(self) -> None:
        audit = self.audit.inspect(self.project)
        root = self._page_root()

        hero = card(root)
        hero.pack(fill="x", pady=(0, 14))
        left = tk.Frame(hero, bg=COLORS.surface)
        left.pack(side="left", fill="both", expand=True, padx=24, pady=22)
        eyebrow(left, "Projeto atual", bg=COLORS.surface).pack(anchor="w")
        tk.Label(
            left,
            text=self.project.name,
            bg=COLORS.surface,
            fg=COLORS.text,
            font=(FONT["family"], FONT["display"], "bold"),
        ).pack(anchor="w", pady=(4, 4))
        tk.Label(
            left,
            text="Do Excel ou Canva até o arquivo final, com revisão e autosave em cada etapa.",
            bg=COLORS.surface,
            fg=COLORS.text_muted,
            font=(FONT["family"], FONT["body"]),
        ).pack(anchor="w")
        hero_actions = tk.Frame(left, bg=COLORS.surface)
        hero_actions.pack(anchor="w", pady=(18, 0))
        ttk.Button(hero_actions, text="＋  Importar campanha", style="Primary.TButton", command=self.import_source).pack(side="left")
        ttk.Button(hero_actions, text="Abrir editor", style="Ghost.TButton", command=lambda: self.navigate("Encartes Studio")).pack(side="left", padx=(8, 0))
        ttk.Button(hero_actions, text="Salvar", style="Ghost.TButton", command=self.save_project).pack(side="left", padx=(8, 0))

        status = tk.Frame(hero, bg=COLORS.surface_alt, width=260)
        status.pack(side="right", fill="y", padx=(0, 16), pady=16)
        status.pack_propagate(False)
        eyebrow(status, "Status da campanha", bg=COLORS.surface_alt).pack(anchor="w", padx=16, pady=(15, 7))
        ready_tone = "success" if audit.ready_to_export else "warning"
        ready_text = "PRONTA PARA EXPORTAR" if audit.ready_to_export else "EM PREPARAÇÃO"
        pill(status, ready_text, ready_tone).pack(anchor="w", padx=16)
        divider(status).pack(fill="x", padx=16, pady=12)
        tk.Label(
            status,
            text=f"Qualidade  {audit.quality}/100",
            bg=COLORS.surface_alt,
            fg=COLORS.text,
            font=(FONT["family"], 10, "bold"),
        ).pack(anchor="w", padx=16)
        tk.Label(
            status,
            text=f"{audit.validation_errors} erro(s) · {audit.missing_images} sem imagem",
            bg=COLORS.surface_alt,
            fg=COLORS.text_muted,
            font=(FONT["family"], FONT["small"]),
        ).pack(anchor="w", padx=16, pady=(4, 0))

        metrics = tk.Frame(root, bg=COLORS.bg)
        metrics.pack(fill="x", pady=(0, 14))
        metric_data = (
            ("Produtos", audit.products, "◇", "primary"),
            ("Páginas", audit.pages, "▤", "purple"),
            ("Cards no encarte", audit.cards, "▣", "primary"),
            ("Qualidade", f"{audit.quality}/100", "✓", "success" if audit.quality >= 80 else "warning"),
            ("Erros", audit.validation_errors, "!", "danger" if audit.validation_errors else "success"),
        )
        for index, (label, value, icon, tone) in enumerate(metric_data):
            metrics.columnconfigure(index, weight=1)
            item = metric_card(metrics, label=label, value=str(value), icon=icon, tone=tone)
            item.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 5, 0 if index == 4 else 5))

        columns = tk.Frame(root, bg=COLORS.bg)
        columns.pack(fill="both", expand=True)
        columns.columnconfigure(0, weight=3)
        columns.columnconfigure(1, weight=2)
        columns.rowconfigure(0, weight=1)

        quick = card(columns)
        quick.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self._panel_title(quick, "Ações rápidas", "Continue o fluxo sem procurar ferramentas no menu.")
        actions = tk.Frame(quick, bg=COLORS.surface)
        actions.pack(fill="x", padx=16, pady=(0, 14))
        quick_actions = (
            ("Encartes Studio", "Editar páginas, produtos e layout", "▣", lambda: self.navigate("Encartes Studio"), "primary"),
            ("SR IA", "Organizar, revisar e executar ações inteligentes", "✦", lambda: self.navigate("SR IA"), "purple"),
            ("Modo Prova", "Conferir e aprovar página por página", "✓", self.show_proof, "success"),
            ("Exportação", "Gerar PDF, PNG e formatos sociais", "⇧", lambda: self.navigate("Exportação"), "primary"),
        )
        for row_index, (title, detail, icon, command, tone) in enumerate(quick_actions):
            tile = action_tile(actions, title=title, detail=detail, icon=icon, command=command, tone=tone)
            tile.pack(fill="x", pady=(0, 7 if row_index < len(quick_actions) - 1 else 0))

        right_column = tk.Frame(columns, bg=COLORS.bg)
        right_column.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self._recommendations(right_column)
        self._recent_projects(right_column)

    def _central(self) -> None:
        audit = self.audit.inspect(self.project)
        root = self._page_root()
        page_header(root, "Central 5.0", "Saúde técnica, integridade e operação do projeto atual.").pack(fill="x", pady=(0, 18))

        grid = tk.Frame(root, bg=COLORS.bg)
        grid.pack(fill="x", pady=(0, 14))
        items = (
            ("Integridade", "OK" if audit.validation_errors == 0 else f"{audit.validation_errors} erro(s)", "✓", "success" if audit.validation_errors == 0 else "danger"),
            ("Exportação", "Liberada" if audit.ready_to_export else "Bloqueada", "⇧", "success" if audit.ready_to_export else "warning"),
            ("Sem imagem", str(audit.missing_images), "◇", "warning" if audit.missing_images else "success"),
            ("Não utilizados", str(audit.orphan_products), "○", "neutral"),
        )
        for index, (label, value, icon, tone) in enumerate(items):
            grid.columnconfigure(index, weight=1)
            metric_card(grid, label=label, value=value, icon=icon, tone=tone).grid(
                row=0,
                column=index,
                sticky="nsew",
                padx=(0 if index == 0 else 5, 0 if index == len(items) - 1 else 5),
            )

        body = card(root)
        body.pack(fill="both", expand=True)
        self._panel_title(body, "Infraestrutura do projeto", "Serviços essenciais que protegem o fluxo de trabalho.")
        rows = (
            ("Autosave", "Ativo · verificação a cada 12 s", "success"),
            ("Banco local de produtos", "SQLite conectado", "success"),
            ("Recuperação de projeto", "Crash Guard ativo", "success"),
            ("Biblioteca de modelos", f"{len(self.templates.all())} modelos disponíveis", "primary"),
            ("Canal da aplicação", "Professional · Development", "neutral"),
        )
        for index, (title, value, tone) in enumerate(rows):
            row = tk.Frame(body, bg=COLORS.surface)
            row.pack(fill="x", padx=16)
            tk.Label(
                row,
                text=title,
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["body"], "bold"),
            ).pack(side="left", pady=12)
            pill(row, value, tone).pack(side="right")
            if index < len(rows) - 1:
                divider(body).pack(fill="x", padx=16)

    def _library_view(self) -> None:
        """One navigation destination for all reusable production material."""
        selected = getattr(self, "_library_tab", "Produtos")
        if selected not in ("Produtos", "Imagens", "Planilhas", "Modelos"):
            selected = "Produtos"
        self._library_tab = selected
        shell = tk.Frame(self.content, bg=COLORS.bg)
        shell.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=LAYOUT["page_pad_y"])
        page_header(shell, "Biblioteca", "Produtos, imagens, planilhas e modelos em um só lugar.").pack(fill="x", pady=(0, 16))
        tabs = tk.Frame(shell, bg=COLORS.bg)
        tabs.pack(fill="x", pady=(0, 12))
        for label, icon in (("Produtos", "◇"), ("Imagens", "▧"), ("Planilhas", "▦"), ("Modelos", "▤")):
            active = label == selected
            button = tk.Button(
                tabs, text=f"  {label}", compound="left",
                image=icon_photo(self, GLYPHS[icon], "#FFFFFF" if active else COLORS.primary, 17) or "",
                command=lambda tab=label: self._select_library_tab(tab),
                bg=COLORS.sidebar_active if active else COLORS.surface,
                fg="white" if active else COLORS.text,
                activebackground=COLORS.primary_hover if active else COLORS.sidebar_hover,
                activeforeground="white" if active else COLORS.text,
                font=(FONT["family"], FONT["small"], "bold" if active else "normal"),
                relief="flat", bd=0, padx=16, pady=11, cursor="hand2",
            )
            button.pack(side="left", padx=(0, 8))
        body = tk.Frame(shell, bg=COLORS.bg)
        body.pack(fill="both", expand=True)
        self._library_tab_content(body, selected)

    def _select_library_tab(self, tab: str) -> None:
        self._library_tab = tab
        self.navigate("Biblioteca")

    def _library_tab_content(self, body: tk.Frame, tab: str) -> None:
        if tab == "Imagens":
            panel = card(body)
            panel.pack(fill="both", expand=True)
            self._empty_table(panel, "Banco de Imagens", "Abra a edição Professional para gerenciar imagens.")
            return
        original_content = self.content
        try:
            self.content = body
            {"Produtos": self._products_view, "Planilhas": self._imports_view,
             "Modelos": self._templates_view}[tab]()
        finally:
            self.content = original_content

    def _products_view(self) -> None:
        root = self._page_root()
        header = page_header(
            root,
            "Banco de Produtos",
            "Produtos carregados no projeto e memória local reutilizável.",
            action_text="Importar produtos",
            action=self.import_source,
        )
        header.pack(fill="x", pady=(0, 18))

        summary = tk.Frame(root, bg=COLORS.bg)
        summary.pack(fill="x", pady=(0, 12))
        summary.columnconfigure(0, weight=1)
        summary.columnconfigure(1, weight=1)
        summary.columnconfigure(2, weight=1)
        total = len(self.project.products)

        def show_counts(with_image: int, hint: str = "") -> None:
            for child in summary.winfo_children():
                child.destroy()
            missing = total - with_image
            for column, (label, value, icon, tone) in enumerate((
                ("No projeto", total, "◇", "primary"),
                ("Com foto", with_image, "✓", "success"),
                ("Sem foto", missing, "!", "warning" if missing else "success"),
            )):
                metric_card(summary, label=label + (hint if column else ""), value=str(value), icon=icon, tone=tone).grid(
                    row=0, column=column, sticky="nsew", padx=(6 if column else 0, 6 if column < 2 else 0))

        show_counts(sum(1 for product in self.project.products if product.has_image), " · conferindo...")

        table = card(root)
        table.pack(fill="both", expand=True)
        if not self.project.products:
            show_counts(0)
            self._empty_table(table, "Nenhum produto no projeto", "Importe uma planilha ou PPTX para começar.")
            return
        # Tabela com rolagem: todos os produtos aparecem, e centenas deles abrem na hora.
        tree = ttk.Treeview(table, columns=("code", "name", "price", "photo"), show="headings", selectmode="browse")
        for key, label, width in (("code", "Código", 110), ("name", "Produto", 460), ("price", "Preço / unidade", 160), ("photo", "Foto", 130)):
            tree.heading(key, text=label, anchor="w")
            tree.column(key, width=width, minwidth=70, stretch=key == "name", anchor="w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 8), pady=12)
        tree.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=12)
        products = list(self.project.products)
        for index, product in enumerate(products):
            price = f"R$ {product.price:.2f}".replace(".", ",") if product.price is not None else "—"
            tree.insert("", "end", iid=str(index), values=(product.code, product.name, f"{price}  /{product.unit}",
                                                             "Pronta" if product.has_image else "Conferindo..."))

        def checked(photos: list[bool]) -> None:
            show_counts(sum(photos))
            for index, ready in enumerate(photos):
                tree.set(str(index), "photo", "Pronta" if ready else "Sem foto")
            if not all(photos) and hasattr(self, "show_missing_photos"):
                ttk.Button(header, text="Resolver os sem foto", command=self.show_missing_photos).pack(side="right", padx=(16, 0))

        def check() -> list[bool]:
            from srstudio.graphics2.product_image_library import read_product_links
            from srstudio.graphics2.studio_gallery import photo_for
            links = read_product_links()
            return [bool(photo_for(product, links)) for product in products]

        run_background(root, check, checked, lambda _error: show_counts(sum(1 for p in products if p.has_image)), name="sr-products-photos")

    def _imports_view(self) -> None:
        root = self._page_root()
        page_header(root, "Planilhas e Importação", "Entrada de produtos e artes para o fluxo do SR Studio.").pack(fill="x", pady=(0, 18))

        actions = tk.Frame(root, bg=COLORS.bg)
        actions.pack(fill="x", pady=(0, 14))
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)
        excel = action_tile(
            actions,
            title="Importar Excel / XLSM",
            detail="Ler produtos, preços, unidade, limite, validade e categorias.",
            icon="▦",
            command=self.import_source,
            tone="primary",
        )
        excel.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        pptx = action_tile(
            actions,
            title="Importar Canva / PPTX",
            detail="Reconhecer layout, textos, imagens e Product Cards da arte.",
            icon="▣",
            command=self.import_source,
            tone="purple",
        )
        pptx.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        info = card(root)
        info.pack(fill="both", expand=True)
        self._panel_title(info, "Última origem", "Referência do arquivo mais recente usado pelo projeto.")
        source = self.project.settings.get("pptx_source")
        if source:
            tk.Label(
                info,
                text=str(source),
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["body"], "bold"),
                wraplength=960,
                justify="left",
            ).pack(anchor="w", padx=16, pady=(0, 6))
            pill(info, "CANVA / PPTX", "purple").pack(anchor="w", padx=16, pady=(0, 16))
        else:
            self._empty_table(info, "Nenhum arquivo importado ainda", "Escolha Excel, XLSM ou um PPTX exportado do Canva.")

    def _templates_view(self) -> None:
        root = self._page_root()
        page_header(
            root,
            "Modelos",
            "Templates nativos e layouts aprendidos a partir das campanhas SR.",
            action_text="Aprender layout atual",
            action=self.learn_current_layout,
        ).pack(fill="x", pady=(0, 18))

        grid = tk.Frame(root, bg=COLORS.bg)
        grid.pack(fill="x")
        templates = list(self.templates.all())
        for column in range(3):
            grid.columnconfigure(column, weight=1)
        for index, template in enumerate(templates):
            item = card(grid)
            item.grid(row=index // 3, column=index % 3, sticky="nsew", padx=6, pady=6)
            top = tk.Frame(item, bg=COLORS.surface)
            top.pack(fill="x", padx=15, pady=(15, 8))
            tk.Label(
                top,
                text="▤",
                bg=COLORS.primary_soft,
                fg=COLORS.primary,
                font=(FONT["family"], 13, "bold"),
                padx=9,
                pady=7,
            ).pack(side="left")
            pill(top, template.category.upper(), "neutral").pack(side="right")
            tk.Label(
                item,
                text=template.name,
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["section"], "bold"),
            ).pack(anchor="w", padx=15)
            tk.Label(
                item,
                text=f"{int(template.page_width)} × {int(template.page_height)}  ·  {template.layout}",
                bg=COLORS.surface,
                fg=COLORS.text_muted,
                font=(FONT["family"], FONT["small"]),
            ).pack(anchor="w", padx=15, pady=(4, 15))

    def _settings_view(self) -> None:
        root = self._page_root()
        page_header(root, "Configurações", "Preferências, armazenamento e infraestrutura local do SR Studio.").pack(fill="x", pady=(0, 18))
        body = card(root)
        body.pack(fill="x")
        appearance = tk.Frame(body, bg=COLORS.surface)
        appearance.pack(fill="x", padx=16, pady=11)
        tk.Label(
            appearance, text="Aparência", bg=COLORS.surface, fg=COLORS.text,
            font=(FONT["family"], FONT["body"], "bold"),
        ).pack(side="left")
        tk.Button(
            appearance,
            text="Usar modo claro" if self._ui_theme == "dark" else "Ativar modo noturno",
            command=lambda: self.set_ui_theme("light" if self._ui_theme == "dark" else "dark"),
            bg=COLORS.primary_soft, fg=COLORS.primary, relief="flat", padx=12, pady=6,
        ).pack(side="right")
        divider(body).pack(fill="x", padx=16)
        self._printer_setting(body)
        divider(body).pack(fill="x", padx=16)
        log = self.data_dir / "logs" / ERROR_LOG
        rows = (
            ("Dados locais", str(self.data_dir), "Pasta de projetos, cache e banco local"),
            ("Autosave", "30 segundos", "Salvamento automático da sessão ativa"),
            ("Versão", __version_name__ or __release_label__, "Instalada neste computador"),
            ("Canal", "Beta" if __version_name__.lower().startswith("beta") else "Estável" if __version_name__ else "Em desenvolvimento",
             "De onde este computador recebe as atualizações"),
            ("Registro de erros", "Nenhum erro registrado" if not log.is_file() else f"Último em {datetime.fromtimestamp(log.stat().st_mtime):%d/%m/%Y %H:%M}",
             str(log)),
        )
        for index, (title, value, detail) in enumerate(rows):
            row = tk.Frame(body, bg=COLORS.surface)
            row.pack(fill="x", padx=16, pady=11)
            text = tk.Frame(row, bg=COLORS.surface)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(
                text,
                text=title,
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["body"], "bold"),
            ).pack(anchor="w")
            tk.Label(
                text,
                text=detail,
                bg=COLORS.surface,
                fg=COLORS.text_muted,
                font=(FONT["family"], FONT["small"]),
            ).pack(anchor="w", pady=(2, 0))
            tk.Label(
                row,
                text=value,
                bg=COLORS.surface_alt,
                fg=COLORS.text,
                font=(FONT["family"], FONT["small"], "bold"),
                padx=10,
                pady=6,
            ).pack(side="right")
            if index < len(rows) - 1:
                divider(body).pack(fill="x", padx=16)

    def _printer_setting(self, body) -> None:
        """Impressora principal: para onde vai o "Imprimir" de Promoções e Atacado (Beta 1.14)."""
        from srstudio.posters import printing

        row = tk.Frame(body, bg=COLORS.surface)
        row.pack(fill="x", padx=16, pady=11)
        text = tk.Frame(row, bg=COLORS.surface)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="Impressora principal", bg=COLORS.surface, fg=COLORS.text,
                 font=(FONT["family"], FONT["body"], "bold")).pack(anchor="w")
        tk.Label(text, text="Para onde vai o botão Imprimir de Promoções e Atacado", bg=COLORS.surface,
                 fg=COLORS.text_muted, font=(FONT["family"], FONT["small"])).pack(anchor="w", pady=(2, 0))
        if not printing.available():
            tk.Label(row, text="Disponível no Windows", bg=COLORS.surface_alt, fg=COLORS.text,
                     font=(FONT["family"], FONT["small"], "bold"), padx=10, pady=6).pack(side="right")
            return
        installed = printing.printers()
        fallback = printing.default_printer()
        windows_default = f"Padrão do Windows ({fallback})" if fallback else "Padrão do Windows"
        saved = printing.load_choice(self.data_dir)
        choice = tk.StringVar(value=saved.printer if saved.printer in installed else windows_default)
        tk.Button(
            row, text="Configurar", bg=COLORS.primary_soft, fg=COLORS.primary, relief="flat", padx=12, pady=6,
            command=lambda: self._printer_preferences(choice.get(), windows_default),
        ).pack(side="right", padx=(8, 0))
        box = ttk.Combobox(row, textvariable=choice, values=[windows_default, *installed], state="readonly", width=34)
        box.pack(side="right")

        def picked(_event=None) -> None:
            name = "" if choice.get() == windows_default else choice.get()
            current = printing.load_choice(self.data_dir)
            keep = current.devmode if current.printer == name else b""  # a configuração é de cada impressora
            printing.save_choice(self.data_dir, printing.PrinterChoice(printer=name, devmode=keep))
            self.toast.show(f"Impressora principal: {name or windows_default}.", "success", 3200)

        box.bind("<<ComboboxSelected>>", picked)

    def _printer_preferences(self, shown: str, windows_default: str) -> None:
        from srstudio.posters import printing

        name = "" if shown == windows_default else shown
        current = printing.load_choice(self.data_dir)
        if current.printer != name:
            current = printing.PrinterChoice(printer=name)
        try:
            owner = int(self.wm_frame(), 16)
            changed = printing.printer_preferences(owner, current)
        except (printing.PrintingError, ValueError, tk.TclError) as exc:
            self.toast.show(str(exc), "danger", 6000)
            return
        if changed is not None:
            printing.save_choice(self.data_dir, changed)
            self.toast.show("Configuração da impressora guardada para o botão Imprimir.", "success", 3600)

    def show_proof(self) -> str:
        self._clear()
        self.topbar_title.configure(text="Modo Prova")
        self.topbar_subtitle.configure(text="Aprovação visual página por página")
        ProofView(self.content, self.project, self._mark_changed)
        return "break"

    def open_palette(self, _event=None) -> str:
        CommandPalette(self, self.commands)
        return "break"

    def new_project(self, _event=None) -> str:
        self.session.refresh_dirty()
        if self.session.state.dirty and not messagebox.askyesno(
            "Novo projeto",
            "Existem alterações não salvas. Criar outro projeto?",
        ):
            return "break"
        self._attach_project(StudioProject(name="Novo Projeto SR"))
        self.navigate("Início")
        return "break"

    def open_project(self, _event=None) -> str:
        path = filedialog.askopenfilename(filetypes=[("Projeto SR", "*.srproject *.srpack"), ("Todos", "*.*")])
        if not path:
            return "break"
        self._open_project_path(Path(path))
        return "break"

    def _open_project_path(self, source: Path) -> None:
        try:
            if source.suffix.lower() == ".srpack":
                unpack_dir = self.data_dir / "packages" / source.stem
                project = self.package.extract(source, unpack_dir)
                project_path = ""
            else:
                project = self.store.load(source)
                project_path = str(source)
            self._attach_project(project)
            self.session.state.project_path = project_path
            if project_path:
                self.recent.touch(project_path, project.name)
            self.navigate("Início")
        except Exception as exc:
            messagebox.showerror("Abrir projeto", f"Não foi possível abrir.\n\n{exc}")

    def save_project(self, _event=None) -> str:
        path = self.session.state.project_path
        if not path:
            path = filedialog.asksaveasfilename(
                defaultextension=".srproject",
                filetypes=[("Projeto SR", "*.srproject")],
            )
        if not path:
            return "break"
        try:
            saved = self.session.save(path)
            self.recent.touch(saved, self.project.name)
            self._refresh_dirty()
        except Exception as exc:
            messagebox.showerror("Salvar projeto", f"Não foi possível salvar.\n\n{exc}")
        return "break"

    def create_portable_package(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".srpack", filetypes=[("Pacote SR", "*.srpack")])
        if path:
            try:
                result = self.package.create(self.project, path)
                messagebox.showinfo("Pacote criado", str(result))
            except Exception as exc:
                messagebox.showerror("Pacote portátil", str(exc))

    def import_source(self, _event=None) -> str:
        path = filedialog.askopenfilename(
            filetypes=[("Excel / Canva PPTX", "*.xlsx *.xlsm *.pptx"), ("Todos", "*.*")]
        )
        if not path:
            return "break"
        try:
            result = self.workflow.import_source(path)
            messagebox.showinfo("Importação", result.message)
            self.navigate("Encartes Studio")
            self._refresh_dirty()
        except Exception as exc:
            messagebox.showerror("Importação", f"Falha na importação.\n\n{exc}")
        return "break"

    def learn_current_layout(self) -> None:
        page = self.project.pages[0]
        template = self.layout_learning.learn_page(page, f"SR {page.name}")
        learned = self.project.settings.setdefault("learned_templates", [])
        learned.append(
            {
                "name": template.name,
                "page_width": template.page_width,
                "page_height": template.page_height,
                "background": template.background,
                "metadata": template.metadata,
                "slots": [
                    {
                        "x": slot.x,
                        "y": slot.y,
                        "width": slot.width,
                        "height": slot.height,
                        "role": slot.role,
                    }
                    for slot in template.slots
                ],
            }
        )
        self._mark_changed()
        messagebox.showinfo(
            "Layout aprendido",
            f"'{template.name}' salvo no projeto com {len(template.slots)} slot(s).",
        )

    def _offer_recovery(self) -> None:
        candidates = self.store.recovery_candidates()
        if self.crash_guard.should_offer_safe_mode() and candidates:
            if messagebox.askyesno(
                "Recuperação do SR Studio",
                "A execução anterior terminou inesperadamente. Restaurar o autosave mais recente?",
            ):
                for candidate in candidates[:5]:  # o último pode ter ficado pela metade; os anteriores ainda servem
                    try:
                        self._attach_project(self.store.load(candidate))
                        break
                    except Exception:  # noqa: BLE001 - tenta o próximo e deixa registrado
                        log_error(self.data_dir / "logs", f"recuperar {candidate.name}", *sys.exc_info())
                else:
                    messagebox.showwarning(
                        "Recuperação do SR Studio",
                        "Não consegui abrir o salvamento automático. Os arquivos continuam guardados em:\n"
                        f"{candidates[0].parent}",
                    )
            self.crash_guard.clear()

    def _maintenance_tick(self) -> None:
        try:
            if getattr(self, "_importing_source", False):
                return  # o projeto está recebendo produtos agora; salva na próxima volta
            path = self.session.autosave()
            if path:
                self.sidebar_status.configure(text="Autosave atualizado")
            elif self.sidebar_status.cget("text").startswith(("Autosave", "⚠")):
                self.sidebar_status.configure(text="Autosave ativo")  # não apaga o estado do Banco SR
            self._show_dirty(self.session.state.dirty)
        except Exception:
            self.sidebar_status.configure(text="⚠ Autosave com falha")
        finally:
            self.after(12000, self._maintenance_tick)

    def _refresh_dirty(self) -> None:
        self._show_dirty(self.session.refresh_dirty())

    def _show_dirty(self, dirty: bool) -> None:
        if dirty:
            self.dirty_label.configure(text="●  Alterado", fg=COLORS.warning, bg=COLORS.warning_soft)
        else:
            self.dirty_label.configure(text="●  Salvo", fg=COLORS.success, bg=COLORS.success_soft)
        self._queue_ui_theme_refresh()

    def _mark_changed(self) -> None:
        self.session.mark_dirty()
        self._refresh_dirty()

    def report_callback_exception(self, exc_type, exc, trace) -> None:
        """Erro em um clique não pode sumir: fica no registro e a pessoa é avisada."""
        path = log_error(self.data_dir / "logs", "janela", exc_type, exc, trace) if hasattr(self, "data_dir") else None
        toast = getattr(self, "toast", None)
        if toast is not None and path is not None:
            try:
                toast.show("Essa ação falhou. O detalhe ficou em Configurações → Registro de erros.", "danger", 5200)
            except tk.TclError:
                pass

    def _recommendations(self, parent: tk.Widget) -> None:
        panel = card(parent)
        panel.pack(fill="x", pady=(0, 12))
        self._panel_title(panel, "SR IA · Recomendações", "Sugestões calculadas a partir do projeto atual.", icon="✦")
        suggestions = self.suggestions.suggest(self.project)[:4]
        if not suggestions:
            self._empty_table(panel, "Tudo certo por enquanto", "A SR IA não encontrou uma ação prioritária.")
            return
        for index, item in enumerate(suggestions):
            row = tk.Frame(panel, bg=COLORS.surface)
            row.pack(fill="x", padx=16, pady=6)
            tk.Label(
                row,
                text=str(index + 1),
                bg=COLORS.purple_soft,
                fg=COLORS.purple,
                font=(FONT["family"], FONT["small"], "bold"),
                padx=7,
                pady=4,
            ).pack(side="left", padx=(0, 9))
            text = tk.Frame(row, bg=COLORS.surface)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(
                text,
                text=item.title,
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["small"], "bold"),
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                text,
                text=item.detail,
                bg=COLORS.surface,
                fg=COLORS.text_muted,
                font=(FONT["family"], FONT["micro"]),
                anchor="w",
                wraplength=390,
                justify="left",
            ).pack(fill="x", pady=(2, 0))
        tk.Frame(panel, bg=COLORS.surface, height=8).pack()

    def _recent_projects(self, parent: tk.Widget) -> None:
        items = self.recent.remove_missing()[:4]
        panel = card(parent)
        panel.pack(fill="both", expand=True)
        self._panel_title(panel, "Projetos recentes", "Continue de onde parou.")
        if not items:
            self._empty_table(panel, "Nenhum projeto recente", "Salve um projeto para ele aparecer aqui.")
            return
        for index, item in enumerate(items):
            row = tk.Frame(panel, bg=COLORS.surface, cursor="hand2")
            row.pack(fill="x", padx=16, pady=4)
            icon = tk.Label(
                row,
                text="▤",
                bg=COLORS.primary_soft,
                fg=COLORS.primary,
                font=(FONT["family"], 11, "bold"),
                padx=8,
                pady=6,
                cursor="hand2",
            )
            icon.pack(side="left", padx=(0, 9))
            text = tk.Frame(row, bg=COLORS.surface, cursor="hand2")
            text.pack(side="left", fill="x", expand=True)
            name = tk.Label(
                text,
                text=item.name,
                bg=COLORS.surface,
                fg=COLORS.text,
                font=(FONT["family"], FONT["small"], "bold"),
                anchor="w",
                cursor="hand2",
            )
            name.pack(fill="x")
            path = tk.Label(
                text,
                text=item.path,
                bg=COLORS.surface,
                fg=COLORS.text_subtle,
                font=(FONT["family"], FONT["micro"]),
                anchor="w",
                cursor="hand2",
            )
            path.pack(fill="x", pady=(2, 0))
            for widget in (row, icon, text, name, path):
                widget.bind("<Button-1>", lambda _e, p=item.path: self._open_project_path(Path(p)))
            if index < len(items) - 1:
                divider(panel).pack(fill="x", padx=16)
        tk.Frame(panel, bg=COLORS.surface, height=8).pack()

    def _panel_title(self, parent: tk.Widget, title: str, subtitle: str, icon: str = "") -> None:
        heading = tk.Frame(parent, bg=COLORS.surface)
        heading.pack(fill="x", padx=16, pady=(15, 11))
        if icon:
            icon_label(heading, icon, COLORS.purple, size=34).pack(side="left", padx=(0, 10))
        text = tk.Frame(heading, bg=COLORS.surface)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(
            text,
            text=title,
            bg=COLORS.surface,
            fg=COLORS.text,
            font=(FONT["family"], FONT["section"], "bold"),
        ).pack(anchor="w")
        tk.Label(
            text,
            text=subtitle,
            bg=COLORS.surface,
            fg=COLORS.text_muted,
            font=(FONT["family"], FONT["small"]),
        ).pack(anchor="w", pady=(2, 0))

    @staticmethod
    def _empty_table(parent: tk.Widget, title: str, detail: str) -> None:
        empty = tk.Frame(parent, bg=COLORS.surface)
        empty.pack(fill="both", expand=True, padx=16, pady=22)
        icon_label(empty, "○", COLORS.primary, size=52).pack()
        tk.Label(
            empty,
            text=title,
            bg=COLORS.surface,
            fg=COLORS.text,
            font=(FONT["family"], FONT["body"], "bold"),
        ).pack(pady=(5, 2))
        tk.Label(
            empty,
            text=detail,
            bg=COLORS.surface,
            fg=COLORS.text_muted,
            font=(FONT["family"], FONT["small"]),
        ).pack()

    def _close(self) -> None:
        try:
            self.session.autosave(force=True)
            self.crash_guard.clear()
            self.crash_guard.uninstall()
        finally:
            self.destroy()


def run() -> None:
    SRStudioWorkspace().mainloop()


if __name__ == "__main__":
    run()
