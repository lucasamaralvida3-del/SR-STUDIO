from __future__ import annotations

import copy
import os
from datetime import date
from pathlib import Path
import sqlite3
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import srstudio.app.advanced_posters as advanced
import srstudio.app.cartazes_productivity as cartazes_productivity
import srstudio.app.responsive_posters as responsive
from srstudio import access
from srstudio import __version__, __version_name__
from srstudio.app.access_view import LogWindow, PinWindow, UsersWindow, _relay
from srstudio.app.login_view import LoginScreen
from srstudio.app.background import run_background
from srstudio.diagnostics import database_care
from srstudio.diagnostics.backup import restore_pending
from srstudio.diagnostics.cache_care import prune_opened, prune_posters, prune_reports
from srstudio.diagnostics.day_panel import plural, queue as queue_products
from srstudio.diagnostics.error_log import explain, note_error
from srstudio.app.cloud_image_bank_view import CloudImageBankView
from srstudio.app.commands import StudioCommand
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT
from srstudio.app.studio_gallery_view import StudioGalleryView
from srstudio.app.graphics2_merge_dialog import ask_graphics2_merge_resolutions
from srstudio.app.layout_corpus_view import LayoutCorpusView
from srstudio.app.look import icon_photo
from srstudio.app.menu_guard import after_menu
from srstudio.app.mobile_requests_view import MobileRequestsWindow
from srstudio.app import self_check
from srstudio.app.professional import _show_splash
from srstudio.app.profile_view import ProfileOption
from srstudio.app.tutorial_view import SeenTutorial, Tutorial, steps_for
from srstudio.app.window import show_maximized
from srstudio.graphics2.full_studio_bridge import (
    any_studio_open,
    focus_host_window,
    host_window_visible,
    is_host_running,
    launch_graphics_source,
    launch_studio_project,
    remember_window,
    remembered_window,
    studio_window_open,
)
from srstudio.graphics2.saved_merge import analyze_saved_session_merge, resolve_saved_session_merge
from srstudio.graphics2.studio_bridge import offers_mark, sync_saved_session_to_project
from srstudio.images.cloud_sync import ImageBankCloudSync
from srstudio.mobile.catalog import retain_other_campaigns
from srstudio.mobile.cloud import CloudSync, pc_name
from srstudio.mobile.jobs import JobWorker
from srstudio.mobile.lists import PhoneLists
from srstudio.mobile.receiver import RequestReceiver
from srstudio.mobile.requests import RequestStore
from srstudio.posters import PosterKind
from srstudio.posters.validity import validity_end
from srstudio.posters.report_freshness import WholesaleReportStatus, wholesale_report_status



IMAGE_BANK_RETRY = 30 * 60000  # sem internet na abertura, o banco de fotos tenta de novo a cada meia hora
PAGE_PERMISSIONS = {"Promoções": "posters", "Montador": "prices", "Atacado": "posters", "Cartaz manual": "posters", "Verduras": "posters", "Scanntech": "posters", "Clube SR": "prices", "Encartes Studio": "flyers_make"}


def _login_skipped() -> bool:
    """Só para testes e ferramentas rodando do código-fonte: o programa instalado sempre pede login."""
    return bool(os.environ.get("SR_STUDIO_SKIP_LOGIN")) and not getattr(sys, "frozen", False)


