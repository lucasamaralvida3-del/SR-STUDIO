from __future__ import annotations

import gc
import os
import sys
import tkinter as tk
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio import __version__, __version_name__
from srstudio.core.money import reais
from srstudio.app.central_view import CentralView
from srstudio.app.club_list_view import ClubListView
from srstudio.app.commands import CommandRegistry, StudioCommand
from srstudio.app.components import action_tile, card, divider, eyebrow, metric_card, page_header, pill
from srstudio.app import settings_view
from srstudio.app import shell_look as shell
from srstudio.app.design import COLORS, FONT, LAYOUT, NAV_ICONS, NAV_SECTIONS, PAGE_META
from srstudio.app.background import run_background
from srstudio.app.fitting import shorten
from srstudio.app.look import GLYPHS, configure_controls, icon_label, icon_photo, polish, polish_one, style_widgets
from srstudio.app.ui_theme import apply_ttk_theme, apply_widget_theme, install_live_theme, normalized_theme, set_live_theme, touched_styles
from srstudio.app.builder_view import BuilderView
from srstudio.app.greens_view import GreensView
from srstudio.app.manual_poster_view import ManualPosterView
from srstudio.app.morning import Morning
from srstudio.app.palette import CommandPalette
from srstudio.app.profile_view import PersonChip, ProfileOption, ProfilePanel
from srstudio.app.scanntech_view import ScanView
from srstudio.app.scroll_page import ScrollPage
from srstudio.app.sounds import Sounder
from srstudio.app import tk_safe
from srstudio.core import steady_files
from srstudio.app.window import show_maximized
from srstudio.assets.catalog import AssetCatalog
from srstudio.core.models import StudioProject
from srstudio.diagnostics import backup
from srstudio.diagnostics.audit import ProjectAudit
from srstudio.diagnostics.crash_guard import CrashGuard
from srstudio.diagnostics.day_panel import plural, queue
from srstudio.diagnostics.error_log import explain, log_error, note_error, watch_threads
from srstudio.images.quality import ImageQualityAnalyzer
from srstudio.importers.shelf import SheetShelf, describe
from srstudio.intelligence.suggestions import SuggestionEngine
from srstudio.products.ciss import CissLink
from srstudio.products.club import ClubLink
from srstudio.products.club_send import ClubSender
from srstudio.products.costs import CostBook
from srstudio.products.live import LiveShelf
from srstudio.products.results import ResultBook
from srstudio.products.tv_site import TvSite
from srstudio.products.store_prices import LiveStore, StoreShelf
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData
from srstudio.products.scanntech import ScanLink
from srstudio.products.shelf import ShelfBook
from srstudio.products.database import ProductDatabase
from srstudio.projects.package import ProjectPackage
from srstudio.projects.recent import RecentProjectsStore
from srstudio.projects.session import ProjectSession
from srstudio.projects.store import ProjectStore
from srstudio.projects.unsaved import last_unsaved
from srstudio.settings.store import SettingsStore
from srstudio.templates.learning import LayoutLearningEngine
from srstudio.templates.registry import TemplateRegistry
from srstudio.workflows.professional import ProfessionalWorkflow


NAV_ICONS_FALLBACK = NAV_ICONS
NAV_BG = {True: shell.NAVY_ACTIVE, False: shell.NAVY}


UNNAMED = "Novo Projeto SR"


def _failure_text(exc: BaseException) -> str:
    """O motivo em palavras simples, quando a própria pessoa resolve; senão, onde está o detalhe."""
    from srstudio.core.plain_error import plain_error
    if isinstance(exc, (OSError, MemoryError)):
        return plain_error(exc)
    return "Essa ação falhou. O detalhe ficou em Configurações → Registro de erros."


