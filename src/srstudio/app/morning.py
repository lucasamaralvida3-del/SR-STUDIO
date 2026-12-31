"""O resumo da manhã (Beta 2.0): no primeiro acesso do dia ao CISS, o programa confere sozinho o que mudou e tira das TVs o que venceu.

``collect`` roda fora da janela e só devolve frases prontas; quem mostra é a Central. Nada aqui muda preço: a única coisa que o programa tira
é vídeo que ele mesmo mandou e que passou da data.
"""
from __future__ import annotations

import time
from datetime import date, datetime

from srstudio.app.background import run_background
from srstudio.core.models import Product
from srstudio.diagnostics.day_panel import DayItem, plural
from srstudio.diagnostics.error_log import note_error
from srstudio.posters import verify
from srstudio.posters.promo_list import ListShelf
from srstudio.products.ciss import CissError
from srstudio.products.greens import GreensBook
from srstudio.products.live import LiveShelf
from srstudio.products.shelf import ShelfBook
from srstudio.products.store_prices import StoreBook

TV_EVERY = 30 * 60  # segundos entre uma olhada e outra nas TVs


def _some(names: list[str]) -> str:
    return ", ".join(names[:3]) + (f" e mais {len(names) - 3}" if len(names) > 3 else "") + "."


class Morning:
    def __init__(self, app) -> None:
        self.app = app
        self.day = ""  # o dia em que o resumo já rodou
        self.at = ""
        self.running = False
        self._tv_at = 0.0
        self._tv: list[DayItem] = []

    # ---- Quando roda ------------------------------------------------------------
    def tick(self) -> None:
        """Chamado de tempos em tempos pela janela principal."""
        if self.running or not self.app.ciss.ready():
            return
        first = self.day != date.today().isoformat()
        if not first and time.monotonic() - self._tv_at < TV_EVERY:
            return
        self.running, self.day, self._tv_at = True, date.today().isoformat(), time.monotonic()

        def done(tv: list[DayItem]) -> None:
            self.running, self._tv = False, tv
            if first:
                self.at = f"{datetime.now():%H:%M}"
                self._tell()
            refresh = getattr(self.app, "refresh_central", None)
            if refresh is not None:
                refresh()

        def failed(_error: Exception) -> None:
            self.running = False
            note_error("Resumo da manhã")
        run_background(self.app, lambda: self.collect(prices=first), done, failed, name="sr-resumo")
        if first and hasattr(self.app, "check_offers"):
            self.app.check_offers(quiet=True)

    def collect(self, *, prices: bool) -> list[DayItem]:
        app = self.app
        shelf = LiveShelf(app.ciss, app.costs)
        if prices and not shelf.at.startswith(date.today().isoformat()):  # quem já atualizou hoje não perde o que marcou na tela
            try:
                shelf.refresh(GreensBook(app.data_dir / "verduras.json"))
            except CissError:
                pass  # a lista continua com os últimos preços; a aba Verduras diz por quê
        return self._tvs()

    def _tvs(self) -> list[DayItem]:
        site, found = self.app.tv_site, []
        try:
            if gone := site.tidy():
                found.append(DayItem("tv_out", "success", plural(len(gone), "vídeo saiu das TVs", "vídeos saíram das TVs"), "Passou da data que você escolheu. Fica 30 dias na lixeira do site das TVs."))
        except CissError as error:
            if site.expired():
                found.append(DayItem("tv_late", "danger", "Vídeo vencido nas TVs", str(error)))
        try:  # separado: um vídeo que não sai não pode esconder que as TVs pararam
            if stopped := site.stopped():
                found.append(DayItem("tv_stopped", "danger", "As TVs estão paradas", f"{stopped} Veja se ele está ligado e com internet."))
        except CissError:
            pass
        return found

    # ---- O que mostra -------------------------------------------------------------
    def items(self, promotions: list[Product]) -> list[DayItem]:
        app, found = self.app, []
        if app.ciss.address and not app.ciss.ready():
            late = len(app.tv_site.expired())
            found.append(DayItem("ciss_login", "warning" if late else "info", "Entre no CISS para o resumo de hoje",
                                 (f"{plural(late, 'vídeo já devia', 'vídeos já deviam')} ter saído das TVs. " if late else "") + "O SR Studio vê o que mudou de preço e confere os cartazes.", "Entrar"))
        if arrived := [made for made in ListShelf(app.data_dir / "listas").all() if made.phone]:
            found.append(DayItem("phone_list", "warning", "Chegou lista do celular" if len(arrived) == 1 else f"Chegaram {len(arrived)} listas do celular",
                                 f"{arrived[0].label}, {plural(len(arrived[0].lines), 'produto', 'produtos')}. {arrived[0].phone}", "Abrir no Montador"))
        greens = [row.name for row in GreensBook(app.data_dir / "verduras.json").rows(ShelfBook(app.costs)) if row.changed]
        if greens:
            found.append(DayItem("greens", "warning", plural(len(greens), "verdura mudou de preço", "verduras mudaram de preço"), _some(greens), "Abrir Verduras"))
        path = app.data_dir / "precos-da-loja.json"
        if path.is_file() and (store := [row.name for row in StoreBook(path).rows(app.store_shelf) if row.changed]):
            found.append(DayItem("store", "warning", plural(len(store), "preço para trocar na loja", "preços para trocar na loja"), _some(store), "Ver os preços"))
        wrong = [product.name for product in promotions if any(note[0] == verify.ERROR for note in verify.notes_of(product))]
        if wrong:
            found.append(DayItem("offers_wrong", "danger", plural(len(wrong), "cartaz diferente do CISS", "cartazes diferentes do CISS"), _some(wrong), "Abrir Promoções"))
        return found + self._tv

    def _tell(self) -> None:
        from srstudio.diagnostics.day_panel import queue

        found = [item for item in self.items(queue(self.app.project, "promotion")) if item.key != "ciss_login"]
        if found and getattr(self.app, "toast", None) is not None:
            self.app.toast.show("Resumo de hoje: " + "; ".join(item.title[0].lower() + item.title[1:] for item in found[:4]) + ". Veja na Central.", "info", 10000)


__all__ = ["Morning"]