class SRStudioTurboPosters(responsive.SRStudioResponsivePosters):
    """Official SR Studio shell with Studio de Encartes G2 as the only editor route."""

    def __init__(self) -> None:
        self._mobile_receiver = None
        self._mobile_window = None
        self._known_requests: set[str] | None = None
        self._mobile_cloud = None
        self._mobile_catalog_after = None
        self._mobile_legacy_report = (None, "")
        self._g2_opening = False
        self._g2_open: dict[str, tuple[int, str]] = {}
        self._door = access.Door()
        self._seen_tutorial = SeenTutorial(self._door)  # antes do login: quem entra passa a ser conhecido neste PC
        SeenTutorial(self._door, key="studio")  # o do Estúdio segue a mesma regra, e o Estúdio só abre depois do login
        self._tutorial = self._pin_window = None
        self._sign_in = None
        access.use(None)
        restored, healed = restore_pending(), database_care.heal()  # antes de qualquer arquivo ser aberto
        super().__init__()
        if restored:
            self.after(4000, lambda: self.toast.show(restored, "warning" if restored.startswith("A cópia não") else "success", 9000))
        if healed:
            self.after(1500, lambda: messagebox.showwarning("Arquivo estragado", healed, parent=self))
        directory = self.data_dir / "android-requests"
        if (directory / "cloud.json").exists():
            try:
                self._init_mobile(directory)
                if self._mobile_cloud.settings.get("enabled"):
                    self._mobile_cloud.start()
            except (OSError, sqlite3.Error, ValueError) as exc:
                self.after_idle(lambda message=str(exc): messagebox.showerror("Fila HTTPS", message, parent=self))
        self._image_bank_sync_active = False
        self._image_bank_cloud = ImageBankCloudSync(
            self.image_library,
            self.data_dir / "image-bank-cloud",
        )
        self.after(900, self._start_image_bank_cloud_sync)
        self.after(200, self._ask_who)
        self.after(15000, self._refresh_beta_access)
        self.after(60000, self._prune_poster_cache)
        self.after(120000, self._daily_backup)

    # ---- Quem está usando ------------------------------------------------------
    def _refresh_beta_access(self) -> None:
        """Deixa o SR_Studio_Beta.exe (a tela de atualização) na versão nova, sem a pessoa baixar de novo."""
        if os.name != "nt" or not getattr(sys, "frozen", False):
            return
        from srstudio.updater.beta_access import keep_current

        def done(replaced) -> None:
            if replaced:
                self.toast.show("Tela de atualização nova instalada: ela aparece na próxima vez que você abrir o SR Studio.", "success", 6000)

        run_background(self, keep_current, done, lambda _error: None, name="sr-beta-access")

    def _opening_done(self) -> bool:
        """Fim da abertura: se ninguém entrou ainda, a tela de login vem antes do programa."""
        if access.current() is not None or _login_skipped():
            return False
        self._ask_who()
        return True

    def _ask_who(self) -> None:
        """O SR Studio pede usuário e PIN toda vez que abre: nada é usado antes de alguém entrar."""
        opening = getattr(self, "_sr_opening", None)
        if opening is not None and not opening.closed:  # a tela de login vem depois da abertura
            return
        self._paint_person()
        if access.current() is not None or self._sign_in is not None or _login_skipped():
            return
        if self._mobile_cloud is None:
            try:
                self._init_mobile(self.data_dir / "android-requests")
            except (OSError, sqlite3.Error, ValueError):
                pass

        def entered(person: access.Person) -> None:
            self._sign_in = None
            access.use(person)
            self._paint_person()
            show_maximized(self)
            self.navigate(self.start_page())
            self.toast.book.use(person.username or person.display_name)
            if self._seen_tutorial.pending(person.username):  # o tutorial já dá as boas-vindas
                self.after(900, self._first_steps)
            else:
                self.toast.welcome(person.display_name)

        def left() -> None:
            self._sign_in = None
            self._close()

        def ask(data):
            relay, instance = _relay(self._mobile_cloud)
            return relay.call("POST", "login", {**data, "pc": pc_name()}, instance, explain=True)

        def connected() -> bool:
            cloud = self._mobile_cloud
            return cloud is not None and bool(cloud.settings.get("connection")) and bool(cloud.settings.get("instance"))

        def connect(code: str) -> None:
            if self._mobile_cloud is None:
                self._init_mobile(self.data_dir / "android-requests")
            self._mobile_cloud.relink(code)

        self.withdraw()  # só a tela de login aparece
        self._sign_in = LoginScreen(self, self._door, ask, entered, closed=left, connected=connected, connect=connect,
                                    version=__version_name__ or f"v{__version__}", first_use=lambda person, pin: self._change_pin(pin))

    def _change_pin(self, typed: str = "") -> None:
        """A própria pessoa troca a senha. ``typed``: acabou de entrar com a senha que recebeu."""
        person = access.current()
        if person is None or not self._ready_cloud("Sua senha"):
            return

        def ask(data):
            relay, instance = _relay(self._mobile_cloud)
            return relay.call("POST", "pin", data, instance, explain=True)

        self._pin_window = PinWindow(self, self._door, person, ask, typed=typed,
                                     done=lambda _pin: self.toast.show("Senha trocada. No celular, entre de novo com a senha nova.", "success", 6000))
        self._apply_ui_theme()

    # ---- Tutorial --------------------------------------------------------------
    def _first_steps(self) -> None:
        """Primeira vez da pessoa neste PC: o tutorial vem depois da pergunta da senha."""
        person = access.current()
        if person is None or not self._seen_tutorial.pending(person.username):
            return
        if self._pin_window is not None and self._pin_window.winfo_exists() or self._g2_opening or self.state() in ("iconic", "withdrawn"):
            self.after(400, self._first_steps)
            return
        self._show_tutorial()

    def _show_tutorial(self) -> None:
        if self._tutorial is not None and not self._tutorial.closed:
            return
        person = access.current()

        def done() -> None:
            if person is not None:
                self._seen_tutorial.done(person.username)

        self._tutorial = Tutorial(self, steps_for(self._may_open, person.display_name if person else ""), self._tutorial_target, done)

    def _tutorial_target(self, name: str) -> tk.Misc | None:
        return {"@celular": self._mobile_button, "@perfil": self.person_chip.frame}.get(name) or self.nav_buttons.get(name)

    def _paint_person(self) -> None:
        person = access.current()
        self.person_chip.show(person.display_name if person else "")

    def _person_shown(self) -> tuple[str, str, str]:
        person = access.current()
        if person is None:
            return super()._person_shown()
        return person.display_name, person.level, access.LEVELS.get(person.role, ("", ""))[1]

    def _profile_options(self) -> list[ProfileOption]:
        """Cada pessoa vê só o que a conta dela pode abrir."""
        options = super()._profile_options()
        if access.can("log"):
            options.append(ProfileOption("paginas", "Registro do que foi feito", self._open_log))
        if access.can("users"):
            options.append(ProfileOption("usuarios", "Gerenciar usuários", self._open_users))
        if access.current() is not None:
            options.append(ProfileOption("conferir", "Trocar minha senha", self._change_pin))
        options.append(ProfileOption("varinha", "Ver o tutorial", lambda: self.after(200, self._show_tutorial)))
        options.append(ProfileOption("inicio", "Trocar de usuário", self._switch_person))
        return options

    def _may_open(self, name: str) -> bool:
        needed = PAGE_PERMISSIONS.get(name)
        return needed is None or access.can(needed)

    def _shortcuts_free(self, handler) -> bool:
        """Na tela de login os atalhos abriam projeto e busca antes do PIN."""
        return (access.current() is not None or _login_skipped()) and super()._shortcuts_free(handler)

    def _switch_person(self) -> None:
        if any(is_host_running(pid) for pid, _mark in self._g2_open.values()) or any_studio_open(self.data_dir):
            messagebox.showinfo("Trocar de usuário", "Feche o estúdio de encartes antes: ele continua aberto com a conta de agora.", parent=self)
            return
        access.use(None)
        self.bell.close()
        self.toast.book.leave()
        self._ask_who()

    def _allowed(self, permission: str) -> bool:
        if access.can(permission):
            return True
        self.toast.show(access.refusal(permission), "warning", 5200)
        return False

    def _open_log(self) -> None:
        if self._allowed("log") and self._ready_cloud("Registro"):
            LogWindow(self, self._mobile_cloud)
            self._apply_ui_theme()

    def _ready_cloud(self, title: str) -> bool:
        if self._mobile_cloud is None:
            try:
                self._init_mobile(self.data_dir / "android-requests")
            except (OSError, sqlite3.Error, ValueError) as exc:
                messagebox.showerror(title, explain("SR Studio", exc), parent=self)
                return False
        return True

    def _register_commands(self) -> None:
        super()._register_commands()
        self.commands.register(StudioCommand("mobile.requests", "Ver os pedidos do celular", "Navegação", "", ("solicitacoes", "android", "aplicativo", "aprovar"), self._open_mobile_requests))

    def _build_topbar(self) -> None:
        super()._build_topbar()
        self._mobile_button = ttk.Button(
            self.dirty_label.master, text="Solicitações Android", image=icon_photo(self, "celular", "#7C3AED", 18) or "", compound="left", command=self._open_mobile_requests,
        )
        self._mobile_button.pack(side="left", before=self.dirty_label, padx=(0, 8))

    def _open_users(self) -> None:
        if not self._allowed("users") or not self._ready_cloud("Contas e acesso"):
            return
        window = UsersWindow(self, self._mobile_cloud, self._door, on_door=self._paint_person)
        self._apply_ui_theme()
        window.lift()

    def _open_mobile_requests(self) -> None:
        if not self._allowed("posters"):
            return
        if self._mobile_window is None:
            directory = self.data_dir / "android-requests"
            if self._mobile_receiver is None:
                try:
                    self._init_mobile(directory)
                except (OSError, sqlite3.Error, ValueError) as exc:
                    messagebox.showerror("Solicitações Android", str(exc), parent=self)
                    return
            self._mobile_window = MobileRequestsWindow(
                self, self._mobile_receiver, directory / "pdf", self._mobile_cloud,
                report_status=self._mobile_wholesale_status,
                import_report=self._import_mobile_wholesale_report,
            )
            self._apply_ui_theme()
            self._mobile_window.protocol("WM_DELETE_WINDOW", self._mobile_window.withdraw)
        self._mobile_window.deiconify()
        self._mobile_window.lift()

    def _mobile_wholesale_status(self) -> WholesaleReportStatus:
        metadata = self.project.settings.get("wholesale_import_metadata") or {}
        legacy = ""
        if metadata and not metadata.get("imported_at"):
            report_id = (self.project.settings.get("atacado_history_summary") or {}).get("report_id")
            if report_id != self._mobile_legacy_report[0]:
                try:
                    legacy = self.wholesale_history.report_imported_at(report_id)
                except sqlite3.Error:
                    pass
                self._mobile_legacy_report = (report_id, legacy)
            legacy = self._mobile_legacy_report[1]
        return wholesale_report_status(metadata, legacy)

    def _import_mobile_wholesale_report(self) -> None:
        self._import_poster_source(PosterKind.WHOLESALE, report_only=True, parent=self._mobile_window)

    def _init_mobile(self, directory: Path) -> None:
        receiver = RequestReceiver(RequestStore(directory / "requests.sqlite3"))
        self._mobile_cloud = CloudSync(directory / "cloud.json", receiver.store, receiver.catalog)
        from srstudio.graphics2.mobile_job import options
        self.phone_lists = PhoneLists(self.data_dir, self.promo_data, self.costs, self.sheet_shelf)
        self._mobile_cloud.jobs = JobWorker(options=options, local=self.phone_lists)
        self.after(3000, self._watch_mobile_jobs)
        self._mobile_receiver = receiver
        self._refresh_mobile_catalog()

    def _prune_poster_cache(self) -> None:
        """Cartazes prontos de ofertas antigas ocupavam o disco para sempre."""
        def tidy() -> None:
            from srstudio.graphics2.autosave import prune_idle
            from srstudio.graphics2.picked_photos import prune as prune_photos
            for job in (prune_posters, lambda: prune_opened(self.data_dir), self.store.prune_autosaves, prune_photos, lambda: prune_idle(packages=self.data_dir / "graphics2-bridge"),
                        lambda: prune_reports(self.data_dir / "auditoria-cartazes"), database_care.keep_copies):
                try:
                    job()
                except OSError:  # uma pasta em uso não impede as outras
                    note_error("Limpeza de cópias antigas")

        run_background(self, tidy, lambda _done: None, lambda _error: None, name="sr-limpar-cache")
        if os.name == "nt" and getattr(sys, "frozen", False):
            from srstudio.updater.old_versions import prune_versions

            def done(result) -> None:
                if result[1] > 100 * 1048576:
                    self.toast.show(f"Espaço liberado: {result[1] / 1073741824:.1f} GB de versões antigas do SR Studio.".replace(".", ",", 1), "success", 6000)
            run_background(self, prune_versions, done, lambda _error: None, name="sr-versoes-antigas")

    def _watch_mobile_jobs(self) -> None:
        """Mostra o que o celular pediu e este PC fez."""
        self.after(3000, self._watch_mobile_jobs)  # marcado antes: um aviso com erro não pode parar os próximos
        self._announce_requests()
        self._take_phone_lists()
        worker = self._mobile_cloud.jobs
        while worker.finished:
            job, answer = worker.finished.popleft()
            if self.phone_lists.handles(job):
                continue  # a lista já avisou, em _take_phone_lists
            what = "Encarte" if job.get("kind") == "flyer" else "Foto"
            who = job.get("display_name") or "Celular"
            self.toast.show(f"{what} pedido por {who}: {job.get('title')}. {answer.get('message') or ''}", "success" if answer.get("ok") else "warning", 8000)

    def _take_phone_lists(self) -> None:
        """O que chegou do celular para o Montador e para Loja toda (Beta 2.0)."""
        from srstudio.products.store_prices import StoreBook

        def pick(codes: list[str]) -> None:
            # Com Loja toda aberta, vale o caderno da tela: outro caderno não apareceria nela e seria apagado na próxima gravação.
            page = getattr(self, "_greens_page", None)
            picker = page.picker if page is not None and page.winfo_exists() and isinstance(page.picker.book, StoreBook) else None
            book = picker.book if picker is not None else StoreBook(self.data_dir / "precos-da-loja.json")
            book.start(self.store_shelf)
            for code in codes:
                book.pick(code, True)
            if picker is not None and not picker.busy:
                picker.reload()
        desk = getattr(self, "_builder_desk", {})
        told = self.phone_lists.take(desk.get("list"), pick)
        page = getattr(self, "_builder_page", None)
        if told and page is not None and page.winfo_exists():
            page.phone_changed([made for _text, made in told if made is not None])
        for text, made in told:
            self.toast.show(text + (" Está no Montador." if made is not None else ""), "info", 15000, title="DO CELULAR", sound="request")
        if told:
            self.refresh_central()  # o aviso também fica na Central até alguém abrir a lista

    def _announce_requests(self) -> None:
        """Pedido de cartaz novo do celular: aviso com som, uma vez por pedido."""
        if access.current() is None and not _login_skipped():
            return  # ninguém entrou: o aviso espera a pessoa
        try:
            waiting = self._mobile_receiver.store.waiting()
        except (sqlite3.Error, ValueError):
            return
        known, self._known_requests = self._known_requests, {request_id for request_id, _name, _who in waiting}
        fresh = [item for item in waiting if known is None or item[0] not in known]
        if not fresh:
            return
        if len(fresh) == 1:
            _id, name, who = fresh[0]
            text = f"{who or 'O celular'} pediu um cartaz: {name}."
        else:
            text = f"{len(fresh)} pedidos de cartaz do celular aguardando aprovação."
        self.toast.show(text, "info", 7000, title="PEDIDO DO CELULAR", sound="request")

    def _attach_project(self, project) -> None:
        if self._import_active:
            self._import_generation += 1
            self._import_active = False
        super()._attach_project(project)
        if self._mobile_receiver is not None:
            self._refresh_mobile_catalog()

    def _apply_import_result(self, kind: PosterKind, source: Path, imported, *, parent=None) -> None:
        if kind == PosterKind.PROMOTION and imported.products and not imported.errors:
            retain_other_campaigns(self.project, imported.products)
        super()._apply_import_result(kind, source, imported, parent=parent)
        if kind == PosterKind.PROMOTION and imported.products and not imported.errors and self.ciss.ready():
            self.check_offers(quiet=True)

    def _mark_changed(self) -> None:
        super()._mark_changed()
        if self._mobile_receiver is not None and self._mobile_catalog_after is None:
            self._mobile_catalog_after = self.after_idle(self._refresh_mobile_catalog)

    def _refresh_mobile_catalog(self) -> None:
        if self._mobile_catalog_after is not None:
            self.after_cancel(self._mobile_catalog_after)
            self._mobile_catalog_after = None
        self._mobile_receiver.catalog.refresh(self.project)
        if self._mobile_cloud is not None:
            today = date.today()
            self.phone_lists.ended = tuple(product.name for product in queue_products(self.project, "promotion") if (last := validity_end(product.validity)) is not None and last < today)
        if self._mobile_cloud is not None:
            self._mobile_cloud.refresh()

    def _close(self) -> None:
        if self._mobile_cloud is not None:
            self._mobile_cloud.stop(persist=False)
        if self._mobile_receiver is not None:
            self._mobile_receiver.stop()
        super()._close()

    def _start_image_bank_cloud_sync(self) -> None:
        if self._image_bank_sync_active:
            return
        self._image_bank_sync_active = True
        if hasattr(self, "sidebar_status"):
            self.sidebar_status.configure(text="Banco SR · verificando...")

        run_background(self, self._image_bank_cloud.sync, self._finish_image_bank_cloud_sync, name="sr-image-bank-cloud-sync")

    def _finish_image_bank_cloud_sync(self, result) -> None:
        self._image_bank_sync_active = False
        if result.state in ("offline", "partial"):
            self.after(IMAGE_BANK_RETRY, self._start_image_bank_cloud_sync)
        if hasattr(self, "sidebar_status"):
            if result.state == "offline":
                self.sidebar_status.configure(text="Banco SR offline · cache local")
            elif result.state == "partial":
                self.sidebar_status.configure(text="Banco SR incompleto · tentarei depois")
            else:
                self.sidebar_status.configure(
                    text=f"Banco SR v{result.remote_version or result.local_version} · {result.total} imagens"
                )
        if result.downloaded:
            self.toast.show(
                f"Banco de Imagens atualizado · {result.downloaded} nova(s) imagem(ns).",
                "success",
                4200,
            )

    def navigate(self, name: str) -> None:
        if after_menu(self, lambda: self.navigate(name)):
            return
        needed = PAGE_PERMISSIONS.get(name)
        if needed and not self._allowed(needed):
            return
        if name not in ("Promoções", "Atacado"):
            self._active_poster_view = None
        # The official product has one Encartes destination. Intercept it before
        # inherited Tk editor factories can instantiate any historical editor.
        if name == "Encartes Studio":
            self._set_active_navigation(name)
            self._clear()
            if "tk" in self.__dict__:
                self._studio_page()
            self._show_graphics2_studio_entrypoint()
            return

        super().navigate(name)

    def _library_tab_content(self, body: tk.Frame, tab: str) -> None:
        if tab == "Imagens":
            self._images_content(body, group=self.__dict__.pop("_images_group", ""))
            return
        if tab != "Modelos":
            super()._library_tab_content(body, tab)
            return
        LayoutCorpusView(
            body,
            self.project,
            self.layout_corpus,
            self.templates,
            on_changed=self._mark_changed,
            on_open_encartes=lambda: self.navigate("Encartes Studio"),
            on_train=self.train_canva_library,
        )

    def _images_content(self, body: tk.Frame, *, review: bool = False, group: str = "") -> None:
        """As fotos que o estúdio de encartes usa; a revisão do banco fica a um clique."""
        for child in body.winfo_children():
            child.destroy()
        if review:
            ttk.Button(body, text="Voltar para as fotos", style="Secondary.TButton",
                       command=lambda: self._images_content(body)).pack(anchor="w")
            CloudImageBankView(
                body,
                self.image_library,
                self._image_bank_cloud,
                on_changed=self._mark_changed,
            ).pack_configure(padx=0, pady=(10, 0))
            return
        StudioGalleryView(body, self.image_library, lambda: self.project.products, group=group,
                          on_review=lambda: self._images_content(body, review=True))

    def show_missing_photos(self) -> None:
        """Abre as fotos já nos produtos do projeto que estão sem imagem."""
        self._images_group = "missing"
        self._select_library_tab("Imagens")

    def _set_active_navigation(self, name: str) -> None:
        """Keep the inherited shell navigation state coherent for an override."""

        self._active_nav = name
        self._paint_nav(name)
        if hasattr(self, "topbar_title"):
            self.topbar_title.configure(text="Estúdio de Encartes")
        if hasattr(self, "topbar_subtitle"):
            self.topbar_subtitle.configure(text="Montagem, conferência e exportação")

    def _show_graphics2_studio_entrypoint(self) -> None:
        """Launch the only Studio de Encartes destination: Graphics Engine 2."""

        if "tk" not in self.__dict__:  # sem janela não há o que manter respondendo
            result = launch_studio_project(self.project, self.data_dir)
            self._show_graphics2_launch_result(result, retry=self._show_graphics2_studio_entrypoint)
            return
        opened = self._studio_window()
        if opened is not None:
            if opened[1] == offers_mark(self.project):
                focus_host_window(opened[0])
                self.toast.show("O estúdio de encartes deste projeto já está aberto.", "info", 4200)
                return
            # Duas janelas do mesmo encarte gravavam uma por cima da outra.
            if messagebox.askyesno(
                "Estúdio de encartes já aberto",
                "O estúdio está aberto com a lista de produtos anterior.\n\n"
                "Para usar a lista nova, feche aquela janela e clique em Estúdio de Encartes outra vez. O encarte continua de onde parou.\n\n"
                "Ir para a janela aberta agora?",
                parent=self,
            ):
                focus_host_window(opened[0])
            return
        # A cópia deixa a tela livre enquanto o estúdio abre, sem mudar o projeto no meio do caminho.
        project = copy.deepcopy(self.project)
        fingerprint = offers_mark(project)

        def opened_now(result) -> None:
            if result.launched and result.pid:
                self._g2_open[project.id] = (result.pid, fingerprint)
                remember_window(self.data_dir, project.id, result.pid, fingerprint)

        self._open_graphics2(lambda: launch_studio_project(project, self.data_dir),
                             retry=self._show_graphics2_studio_entrypoint, then=opened_now)

    def _studio_page(self) -> None:
        """O Estúdio é outra janela: aqui a tela ficava em branco enquanto ele estava aberto."""
        page = tk.Frame(self.content, bg=COLORS.bg)
        page.pack(fill="both", expand=True, padx=28, pady=24)
        body = card(page)
        body.pack(fill="x")
        inner = tk.Frame(body, bg=COLORS.surface)
        inner.pack(fill="x", padx=24, pady=22)
        tk.Label(inner, text="O Estúdio de Encartes abre em outra janela", bg=COLORS.surface, fg=COLORS.text,
                 font=(FONT["family"], FONT["section"], "bold"), anchor="w").pack(fill="x")
        tk.Label(inner, text="O que você faz lá é guardado sozinho. Pode deixar as duas abertas e continuar os cartazes aqui.", bg=COLORS.surface,
                 fg=COLORS.text_muted, font=(FONT["family"], FONT["body"]), anchor="w").pack(fill="x", pady=(4, 14))
        row = tk.Frame(inner, bg=COLORS.surface)
        row.pack(fill="x")
        ttk.Button(row, text="Ir para o Estúdio", style="Primary.TButton", command=self._show_graphics2_studio_entrypoint).pack(side="left")
        ttk.Button(row, text="Voltar ao Início", style="Ghost.TButton", command=lambda: self.navigate("Início")).pack(side="left", padx=(8, 0))

    def _studio_window(self) -> tuple[int, str] | None:
        """O Estúdio já aberto com este projeto, mesmo que o SR Studio tenha sido fechado e aberto de novo."""
        opened = self._g2_open.get(self.project.id)
        if opened is not None:
            return opened if is_host_running(opened[0]) else None
        earlier = remembered_window(self.data_dir, self.project.id)
        return earlier if earlier is not None and studio_window_open(earlier[0]) else None

    def _studio_opening(self):
        """Abertura animada do Estúdio de Encartes; sem ela, o estúdio abre do mesmo jeito."""
        if not self._ui_theme_settings.opening_animation:
            return None
        from srstudio.app.shell_look import StudioOpening
        try:
            return StudioOpening(self)
        except (tk.TclError, OSError, ValueError):
            return None

    def _open_graphics2(self, launch, *, retry, then=None) -> None:
        """Abre o estúdio sem congelar o SR Studio. Clicar duas vezes não abre duas janelas."""
        if self._g2_opening:
            self.toast.show("O estúdio de encartes já está abrindo...", "info", 2600)
            return
        self._g2_opening = True
        self.configure(cursor="watch")
        make = getattr(self, "_studio_opening", None)
        opening = make() if make is not None else None
        if opening is None:
            self.toast.show("Abrindo o estúdio de encartes...", "info", 2600)
        started: dict[str, int] = {}

        def visible() -> bool:
            pid = started.get("pid")
            return bool(pid) and (host_window_visible(pid) or not is_host_running(pid))

        if opening is not None:
            opening.start(visible)

        def finish(result) -> None:
            self._g2_opening = False
            self.configure(cursor="")
            if then is not None:
                then(result)
            pid = getattr(result, "pid", 0) if getattr(result, "launched", False) else 0
            if pid and opening is not None and not opening.closed:
                started["pid"] = pid  # a abertura sai quando a janela do estúdio aparecer

                def opened_or_slow() -> None:
                    focus_host_window(pid)
                    if getattr(opening, "timed_out", False) and is_host_running(pid) and not host_window_visible(pid):
                        self.toast.show("O Estúdio de Encartes está demorando para abrir. Ele continua carregando; "
                                        "se não aparecer, clique em Estúdio de Encartes de novo.", "warning", 9000)

                opening.finish_callback = opened_or_slow
            elif opening is not None:
                opening.close()
            self._show_graphics2_launch_result(result, retry=retry)

        def failed(error: Exception) -> None:
            self._g2_opening = False
            self.configure(cursor="")
            if opening is not None:
                opening.close()
            messagebox.showerror("Estúdio de encartes", f"Não foi possível abrir o estúdio.\n\n{explain('SR Studio', error)}", parent=self)

        run_background(self, launch, finish, failed, name="sr-open-graphics2")

    @staticmethod
    def _g2_action_button(parent, title: str, detail: str, command, *, primary: bool = False) -> tk.Frame:
        bg = "#0F5BD8" if primary else "#F8FAFC"
        fg = "white" if primary else "#0F172A"
        muted = "#D9E8FF" if primary else "#64748B"
        border = "#0F5BD8" if primary else "#D9E2EF"
        card = tk.Frame(parent, bg=bg, highlightbackground=border, highlightthickness=1, cursor="hand2")
        heading = tk.Label(
            card,
            text=title,
            bg=bg,
            fg=fg,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        )
        heading.pack(anchor="w", padx=16, pady=(14, 3))
        description = tk.Label(
            card,
            text=detail,
            bg=bg,
            fg=muted,
            font=("Segoe UI", 8),
            justify="left",
            wraplength=260,
            cursor="hand2",
        )
        description.pack(anchor="w", padx=16, pady=(0, 14))
        for widget in (card, heading, description):
            widget.bind("<Button-1>", lambda _event: command())
        return card

    def _launch_graphics2_source(self, source: Path) -> None:
        self._open_graphics2(lambda: launch_graphics_source(source, self.data_dir),
                             retry=lambda: self._launch_graphics2_source(source), then=self._remember_source_window)

    def _remember_source_window(self, result) -> None:
        """O PPTX aberto direto no Estúdio também fica com a conta de quem abriu: "Trocar de usuário" precisa saber dele."""
        if result.launched and result.pid:
            self._g2_open[f"arquivo:{result.pid}"] = (result.pid, "")
            remember_window(self.data_dir, f"arquivo:{result.pid}", result.pid, "")

    def _show_graphics2_launch_result(self, result, *, retry=None) -> None:
        if result.launched:
            # O detalhe técnico (processo, gate, log) fica no registro; aqui vai a frase de quem usa.
            self.toast.show("Estúdio de Encartes aberto.", "success", 3600)
            return
        self.toast.show("Não foi possível iniciar o Studio de Encartes G2", "danger", 9000)
        self._show_graphics2_launch_error(result, retry=retry)

    def _show_graphics2_launch_error(self, result, *, retry=None) -> None:
        existing = getattr(self, "_g2_launch_error_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.destroy()
            except tk.TclError:
                pass

        dialog = tk.Toplevel(self)
        self._g2_launch_error_dialog = dialog
        dialog.title("Studio de Encartes G2 — erro")
        dialog.transient(self)
        dialog.resizable(False, False)
        dialog.configure(bg="#F8FAFC")

        body = tk.Frame(dialog, bg="#F8FAFC", padx=24, pady=20)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text="Não foi possível iniciar o Studio de Encartes G2.",
            bg="#F8FAFC",
            fg="#991B1B",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            body,
            text="Seus encartes continuam guardados. Tente de novo; se repetir, reinicie o computador e mande os detalhes para o suporte.",
            bg="#F8FAFC",
            fg="#475569",
            font=("Segoe UI", 9),
            justify="left",
            wraplength=560,
        ).pack(anchor="w", pady=(8, 14))

        detail = str(result.message or "Falha desconhecida ao abrir.")
        summary = tk.Label(
            body,
            text=detail.splitlines()[0],
            bg="#FFF1F2",
            fg="#7F1D1D",
            font=("Segoe UI", 9),
            justify="left",
            wraplength=560,
            padx=12,
            pady=10,
        )
        summary.pack(fill="x")

        actions = tk.Frame(body, bg="#F8FAFC")
        actions.pack(fill="x", pady=(16, 0))

        def try_again() -> None:
            dialog.destroy()
            if retry is not None:
                self.after(50, retry)

        def show_details() -> None:
            details = tk.Toplevel(dialog)
            details.title("Detalhes do Estúdio de Encartes")
            details.transient(dialog)
            details.geometry("760x460")
            text = tk.Text(details, wrap="word", font=("Consolas", 9), padx=12, pady=12)
            text.pack(fill="both", expand=True)
            text.insert("1.0", detail)
            text.configure(state="disabled")

        retry_button = tk.Button(
            actions,
            text="Tentar novamente",
            command=try_again,
            bg="#0F5BD8",
            fg="white",
            activebackground="#0B4AB5",
            activeforeground="white",
            bd=0,
            padx=16,
            pady=9,
            font=("Segoe UI", 9, "bold"),
        )
        retry_button.pack(side="left")
        if retry is None:
            retry_button.configure(state="disabled")
        tk.Button(
            actions,
            text="Ver detalhes",
            command=show_details,
            bg="#E2E8F0",
            fg="#0F172A",
            activebackground="#CBD5E1",
            bd=0,
            padx=16,
            pady=9,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            actions,
            text="Fechar",
            command=dialog.destroy,
            bg="#F8FAFC",
            fg="#475569",
            bd=0,
            padx=14,
            pady=9,
            font=("Segoe UI", 9),
        ).pack(side="right")
        dialog.update_idletasks()
        dialog.grab_set()

    def import_source(self, _event=None, chosen: Path | None = None) -> str:
        """Route PPTX directly to G2 while preserving Excel import."""

        path = chosen or filedialog.askopenfilename(
            parent=self,
            title="Importar campanha",
            filetypes=[("Excel / Canva PPTX", "*.xlsx *.xlsm *.pptx"), ("Todos", "*.*")],
        )
        if not path:
            return "break"
        source = Path(path)
        if source.suffix.lower() == ".pptx":
            self._launch_graphics2_source(source)
            return "break"
        old = self._flyer_products()
        if old:  # sem perguntar, a planilha corrigida entrava junto com a errada e o encarte saía com os dois preços
            answer = messagebox.askyesnocancel(
                "Já há uma planilha neste projeto",
                f"Este projeto já tem {plural(len(old), 'produto', 'produtos')} de outra planilha.\n\n"
                "Sim: trocar pela planilha nova.\nNão: juntar as duas.\nCancelar: não importar.", parent=self)
            if answer is None:
                return "break"
            if not answer:
                old = set()
        # A planilha é lida fora da janela; a espera impede mexer no projeto enquanto ele recebe os produtos.
        wait = self._wait_dialog("Importando campanha", f"Lendo {source.name}...")

        def finish(result) -> None:
            wait.destroy()
            self._importing_source = False
            if old:  # só depois de a nova ter entrado: uma planilha com defeito não apaga a que já estava
                self.project.products[:] = [product for product in self.project.products if product.id not in old]
                self._mark_changed()
            self.keep_sheet(source, "flyer", list(self.project.products))
            messagebox.showinfo("Importação", result.message, parent=self)
            self._refresh_dirty()
            self.navigate("Encartes Studio")

        def failed(error: Exception) -> None:
            wait.destroy()
            self._importing_source = False
            messagebox.showerror("Importação", f"Falha na importação.\n\n{explain('SR Studio', error)}", parent=self)

        self._importing_source = True
        run_background(self, lambda: self.workflow.import_source(path), finish, failed, name="sr-import-campaign")
        return "break"

    def _flyer_products(self) -> set[str]:
        """Produtos que vieram de uma planilha de encarte; os das filas de cartazes não contam."""
        queues = self.project.settings.get("poster_queues") or {}
        queued = {item for ids in queues.values() for item in ids} if isinstance(queues, dict) else set()
        return {product.id for product in self.project.products if product.source == "excel" and product.id not in queued}

    def import_campaign(self, source: Path) -> None:
        """Usar no encarte uma planilha que já está escolhida."""

        self.import_source(chosen=source)

    def _wait_dialog(self, title: str, text: str) -> tk.Toplevel:
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.transient(self)
        dialog.resizable(False, False)
        dialog.configure(bg=COLORS.surface)
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(dialog, text=text, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 11, "bold"),
                 wraplength=380, justify="left").pack(anchor="w", padx=24, pady=(22, 12))
        bar = ttk.Progressbar(dialog, mode="indeterminate", length=380)
        bar.pack(padx=24, pady=(0, 24))
        bar.start(14)
        dialog.update_idletasks()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - dialog.winfo_reqwidth()) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - dialog.winfo_reqheight()) // 3)
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        return dialog

    def _sync_graphics2_optional(self) -> None:
        """Importa alterações representáveis e resolve conflitos por campo."""

        result = sync_saved_session_to_project(self.project, self.data_dir)
        if result.ok:
            self._mark_changed()
            self.toast.show(result.message, "success", 6200)
            self.after(80, lambda: self.navigate("Encartes Studio"))
            return

        has_conflict = result.report is not None and bool(getattr(result.report, "conflict", False))
        if not has_conflict:
            self.toast.show(result.message, "danger", 7200)
            return

        analysis = analyze_saved_session_merge(self.project, self.data_dir)
        if not analysis.ok or analysis.report is None:
            self.toast.show(analysis.message, "danger", 7600)
            return
        if not analysis.report.conflict:
            merged = sync_saved_session_to_project(
                self.project,
                self.data_dir,
                merge_non_conflicting=True,
            )
            tone = "success" if merged.ok else "danger"
            if merged.ok:
                self._mark_changed()
                self.after(80, lambda: self.navigate("Encartes Studio"))
            self.toast.show(merged.message, tone, 7200)
            return

        decisions = ask_graphics2_merge_resolutions(self, analysis.report)
        if decisions is None:
            self.toast.show("Resolução de conflitos cancelada; nenhum campo foi sobrescrito.", "info", 5200)
            return

        resolved = resolve_saved_session_merge(
            self.project,
            self.data_dir,
            decisions,
            apply_non_conflicting=True,
        )
        if not resolved.ok:
            self.toast.show(resolved.message, "danger", 8200)
            return

        report = resolved.report
        applied = int(getattr(report, "applied", 0) or 0)
        explicitly_resolved = int(getattr(report, "resolved", 0) or 0)
        remaining = int(getattr(report, "unresolved_conflicts", 0) or 0)
        if applied or explicitly_resolved:
            self._mark_changed()
        tone = "warning" if remaining else "success"
        self.toast.show(resolved.message, tone, 8200)
        self.after(80, lambda: self.navigate("Encartes Studio"))

    def _start_background_staging(self, products, kind: PosterKind, campaign: str) -> None:
        self._staging_generation += 1
        generation = self._staging_generation
        total = len(products)
        if not total:
            return
        self._staging_active = True
        self._staging_working[generation] = {product.id for product in products}
        for product in products:
            product.metadata["render_state"] = "AGUARDANDO"
            product.metadata.pop("render_error", None)
        view = self._active_poster_view
        if hasattr(view, "set_render_progress"):
            view.set_render_progress(0, f"0/{total} · Renderização rápida preparando lote")
        if hasattr(view, "refresh_products"):
            view.refresh_products()
        self.toast.show(
            f"Renderização rápida · preparando {total} cartaz(es) com o engine SR compatível.",
            "info",
            3600,
        )
        self._ensure_staging_event_poll()

        def worker() -> None:
            def progress(event, index, event_total, product, valid, error) -> None:
                if event == "start":
                    self._staging_events.put(("item_start", generation, product.id, index, event_total))
                elif event == "done":
                    self._staging_events.put(
                        ("item_done", generation, product.id, index, event_total, valid, error)
                    )

            try:
                result = self._poster_staging.stage_many_turbo(products, kind, campaign, on_progress=progress)
                done = result.generated, result.reused, result.failed
                if result.drawn:
                    self._staging_events.put(("drawn", generation, result.drawn, result.reason))
            except Exception:  # noqa: BLE001 - disco cheio ou modelo com defeito: a barra não pode ficar parada para sempre
                note_error("Preparar cartazes")
                done = 0, 0, total
            self._staging_events.put(("finished", generation, total, *done))

        threading.Thread(target=worker, name="sr-poster-fast-staging", daemon=True).start()

    def _staging_finished(self, total: int, generated: int, reused: int, failed: int) -> None:
        drawn, reason = self.__dict__.pop("_staging_drawn", (0, ""))
        if hasattr(self._active_poster_view, "set_render_progress"):
            ready = total - failed
            detail = f"{ready}/{total} prontos · Rápida"
            if reused:
                detail += f" · {reused} cache"
            if failed:
                detail += f" · {failed} erro(s)"
            self._active_poster_view.set_render_progress(100, detail)
        if failed:
            self.toast.show(
                f"Renderização concluída: {total - failed}/{total} prontos · {failed} precisam de revisão.",
                "warning",
                4800,
            )
        elif drawn:
            self.toast.show(powerpoint_refused(drawn, reason), "warning", 12000)
        else:
            self.toast.show(
                f"Renderização rápida concluída · {generated} renderizado(s) + {reused} reaproveitado(s).",
                "success",
                4200,
            )


def powerpoint_refused(drawn: int, reason: str) -> str:
    """O recado de quando o PowerPoint não montou e o SR Studio desenhou no lugar."""
    why = "abriu o modelo, mas não deixou escrever nele. Abra o PowerPoint e veja se ele pede licença ou a conta do Office" if "alterar o texto" in reason else "não montou os cartazes"
    return f"{plural(drawn, 'cartaz desenhado', 'cartazes desenhados')} pelo SR Studio e pronto{'s' if drawn > 1 else ''} para imprimir. O PowerPoint {why}."


def run() -> None:
    if self_check.FLAG in sys.argv:  # a montagem do pacote confere o programa pronto, sem abrir janela
        raise SystemExit(self_check.main(sys.argv[sys.argv.index(self_check.FLAG) + 1:]))
    advanced.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = SRStudioTurboPosters()
    _show_splash(app)
    app.mainloop()


if __name__ == "__main__":
    run()
