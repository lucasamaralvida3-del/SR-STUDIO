#!/usr/bin/env python3
"""Beta 1.26: planilhas guardadas na Biblioteca, custo do CISS 208 e o aviso de oferta abaixo do custo."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "tests")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home126"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home / "Roaming"), LOCALAPPDATA=str(home / "Local"), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from datetime import date, timedelta

    from PIL import ImageGrab
    from test_planilhas_custos_126 import PAGE
    from test_sheet_sections_beta88 import HEADER, _sheet

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, professional, turbo_posters
    from srstudio.app.shelf_view import ShelfView
    from srstudio.posters.core import PosterKind
    from srstudio.products.costs import parse_pages
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    advanced_posters.messagebox.showwarning = lambda *_args, **_kwargs: "ok"
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)
    app = turbo_posters.SRStudioTurboPosters()

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def shot(name: str) -> None:
        settle(500)
        app.update_idletasks()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + app.winfo_width(), y + app.winfo_height())).save(out / f"tela-126-{name}.png")

    def view() -> ShelfView:
        waiting = [app.content]
        while waiting:
            item = waiting.pop()
            if isinstance(item, ShelfView):
                return item
            waiting += item.winfo_children()
        raise LookupError("a estante não está na tela")

    def imported(path: Path) -> None:
        app.navigate("Promoções")
        app._read_poster_source(PosterKind.PROMOTION, path)
        for _ in range(60):
            settle(200)
            if not app._import_active:
                break
        settle(900)
    app.set_setting(opening_animation=False)
    professional._show_splash(app)
    settle(2500)
    access.use(access.Person("ana", "Ana", "owner", access.permissions_of("owner")))
    app._paint_person()
    try:
        app._library_tab = "Planilhas"
        app.navigate("Biblioteca")
        shot("estante-vazia")
        today = date.today()
        for back, title, row in ((0, "TERÇA VERDE", (1287, "UN", "ABACAXI", 9.64, 5.99, None)), (7, "OFERTAS DA LIMPEZA", (7, "UN", "CAFE PILAO 500G", 18.90, 16.99, 15.99)),
                                 (365, "OFERTAS DE NATAL", (40470, "KG", "ABOBORA CABOTIA", 5.63, 3.99, None))):
            path = _sheet(out / f"OFERTA {title}.xlsx", ((f"{title} SANJU {today - timedelta(days=back):%d/%m/%Y}", HEADER, [row]),))
            imported(path)
        app.costs.apply(parse_pages([PAGE]))
        app._library_tab = "Planilhas"
        app.navigate("Biblioteca")
        shelf = view()
        check(len(shelf.rows) == 3, f"as três planilhas foram guardadas ({len(shelf.rows)})")
        shelf.table.selection_set("0")
        shot("estante")
        shelf.query.set("natal")
        shelf.refresh()
        check(len(shelf.rows) == 1 and "NATAL" in shelf.rows[0].title.upper(), "a busca acha a oferta do ano passado")
        shelf.query.set("terca")
        shelf.refresh()
        shelf.table.selection_set("0")
        settle(200)
        shelf._posters()
        for _ in range(60):
            settle(200)
            if not app._import_active:
                break
        settle(900)
        check(any(product.code == "1287" for product in app.project.products), "a planilha guardada virou cartaz de novo")
        check(len(app.sheet_shelf.list()) == 3, "usar de novo não repete a planilha")
        app.navigate("Central 5.0")
        settle(700)
        central = render_studio_shell.view_of(app)
        central.query.set("abacaxi")
        central._search(pick=True)
        check("Custo R$ 6,10" in central.found.cget("text"), "a consulta mostra o custo")
        check(any(item.key == "losses" for item in central._items()), "a Central avisa a oferta abaixo do custo")
        shot("central")
        access.use(access.Person("caixa", "Caixa", "operator", access.permissions_of("operator")))
        central._search(pick=True)
        check("Custo" not in central.found.cget("text") and not any(item.key == "losses" for item in central._items()), "quem não muda preço não vê custo")
        access.use(access.Person("ana", "Ana", "owner", access.permissions_of("owner")))
        app.set_ui_theme("dark")
        app._library_tab = "Planilhas"
        app.navigate("Biblioteca")
        view().table.selection_set("0")
        shot("noite")
    except Exception as exc:
        failures.append(f"{type(exc).__name__}: {exc}")
        import traceback
        traceback.print_exc()
    app.destroy()
    print("falhas:", failures or "nenhuma")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
