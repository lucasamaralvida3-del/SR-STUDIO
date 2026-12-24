#!/usr/bin/env python3
"""Beta 1.32: o programa de verdade, com janela. Tabela de cartazes, cartaz manual, troca de projeto e avisos."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import traceback
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "home132"
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    import render_studio_shell
    render_studio_shell.bigger_screen()
    from tkinter import messagebox

    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, manual_poster_view, professional, turbo_posters
    from srstudio.core.models import Product, StudioProject
    from srstudio.posters import manual

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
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
        app.update_idletasks()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + app.winfo_width(), y + app.winfo_height())).save(out / f"noite-132-{name}.png")

    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    professional._show_splash(app)
    settle(2500)
    access.use(access.Person("lucas", "Lucas", "owner", access.permissions_of("owner")))
    app._paint_person()
    day = "24/12/2026"
    items = [Product(id="1", code="100", original_name="CAFE PILAO TRADICIONAL 500G", price="14.99", app_price="13.99", validity=day, metadata={"promotion_type": 2}),
             Product(id="2", code="200", original_name="OLEO DE SOJA VITALIV 900ML", price="5.94", validity=day, metadata={"promotion_type": 3}),
             Product(id="3", code="300", original_name="ARROZ TIO JOAO 5KG", price="24.90", validity=day, metadata={"promotion_type": 1})]
    app.project.products.extend(items)
    app.project.settings["poster_queues"] = {"promotion": ["1", "2", "3"], "wholesale": []}
    try:
        # ---- tabela de cartazes
        app.navigate("Promoções")
        settle(1500)
        view = app._active_poster_view
        shot("tabela")

        def edit(row: str, column: str, text: str, key: str, steps: tuple[str, ...] = ()) -> None:
            view.tree.see(row)
            app.update_idletasks()
            view._open_cell_editor(row, column, view.tree.bbox(row, column))
            for value in (*steps, text):
                view._cell_editor.delete(0, "end")
                view._cell_editor.insert(0, value)
                view._apply_cell_value(False)
            if key == "<Escape>":
                shot("digitando")
            view._cell_editor.focus_force()
            settle(200)
            view._cell_editor.event_generate(key)
            settle(300)

        edit("1", "price1", "1", "<Escape>", ("",))
        check((items[0].price, items[0].app_price) == (Decimal("14.99"), Decimal("13.99")), "Esc devolveu o preço e o Clube")
        check(view._cell_editor is None and "14,99" in str(view.tree.set("1", "price1")), "a tabela voltou ao preço de antes")
        edit("1", "price1", "12,90", "<Return>", ("", "1", "12", "13,99"))
        check((items[0].price, items[0].app_price) == (Decimal("12.90"), Decimal("13.99")), "digitar aos poucos não perdeu o Clube")
        edit("2", "price1", "4,99", "<Return>")
        check(items[1].price == Decimal("4.99") and items[1].metadata["promotion_type"] == 3, "Clube Exclusivo continua exclusivo")
        used, room = sum(int(view.tree.column(name, "width")) for name in view.tree["columns"]), view.tree.winfo_width()
        check(room - 12 <= used <= room, f"a tabela ocupa a largura certa ({used} de {room})")
        shot("tabela-editada")

        # ---- andar pela tabela sem o mouse
        def press(key: str, text: str | None = None) -> None:
            target = view._cell_editor or view.tree
            target.focus_force()
            if text is not None:
                target.delete(0, "end")
                target.insert(0, text)
            settle(120)
            target.event_generate(key)
            settle(300)

        view.tree.selection_set("1")
        view.tree.focus("1")
        press("<F2>")
        check(view._cell_editor is not None and (view._cell_product_id, view._cell_field) == ("1", "price1"), "F2 abre o preço")
        press("<Tab>", "11,11")
        check(items[0].price == Decimal("11.11") and view._cell_editor is not None and (view._cell_product_id, view._cell_field) == ("1", "price2"), f"Tab guarda e vai para o Clube ({view._cell_field})")
        press("<Down>")
        check(view._cell_editor is not None and (view._cell_product_id, view._cell_field) == ("2", "price2"), f"a seta desce para o outro produto ({view._cell_product_id})")
        press("<Escape>")
        check(view._cell_editor is None and app.focus_get() is view.tree, "Esc devolve o teclado para a tabela")
        for _ in range(9):  # até a última coluna: a tabela rola sozinha
            press("<F2>") if view._cell_editor is None else press("<Tab>")
        check(view._cell_editor is not None and view._cell_editor.winfo_viewable(), f"Tab continua até o fim ({view._cell_product_id}, {view._cell_field})")
        shot("tab")
        press("<Escape>")

        # ---- cartaz manual
        def desk():
            app.navigate("Cartaz manual")
            settle(600)
            found = app.content.winfo_children()[0]
            while not isinstance(found, manual_poster_view.ManualPosterView):
                found = found.winfo_children()[0]
            return found

        page = desk()
        for name, price in (("Picanha bovina", "59,90"), ("Cerveja Skol lata", "3,49")):
            page._fill(manual.ManualPoster("one", name, "ofertas de natal", price, validity="22/12 A 24/12/2026"))
            page.add()
        page._fill(manual.ManualPoster("one", "Panetone", "ofertas de natal", "19,90", validity="22/12 A 24/12/2026"))
        settle(300)
        app.navigate("Início")
        settle(500)
        page = desk()
        check([item.name for item in page.items] == ["Picanha bovina", "Cerveja Skol lata"], "a lista continuou depois de ir a outra tela")
        check(page.current().name == "Panetone" and page.current().price == "19,90", "o cartaz começado também")
        page.tree.selection_set("0")
        page._edit()
        settle(300)
        check(page.current().name == "Picanha bovina" and [item.name for item in page.items] == ["Panetone", "Cerveja Skol lata"], "Editar não apagou o cartaz pronto")
        shot("manual")

        # ---- trocar de projeto com coisa para salvar
        asked: list[str] = []
        other = app.store.save(StudioProject(name="Outro"), home / "outro.srproject")
        before = app.project.id
        messagebox.askyesno = lambda _title, text, **_options: asked.append(text) or False
        app._open_project_path(Path(other))
        check(bool(asked) and app.project.id == before, "avisou do que não foi salvo e ficou no projeto")
        messagebox.askyesno = lambda *_args, **_options: True
        app._open_project_path(Path(other))
        settle(500)
        check(app.project.name == "Outro", "com o sim, abriu o outro projeto")
        check((app.store.autosave_dir / f"{before}.autosave.srproject").is_file(), "o que não foi salvo ficou guardado")

        app.navigate("Início")
        settle(1200)
        shot("continuar")

        def labels(widget):
            for child in widget.winfo_children():
                yield child
                yield from labels(child)
        offer = [item for item in labels(app.content) if item.winfo_class() == "TButton" and str(item.cget("text")).startswith("Continuar o trabalho de hoje")]
        check(len(offer) == 1, "o Início oferece o trabalho que não foi salvo")
        page = app.content.winfo_children()[0]
        check(page.overflows() and page._holder.winfo_height() == page._holder.winfo_reqheight(), "o Início inteiro existe, mesmo o que não cabe na tela")
        page.canvas.event_generate("<MouseWheel>", delta=-600, x=400, y=400)
        settle(400)
        check(page.canvas.yview()[0] > 0, f"a roda do mouse rola a tela {page.canvas.yview()}")
        shot("inicio-rolado")
        if offer:
            offer[0].invoke()
            settle(900)
            check(app.project.id == before and len(app.project.products) == 3 and app.session.refresh_dirty(), "um clique traz o trabalho de volta, ainda por salvar")

        from tkinter import filedialog
        suggested: list[str] = []
        filedialog.asksaveasfilename = lambda **options: suggested.append(options["initialfile"]) or str(home / "Natal 24.12")
        app.save_project()
        settle(600)
        saved = home / "Natal 24.12.srproject"
        check(saved.is_file() and app.project.name == "Natal 24.12" and not app.session.refresh_dirty(), f"salvou com o nome escolhido (sugeriu {suggested})")
        check(any(item.name == "Natal 24.12" for item in app.recent.load()), "e com esse nome ele aparece nos recentes")

        from srstudio.graphics2.studio_bridge import StudioBridgeLaunchResult
        opened: list[str] = []
        turbo_posters.launch_studio_project = lambda project, *_args, **_options: opened.append(project.id) or StudioBridgeLaunchResult(ok=True, launched=True, message="")
        app.navigate("Encartes Studio")
        settle(900)
        shot("estudio")
        check(opened == [app.project.id] and len(list(labels(app.content))) > 5, "a tela explica que o Estúdio abre em outra janela")

        app.set_ui_theme("dark")
        for name, slug in (("Início", "inicio-noite"), ("Configurações", "ajustes-noite"), ("Encartes Studio", "estudio-noite")):
            app.navigate(name)
            settle(1200)
            shot(slug)
        app.set_ui_theme("light")
        app.geometry("1366x728+0+0") if os.name != "nt" else (app.state("normal"), app.geometry("1366x728+0+0"))
        app.navigate("Configurações")
        settle(900)
        page = app.content.winfo_children()[0]
        page.canvas.yview_moveto(1)
        settle(300)
        shot("ajustes-pequena")
        check(page.overflows(), "em tela pequena, Configurações rola até o fim")

        # ---- avisos
        try:
            raise PermissionError(13, "Permission denied", str(home / "Controle_Atacado.xlsx"))
        except PermissionError:
            app.report_callback_exception(*sys.exc_info())
        settle(700)
        shot("aviso")
        app._prune_poster_cache()
        settle(1500)
        for name in ("Central 5.0", "Biblioteca", "Atacado", "Configurações"):
            app.navigate(name)
            settle(900)
        shot("configuracoes")
        log = app.data_dir / "logs"
        text = "".join(path.read_text(encoding="utf-8", errors="replace") for path in log.rglob("*") if path.is_file()) if log.is_dir() else ""
        others = [line for line in text.splitlines() if "Error" in line and "Permission denied" not in line and "PermissionError" not in line]
        check(not others, f"nenhum outro erro no registro: {others[:4]}")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        failures.append("a conferência parou")
    app.destroy()
    print("FALHAS:", failures, flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