class SRStudioWorkspace(tk.Tk):
    """Shell oficial do SR Studio 5.0 Professional."""

    def __init__(self) -> None:
        tk_safe.install()
        steady_files.install()
        super().__init__()
        self._ui_theme_store = SettingsStore()
        self._ui_theme_mark: tuple | None = None
        self._ui_theme_settings = self._ui_theme_store.load()
        self._ui_theme = normalized_theme(self._ui_theme_settings.theme)
        install_live_theme()  # cada peça já nasce na cor do tema: sem piscada branca ao trocar de menu
        self._ui_theme_style_original: dict = {}
        set_live_theme(self._ui_theme, self._ui_theme_style_original)
        self._ui_theme_styles: set[str] = set()
        self._ui_theme_refresh_queued = False
        self._polish_queued = self._settle_queued = False
        self._polish_fresh: list[tk.Misc] = []
        self._backing_up = False
        self._backup_warned: date | None = None
        self.title(f"SR Studio {__version_name__ or __version__} Professional")
        self.geometry("1580x960")
        # Em notebook de 768 linhas a altura mínima de 800 jogava o rodapé, com o Imprimir, para fora da tela.
        self.minsize(min(1280, self.winfo_screenwidth() - 16), min(800, self.winfo_screenheight() - 100))
        self.configure(bg=COLORS.bg)

        self.data_dir = Path.home() / ".srstudio5"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        watch_threads(self.data_dir / "logs")
        self.store = ProjectStore(self.data_dir / "autosave")
        self.recent = RecentProjectsStore(self.data_dir / "recent-projects.json")
        self.assets = AssetCatalog(self.data_dir / "assets")
        self.product_db = ProductDatabase(self.data_dir / "products.sqlite3")
        self.sheet_shelf = SheetShelf(self.data_dir / "planilhas")
        self.costs = CostBook(self.data_dir / "products.sqlite3")
        self.ciss = CissLink(self.data_dir / "ciss.json")
        self.club = ClubLink(self.data_dir / "clube.json")
        self.club_sender = ClubSender(self.club, self.data_dir / "clube-enviados.json")
        self.promo_data = PromoData(self.ciss, self.club, Memory(self.data_dir / "lista-aprendida.json"), self.costs.names, ResultBook(self.data_dir / "resultados.json"))
        self.scanntech = ScanLink(self.data_dir / "scanntech.json")
        self.tv_site = TvSite(self.ciss, self.data_dir / "tvs.json")
        self.store_shelf = StoreShelf(self.costs)
        self.morning = Morning(self)
        self.crash_guard = CrashGuard(self.data_dir / "crashes", __version__)
        self.crash_guard.install(lambda: self.session.state.project_path if hasattr(self, "session") else "")
        self.audit = ProjectAudit()
        self.suggestions = SuggestionEngine()
        self.image_quality = ImageQualityAnalyzer()
        self.templates = TemplateRegistry(self.data_dir / "templates")
        self.layout_learning = LayoutLearningEngine()
        self.commands = CommandRegistry()
        self.project = StudioProject(name=UNNAMED)
        self._attach_project(self.project)
        self._active_nav = "Início"

        self._style()
        self._shell()
        self.bind_all("<Map>", self._queue_ui_theme_refresh, add="+")
        self.bind_all("<Map>", lambda event: self._polish_new((event.widget,)), add="+")
        self.bind("<FocusIn>", self._sync_ui_theme_from_disk, add="+")
        self.bind("<Button-1>", self._close_palette, add="+")  # clicar fora da busca fecha, como nos outros menus
        self._register_commands()
        self._bind_shortcuts()
        self._offer_recovery()
        self.navigate("Início")
        self.after_idle(self._apply_ui_theme)
        self.after(12000, self._maintenance_tick)
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _attach_project(self, project: StudioProject) -> None:
        self.project = project
        self.session = ProjectSession(project, self.store, self.data_dir / "autosave", autosave_interval=self._ui_theme_settings.autosave_every)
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

    def _polish_new(self, widgets) -> None:
        """Peças que acabaram de aparecer: só elas agora, e o programa inteiro uma vez, quando a tela assentar.

        Uma tela aparece aos poucos, e cada pedacinho repassava todas as peças do programa: treze voltas em uma troca de aba.
        """
        widgets = [widget for widget in widgets if not getattr(widget, "_sr_corner", False)]  # o canto redondo é daqui mesmo
        cards = [widget for widget in widgets if type(widget) is tk.Frame]
        if cards and not self._polish_fresh:
            self.after_idle(self._polish_waiting)
        self._polish_fresh += cards
        if widgets and not self._settle_queued:
            self._settle_queued = True
            self.after(150, self._settle)

    def _polish_waiting(self) -> None:
        fresh, self._polish_fresh = self._polish_fresh, []
        for widget in fresh:
            polish_one(widget)

    def _settle(self) -> None:
        self._settle_queued = False
        polish(self)

    def present(self) -> None:
        """Mostra o programa: sempre na tela inteira, na tela inicial escolhida."""
        show_maximized(self)
        page = self.start_page()
        if page != self._active_nav:
            self.navigate(page)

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
        self._queue_polish()
        bell = getattr(self, "bell", None)
        if bell is not None:
            bell.refresh()  # o desenho do sininho muda com o tema

    def _refresh_ui_theme(self) -> None:
        """Tela nova no modo noturno: pinta só o que chegou agora.

        Mexer num estilo faz o Tk redesenhar o programa inteiro. Refazer todos a cada troca de
        menu deixava o modo noturno três vezes mais lento que o claro.
        """
        self._ui_theme_refresh_queued = False
        painted = apply_widget_theme(self, self._ui_theme)
        names = self._styles_of(painted)
        self._paint_styles((names - self._ui_theme_styles) | (touched_styles() & (names | self._ui_theme_styles)))
        self._ui_theme_styles |= names
        self._polish_new(painted)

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

    def _sync_ui_theme_from_disk(self, _event=None) -> None:
        """O Estúdio pode ter trocado o tema. Cada clique em um campo passa por aqui: só lê o arquivo se ele mudou."""
        try:
            info = os.stat(self._ui_theme_store.path)
            mark = (info.st_mtime_ns, info.st_size, info.st_ino)
        except OSError:
            mark = None
        if mark == self._ui_theme_mark:
            return
        self._ui_theme_mark = mark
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
        self._ui_theme_settings = self._ui_theme_store.update(theme=chosen)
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
        subtitle = shell.subtitle_of(label)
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

    def _nav_paint_item(self, label: str, color: str) -> None:
        item = self.nav_buttons.get(label)
        if item is None or not item.winfo_exists() or getattr(item, "_sr_nav_color", "") == color:
            return
        item._sr_nav_color = color
        item.configure(highlightbackground=color)
        for part in getattr(item, "_sr_nav_parts", (item,)):
            part.configure(bg=color)
        polish_one(item)  # só este item mudou de cor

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
        self.sidebar_status = tk.Label(footer, text="Salvamento automático", bg=shell.NAVY_CARD, fg=shell.TEXT_CARD,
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
        shorten(command, {command: "   Buscar"})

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
        self.person_chip = PersonChip(right, self._person_menu)
        self.person_chip.frame.pack(side="left")

    # ---- Perfil ----------------------------------------------------------------
    def _person_menu(self) -> None:
        """Clicar no nome abre as opções do perfil; clicar de novo fecha."""
        panel = getattr(self, "_profile_panel", None)
        if panel is not None and panel.alive:
            panel.close()
            return

        def closed() -> None:
            self._profile_panel = None

        name, level, detail = self._person_shown()
        self._profile_panel = ProfilePanel(self.person_chip.frame, name, level, detail, self._profile_options(), closed)

    def _person_shown(self) -> tuple[str, str, str]:
        return "", "", "SR Studio aberto sem usuário"

    def _profile_options(self) -> list[ProfileOption]:
        dark = self._ui_theme == "dark"
        muted = self._ui_theme_settings.notification_sound == "off"
        return [
            ProfileOption("fundos", "Modo claro" if dark else "Modo noturno", lambda: self.set_ui_theme("light" if dark else "dark")),
            ProfileOption("aviso", "Som das notificações", self._toggle_sound, "desligado" if muted else "ligado"),
            ProfileOption("ajustes", "Configurações", lambda: self.navigate("Configurações")),
        ]

    def _toggle_sound(self) -> None:
        """Liga e desliga pelo menu do nome. Religar volta ao volume que a pessoa tinha escolhido."""
        now = self._ui_theme_settings.notification_sound
        if now != "off":
            self._sound_before = now
        self.set_setting(notification_sound=getattr(self, "_sound_before", "normal") if now == "off" else "off")
        if self._active_nav == "Configurações":
            self.navigate("Configurações")  # a mesma opção está na tela
        toast = getattr(self, "toast", None)
        if toast is not None:
            toast.show(f"Som das notificações {'ligado' if now == 'off' else 'desligado'}.", "success")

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
            StudioCommand("view.editor", "Abrir o Estúdio de Encartes", "Navegação", "Ctrl+2", ("editor",), lambda: self.navigate("Encartes Studio")),
            StudioCommand("view.library", "Abrir Biblioteca", "Navegação", "Ctrl+3", ("produtos", "fotos", "modelos"), lambda: self.navigate("Biblioteca")),
            StudioCommand("view.central", "Abrir Central 5.0", "Navegação", "Ctrl+4", ("hoje", "consulta", "preco"), lambda: self.navigate("Central 5.0")),
            StudioCommand("view.home", "Abrir o Início", "Navegação", "Ctrl+1", ("resumo", "semana", "recentes"), lambda: self.navigate("Início")),
            StudioCommand("view.settings", "Abrir Configurações", "Navegação", "", ("ajustes", "impressora", "som", "avisos", "modo noturno", "escuro", "copia de seguranca", "pasta", "pdf"),
                          lambda: self.navigate("Configurações")),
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
            "<Control-Key-3>": lambda _e=None: self.navigate("Biblioteca"),
            "<Control-Key-4>": lambda _e=None: self.navigate("Central 5.0"),
        }
        for sequence, handler in bindings.items():
            self._shortcut(sequence, handler)
        # O Tk usa estas teclas para apagar o fim da linha e pôr tabulação ou linha nova no campo em que se está escrevendo.
        for kind, letters in (("Entry", "k"), ("TEntry", "k"), ("TCombobox", "k"), ("TSpinbox", "k"), ("Spinbox", "k"), ("Text", "kio")):
            for letter in letters:
                self.unbind_class(kind, f"<Control-{letter}>")

    def _shortcut(self, sequence: str, handler: Callable) -> None:
        """Um atalho do programa inteiro. Com o Caps Lock ligado a letra chega maiúscula, e para o Tk é outra tecla."""
        def pressed(event=None):
            return handler(event) if self._shortcuts_free(handler) else "break"

        self.bind_all(sequence, pressed)
        if len(sequence.rstrip(">").rsplit("-", 1)[-1]) == 1 and sequence[-2].isalpha():
            self.bind_all(f"{sequence[:-2]}{sequence[-2].upper()}>", pressed)

    def _shortcuts_free(self, handler: Callable) -> bool:
        """Com uma janela pedindo resposta, o atalho trocava a tela ou o projeto por baixo dela. Salvar só espera a importação."""
        if getattr(self, "_importing_source", False):
            return False
        try:
            front = self.grab_current()
        except KeyError:  # a lista aberta de uma caixa de escolha não é uma pergunta
            front = None
        return front is None or handler == self.save_project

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
        self._close_palette()
        self._active_nav = name
        self._paint_nav(name)
        title, subtitle = PAGE_META.get(name, (name, "SR Studio Professional"))
        self.topbar_title.configure(text=title)
        self.topbar_subtitle.configure(text=subtitle)
        self._clear()
        factories = {
            "Início": self._home,
            "Central 5.0": self._central,
            "Cartaz manual": self._manual_poster_view,
            "Verduras": self._greens_view,
            "Montador": self._builder_view,
            "Scanntech": self._scanntech_view,
            "Clube SR": self._club_view,
            "Biblioteca": self._library_view,
            "Banco de Produtos": self._products_view,
            "Planilhas": self._imports_view,
            "Modelos": self._templates_view,
            "Configurações": self._settings_view,
        }
        if name == "Biblioteca" or name not in factories:  # cada aba da Biblioteca rola sozinha
            factories.get(name, self._home)()
            return
        self._rolling(self.content, factories[name])

    def _rolling(self, place: tk.Frame, build) -> None:
        """Monta a tela em ``place``. Em janela baixa ela rola, em vez de esconder o que está embaixo."""
        whole, page = self.content, ScrollPage(place)
        page.pack(fill="both", expand=True)
        try:
            self.content = page.body
            build()
        finally:
            self.content = whole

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
            text="Do Excel ou Canva até o arquivo final, com revisão e salvamento automático.",
            bg=COLORS.surface,
            fg=COLORS.text_muted,
            font=(FONT["family"], FONT["body"]),
        ).pack(anchor="w")
        hero_actions = tk.Frame(left, bg=COLORS.surface)
        hero_actions.pack(anchor="w", pady=(18, 0))
        ttk.Button(hero_actions, text="＋  Importar campanha", style="Primary.TButton", command=self.import_source).pack(side="left")
        ttk.Button(hero_actions, text="Abrir o Estúdio", style="Ghost.TButton", command=lambda: self.navigate("Encartes Studio")).pack(side="left", padx=(8, 0))
        ttk.Button(hero_actions, text="Salvar", style="Ghost.TButton", command=self.save_project).pack(side="left", padx=(8, 0))
        self._show_unsaved_work(hero_actions)

        status = tk.Frame(hero, bg=COLORS.surface_alt, width=260)
        status.pack(side="right", fill="y", padx=(0, 16), pady=16)
        status.pack_propagate(False)
        eyebrow(status, "Planilha aberta", bg=COLORS.surface_alt).pack(anchor="w", padx=16, pady=(15, 7))
        ready = bool(audit.products) and not audit.validation_errors
        ready_tone = "success" if ready else "warning"
        ready_text = "SEM ERROS" if ready else "PRECISA DE REVISÃO" if audit.products else "NENHUMA PLANILHA"
        pill(status, ready_text, ready_tone).pack(anchor="w", padx=16)
        divider(status).pack(fill="x", padx=16, pady=12)
        tk.Label(
            status,
            text=plural(audit.products, "produto", "produtos"),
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
            ("Na fila de Promoções", len(queue(self.project, "promotion")), "⚡", "danger"),
            ("Na fila de Atacado", len(queue(self.project, "wholesale")), "▦", "purple"),
            ("Sem foto", audit.missing_images, "▧", "warning" if audit.missing_images else "success"),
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
            ("Estúdio de Encartes", "Editar páginas, produtos e layout", "▣", lambda: self.navigate("Encartes Studio"), "primary"),
            ("Cartaz manual", "Preencher um cartaz na mão, sem planilha", "precos", lambda: self.navigate("Cartaz manual"), "purple"),
            ("Central 5.0", "O que resolver hoje, consulta de preço e últimos cartazes", "◈", lambda: self.navigate("Central 5.0"), "success"),
            ("Biblioteca", "Produtos, fotos, planilhas e modelos", "▧", lambda: self.navigate("Biblioteca"), "primary"),
        )
        for row_index, (title, detail, icon, command, tone) in enumerate(quick_actions):
            tile = action_tile(actions, title=title, detail=detail, icon=icon, command=command, tone=tone)
            tile.pack(fill="x", pady=(0, 7 if row_index < len(quick_actions) - 1 else 0))

        right_column = tk.Frame(columns, bg=COLORS.bg)
        right_column.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self._recommendations(right_column)
        self._recent_projects(right_column)

    def _central(self) -> None:
        self._central_page = CentralView(self.content, self)

    def open_manual_poster(self, poster=None) -> None:
        """Abre o Cartaz manual já preenchido (a consulta de preço da Central usa isto)."""
        self._manual_start = poster
        self.navigate("Cartaz manual")

    def _manual_poster_view(self) -> None:
        start, self._manual_start = getattr(self, "_manual_start", None), None
        self._manual_desk = getattr(self, "_manual_desk", {})
        ManualPosterView(self.content, self.project, self.data_dir, toast=getattr(self, "toast", None), settings=self._ui_theme_settings, start=start,
                         desk=self._manual_desk, shelves=ShelfBook(self.costs), live=LiveShelf(self.ciss, self.costs), sender=self.club_sender, ciss=self.ciss)

    def _builder_view(self) -> None:
        self._builder_desk = getattr(self, "_builder_desk", {})
        self._builder_page = BuilderView(self.content, self.data_dir, self.promo_data, sheets=self.sheet_shelf, toast=getattr(self, "toast", None), desk=self._builder_desk,
                    on_posters=self.open_promotion_sheet, on_studio=getattr(self, "import_campaign", None), scan=self.scanntech, on_club=self.open_club_sheet)

    def _scanntech_view(self) -> None:
        self._scanntech_desk = getattr(self, "_scanntech_desk", {})
        ScanView(self.content, self.data_dir, self.scanntech, toast=getattr(self, "toast", None), settings=self._ui_theme_settings, desk=self._scanntech_desk, on_edit=self.open_manual_poster)

    def _club_view(self) -> None:
        self._club_desk = getattr(self, "_club_desk", {})
        ClubListView(self.content, self.promo_data, self.club_sender, desk=self._club_desk, toast=getattr(self, "toast", None))

    def open_phone_list(self) -> None:
        """O Montador já na lista que chegou do celular, vindo da Central."""
        from srstudio.posters.promo_list import ListShelf

        self._builder_desk = getattr(self, "_builder_desk", {})
        if (made := next((made for made in ListShelf(self.data_dir / "listas").all() if made.phone), None)) is not None:
            now = self._builder_desk.get("list")
            self._builder_desk["list"] = now if now is not None and now.id == made.id else made
        self.navigate("Montador")

    def open_promotion_sheet(self, path: Path) -> None:
        """A planilha que o Montador salvou, já aberta em Promoções."""
        from srstudio.posters.core import PosterKind

        self.navigate("Promoções")
        self._read_poster_source(PosterKind.PROMOTION, Path(path))

    def open_club_sheet(self, path: Path) -> None:
        """A planilha que o Montador salvou, já aberta em Mandar para o Clube. Quem manda é a pessoa, lá."""
        self._club_desk = getattr(self, "_club_desk", {})
        if (made := self._club_desk.get("list")) is not None and made.busy:
            messagebox.showinfo("Mandar para o Clube", "A lista anterior ainda está sendo conferida ou mandada. Espere terminar e tente de novo.", parent=self)
            return
        self._club_desk["sheet"] = str(path)  # a aba abre a planilha quando fica pronta
        self.navigate("Clube SR")

    def open_prices(self, side: str) -> None:
        """Verduras ou Loja toda, vindo da Central."""
        self._greens_desk = getattr(self, "_greens_desk", {})
        self._greens_desk["side"] = "store" if side == "store" else "greens"
        self.navigate("Verduras")

    def refresh_central(self) -> None:
        page = getattr(self, "_central_page", None)
        if page is not None and page.winfo_exists():
            page.refresh()

    def _greens_view(self) -> None:
        self._greens_desk = getattr(self, "_greens_desk", {})
        self._greens_page = GreensView(self.content, self.data_dir, ShelfBook(self.costs), toast=getattr(self, "toast", None), settings=self._ui_theme_settings, desk=self._greens_desk,
                   live=LiveShelf(self.ciss, self.costs), store=(self.store_shelf, LiveStore(self.ciss, self.costs)))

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
        self._rolling(body, {"Produtos": self._products_view, "Planilhas": self._imports_view, "Modelos": self._templates_view}[tab])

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
            price = f"R$ {reais(product.price)}" if product.price is not None else "—"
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
        page_header(root, "Configurações", "Cada opção vale na hora, sem reiniciar o SR Studio.").pack(fill="x", pady=(0, 14))
        columns = tk.Frame(root, bg=COLORS.bg)
        columns.pack(fill="both", expand=True)
        sides = []
        for column in range(2):
            columns.columnconfigure(column, weight=1, uniform="ajustes")
            side = tk.Frame(columns, bg=COLORS.bg)
            side.grid(row=0, column=column, sticky="new", padx=(0, 7) if column == 0 else (7, 0))
            sides.append(side)
        settings_view.look_and_notices(self, settings_view.section(sides[0], "Aparência e avisos"))
        settings_view.about(settings_view.section(sides[0], "Sobre"))
        body = settings_view.section(sides[1], "Impressão e cartazes")
        self._printer_setting(body)
        settings_view.posters(self, body)
        settings_view.files(self, settings_view.section(sides[1], "Arquivos"))
        settings_view.safety(self, settings_view.section(sides[0], "Cópia de segurança"))

    # ---- Preferências --------------------------------------------------------
    @staticmethod
    def shown_page(name: str) -> str:
        return shell.shown_name(name)

    def set_setting(self, **changes) -> None:
        """Guarda e aplica na hora."""
        self._ui_theme_settings = self._ui_theme_store.update(**changes)
        self.apply_settings()

    def keep_sheet(self, source: Path, kind: str, products: list) -> None:
        """Guarda a planilha importada na estante, fora da janela. Falhar aqui não atrapalha a importação."""
        titles, validity = describe(products)
        run_background(self, lambda: self.sheet_shelf.keep(source, kind=kind, titles=titles, validity=validity, products=len(products)),
                       lambda _sheet: None, lambda _error: None, name="sr-guardar-planilha")

    def run_backup(self, ended: Callable[[], object] | None = None, *, quiet: bool = False) -> bool:
        """Copia agora, fora da janela; ``False`` se não começou. ``quiet``: a cópia do dia só avisa quando algo deu errado."""
        folder = self._ui_theme_settings.backup_folder
        if not folder or self._backing_up:
            if folder and not quiet:
                self.toast.show("A cópia já está sendo feita.", "info", 3000)
            return False
        self._backing_up = True

        def finish() -> None:
            self._backing_up = False
            if ended is not None:
                ended()

        def done(report) -> None:
            self.set_setting(backup_last=f"{date.today():%Y-%m-%d}")
            if report.skipped:
                self.toast.show(f"Cópia feita, mas {len(report.skipped)} arquivo(s) em uso ficaram de fora. Tente de novo mais tarde.", "warning", 6000)
            elif not quiet:
                self.toast.show(f"Cópia de segurança pronta: {report.files} arquivos de dados e {report.photos} foto(s) nova(s).", "success", 5000)
            finish()

        def failed(error: Exception) -> None:
            # A tentativa é de hora em hora; o aviso, uma vez por dia (o pendrive pode voltar mais tarde).
            if not quiet or self._backup_warned != date.today():
                self.toast.show(f"A cópia de segurança não foi feita. {explain('SR Studio', error)}", "warning", 8000)
            self._backup_warned = date.today()
            finish()

        run_background(self, lambda: backup.make(folder), done, failed, name="sr-copia")
        return True

    def _daily_backup(self) -> None:
        """Confere de hora em hora: o programa costuma ficar aberto de um dia para o outro."""
        self.after(3600000, self._daily_backup)
        settings = self._ui_theme_store.load()
        if backup.due(settings.backup_folder, settings.backup_last):
            self.run_backup(quiet=True)

    def apply_settings(self) -> None:
        settings = self._ui_theme_settings
        self.session.interval = max(10.0, float(settings.autosave_every))
        toast = getattr(self, "toast", None)
        if toast is not None:
            toast.stay = settings_view.STAY.get(settings.notification_time, 1.0)
            if toast.sounder is None:
                toast.sounder = Sounder(self.data_dir / "sons")
            toast.sounder.level = settings.notification_sound

    def start_page(self) -> str:
        """A tela escolhida em Configurações, se a pessoa que entrou puder abrir."""
        name = self._ui_theme_settings.start_page
        return name if name in settings_view.START_PAGES and self._may_open(name) else "Início"

    def _may_open(self, _name: str) -> bool:
        return True

    def _printer_setting(self, body) -> None:
        """Impressora principal: para onde vão os botões "Imprimir" (Beta 1.14)."""
        from srstudio.posters import printing

        row = tk.Frame(body, bg=COLORS.surface)
        row.pack(fill="x", padx=16, pady=11)
        text = tk.Frame(row, bg=COLORS.surface)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text="Impressora principal", bg=COLORS.surface, fg=COLORS.text,
                 font=(FONT["family"], FONT["body"], "bold")).pack(anchor="w")
        tk.Label(text, text="Usada nos botões Imprimir. Em Promoções e no Cartaz manual, cada folha pode ter a sua, em Bandejas...", bg=COLORS.surface, wraplength=230, justify="left",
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
        ttk.Button(
            row, text="Configurar", style="Secondary.TButton",
            command=lambda: self._printer_preferences(choice.get(), windows_default),
        ).pack(side="right", padx=(8, 0))
        box = ttk.Combobox(row, textvariable=choice, values=[windows_default, *installed], state="readonly", width=30)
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
            self.toast.show(explain("SR Studio", exc), "danger", 6000)
            return
        if changed is not None:
            printing.save_choice(self.data_dir, changed)
            self.toast.show("Configuração da impressora guardada para o botão Imprimir.", "success", 3600)

    def open_palette(self, _event=None) -> str:
        """A busca leva também aos projetos recentes. Apertar de novo não abre uma segunda janela por cima."""
        self._close_palette()
        everything = CommandRegistry()
        everything.extend(self.commands.all())
        for item in self.recent.load()[:8]:
            name = item.name if item.name != UNNAMED else Path(item.path).stem
            everything.register(StudioCommand(f"recent:{item.path}", f"Abrir o projeto {name}", "Projeto recente", "", (Path(item.path).stem,),
                                              lambda path=item.path: self._open_project_path(Path(path))))
        self._palette = CommandPalette(self, everything)
        return "break"

    def _close_palette(self, _event=None) -> None:
        palette, self._palette = getattr(self, "_palette", None), None
        if palette is not None and palette.winfo_exists():
            palette.destroy()

    def _may_leave_project(self, title: str, question: str) -> bool:
        """Antes de trocar o projeto da tela: avisa do que não foi salvo e deixa uma cópia automática dele."""
        if not self.session.refresh_dirty():
            return True
        if not messagebox.askyesno(title, f"Existem alterações não salvas. {question}"):
            return False
        try:
            self.session.autosave(force=True)
        except OSError:
            note_error("Salvamento automático")
        return True

    def new_project(self, _event=None) -> str:
        if not self._may_leave_project("Novo projeto", "Criar outro projeto?"):
            return "break"
        self._attach_project(StudioProject(name=UNNAMED))
        self._refresh_dirty()  # o selo dizia "Alterado" por até 12 segundos em um projeto novo
        self.navigate("Início")
        return "break"

    def open_project(self, _event=None) -> str:
        path = filedialog.askopenfilename(filetypes=[("Projeto SR", "*.srproject *.srpack"), ("Todos", "*.*")])
        if not path:
            return "break"
        self._open_project_path(Path(path))
        return "break"

    def _open_project_path(self, source: Path) -> None:
        if not self._may_leave_project("Abrir projeto", "Abrir outro projeto mesmo assim?"):
            return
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
            self._refresh_dirty()
            self.navigate("Início")
        except Exception as exc:
            messagebox.showerror("Abrir projeto", f"Não foi possível abrir.\n\n{explain('SR Studio', exc)}")

    def _ask_project_file(self) -> str:
        """Onde guardar um projeto que ainda não tem arquivo; o nome do projeto já vem escrito."""
        from srstudio.core.filenames import with_extension
        unnamed = str(self.project.name or "") in ("", UNNAMED)
        words = self.project.name
        if unnamed:  # sem nome ainda: o enunciado e a validade da planilha
            titles, validity = describe(self.project.products)
            words = " ".join(text for text in (next(filter(None, titles), ""), validity.replace("/", "-")) if text)
        name = "".join(" " if char in '<>:"/\\|?*' else char for char in str(words or "")).strip(" .")[:80]
        path = filedialog.asksaveasfilename(parent=self, initialfile=name, defaultextension=".srproject", filetypes=[("Projeto SR", "*.srproject")])
        if not path:
            return ""
        chosen = with_extension(path, ".srproject")
        if unnamed:  # todos apareciam como "Novo Projeto SR" nos recentes
            self.project.name = chosen.stem
        self.after_idle(lambda: self.navigate("Início") if self._active_nav == "Início" else None)  # o arquivo novo entra nos recentes da tela
        return str(chosen)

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
        except Exception as exc:
            messagebox.showerror("Salvar projeto", f"Não foi possível salvar.\n\n{explain('SR Studio', exc)}")
        return "break"

    def create_portable_package(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".srpack", filetypes=[("Pacote SR", "*.srpack")])
        if path:
            try:
                result = self.package.create(self.project, path)
                messagebox.showinfo("Pacote criado", str(result))
            except Exception as exc:
                messagebox.showerror("Pacote portátil", explain("SR Studio", exc))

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
            messagebox.showerror("Importação", f"Falha na importação.\n\n{explain('SR Studio', exc)}")
        return "break"

    def _offer_recovery(self) -> None:
        candidates = self.store.recovery_candidates()
        if self.crash_guard.should_offer_safe_mode() and candidates:
            if messagebox.askyesno(
                "Recuperação do SR Studio",
                "A execução anterior terminou inesperadamente. Abrir o último salvamento automático?",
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
                self.sidebar_status.configure(text="Salvo automaticamente")
            elif self.sidebar_status.cget("text").startswith(("Salv", "⚠")):
                self.sidebar_status.configure(text="Salvamento automático")  # não apaga o estado do Banco SR
            self._show_dirty(self.session.state.dirty)
        except Exception:
            self.sidebar_status.configure(text="⚠ Salvamento automático falhou")
        finally:
            self.after(12000, self._maintenance_tick)
        self.morning.tick()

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
        if toast is not None and path is not None and not getattr(self, "_telling_error", False):  # o próprio aviso redesenha a tela: um erro ali não pode chamar outro aviso
            self._telling_error = True
            try:
                toast.show(_failure_text(exc), "danger", 5200)
            except tk.TclError:
                pass
            finally:
                self._telling_error = False

    def _recommendations(self, parent: tk.Widget) -> None:
        panel = card(parent)
        panel.pack(fill="x", pady=(0, 12))
        self._panel_title(panel, "Recomendações", "O que falta na planilha aberta.", icon="✦")
        # Só o que vale para a planilha: as páginas são do Estúdio, que tem a conferência dele.
        suggestions = [item for item in self.suggestions.suggest(self.project) if item.id in {"missing-images", "errors"}]
        if not suggestions:
            self._empty_table(panel, "Tudo certo por enquanto", "Nada para corrigir na planilha aberta.")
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
        """Procurar os arquivos é fora da janela: com o pendrive ou a rede desligada, o Windows demora a responder."""
        panel = card(parent)
        panel.pack(fill="both", expand=True)
        self._panel_title(panel, "Projetos recentes", "Continue de onde parou.")

        def show(items) -> None:
            self._show_recent(panel, items[:4])
            self._queue_ui_theme_refresh()

        run_background(panel, self.recent.remove_missing, show, name="sr-recentes")

    def _show_recent(self, panel: tk.Widget, items: list) -> None:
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
                text=item.name if item.name != UNNAMED else Path(item.path).stem,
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

    def _show_unsaved_work(self, place: tk.Widget) -> None:
        """Fechou sem salvar? O último trabalho fica a um clique. A procura é fora da janela."""
        copies, packages, current = self.store.recovery_candidates(), self.data_dir / "graphics2-bridge", self.project.id

        def show(found) -> None:
            if found is None:
                return
            days = (datetime.now().date() - found.when.date()).days
            day = {0: "de hoje", 1: "de ontem"}.get(days, f"de {found.when:%d/%m}")
            count = plural(found.products, "produto", "produtos") if found.products else "encarte"
            ttk.Button(place, text=f"Continuar o trabalho {day}, {found.when:%H:%M}", style="Secondary.TButton",
                       command=lambda: self._continue_unsaved(found)).pack(side="left", padx=(20, 0))
            tk.Label(place, text=f"{count}, não foi salvo", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"])).pack(side="left", padx=(8, 0))
            self._queue_ui_theme_refresh()

        run_background(place, lambda: last_unsaved(copies, [item.path for item in self.recent.remove_missing()], packages, current=current), show, lambda _error: None, name="sr-nao-salvo")

    def _continue_unsaved(self, found) -> None:
        if not self._may_leave_project("Continuar o que não foi salvo", "Abrir o trabalho anterior mesmo assim?"):
            return
        try:
            project = self.store.load(found.path)
        except Exception as exc:
            messagebox.showerror("Continuar o que não foi salvo", f"Não foi possível abrir.\n\n{explain('SR Studio', exc)}")
            return
        self._attach_project(project)
        self.session.state.project_path = found.saved_as
        self.session.mark_unsaved()
        self._refresh_dirty()
        self.navigate("Início")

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
