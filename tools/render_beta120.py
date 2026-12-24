#!/usr/bin/env python3
"""Beta 1.20: fotografa e confere o cartaz manual, a Central, o perfil, as Configurações e os pedidos do celular."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home120"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    import render_studio_shell
    render_studio_shell.bigger_screen()
    import tkinter as tk
    from tkinter import messagebox, ttk

    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, manual_poster_view, professional, turbo_posters
    from srstudio.core.models import Product
    from srstudio.core.office import PdfReader
    from srstudio.mobile.requests import PosterRequest
    from srstudio.posters import made, manual, printing

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    person = access.Person("lucas", "Lucas", "owner", access.permissions_of("owner"))
    app = turbo_posters.SRStudioTurboPosters()

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def shot(name: str, window=None) -> None:
        window = window or app
        window.update_idletasks()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + window.winfo_width(), y + window.winfo_height())).save(out / f"tela-120-{name}.png")

    # A abertura de verdade, sem a animação: a janela aparece maximizada.
    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    professional._show_splash(app)
    settle(2500)
    wide, high = app.winfo_width(), app.winfo_height()
    print("tela", app.winfo_screenwidth(), app.winfo_screenheight(), "janela", wide, high, "estado", app.state(), flush=True)
    if os.name == "nt":
        check(app.state() == "zoomed", "o programa abre maximizado")
        check(wide >= app.winfo_screenwidth() - 4, "a janela ocupa a largura toda da tela")
    access.use(person)
    app._paint_person()
    check(app.person_chip.name.cget("text") == "Lucas", "no canto aparece só o nome")

    today = datetime.now()
    span = f"{today - timedelta(days=4):%d/%m} A {today - timedelta(days=2):%d/%m/%Y}"
    now = f"{today - timedelta(days=1):%d/%m} A {today:%d/%m/%Y}"
    items = [Product(id="1", code="100", original_name="ACUCAR CRISTAL DELTA 5KG", price="19.90", validity=span),
             Product(id="2", code="200", original_name="CAFE PILAO TRADICIONAL 500G", price="14.99", app_price="13.99", validity=now, cpf_limit="3 UN"),
             Product(id="3", code="300", original_name="ARROZ TIO JOAO 5KG", price="24.90", validity=now),
             Product(id="4", code="400", original_name="SABONETE PROTEX 85G", retail_price="5.83", wholesale_price="3.69", quantity="12")]
    app.project.products.extend(items)
    app.project.settings["poster_queues"] = {"promotion": ["1", "2", "3"], "wholesale": ["4"]}

    try:
        app.navigate("Cartaz manual")
        settle(900)
        view = app.content.winfo_children()[0]
        while not isinstance(view, manual_poster_view.ManualPosterView):
            view = view.winfo_children()[0]
        shot("manual-vazio")
        for number, poster in enumerate((
            manual.ManualPoster("one", "Picanha bovina maturada", "ofertas de natal", "59,90", unit="KG", validity="22/12 A 24/12/2026", limit="3 KG"),
            manual.ManualPoster("two", "Cerveja Skol lata 350ml", "fim de semana", "3,49", "2,99", unit="À LATA", validity="25/12 A 27/12/2026"),
            manual.ManualPoster("club", "Óleo de soja Vitaliv 900ml", "", "5,94", validity="24/12/2026"),
            manual.ManualPoster("wholesale", "Sabonete Protex fragrâncias 85g", "", "5,83", "3,69", "12"),
            manual.ManualPoster("sale", "Bolacha araruta SR", "", "14,89"))):
            view._fill(poster)
            settle(350)
            shot(f"manual-{number}-{poster.model}")
            check(not manual.problems(view.current()), f"modelo {poster.model} preenchido")
            view.add()
        settle(300)
        check(len(view.items) == 5 and "5 cartazes" in view.print_button.cget("text"), "os cinco cartazes ficaram na lista")
        shot("manual-lista")
        # Digitar o nome acha o produto da planilha e já traz o preço.
        view.vars["name"].set("pilao")
        view._look_up()
        settle(300)
        check(view.matches.size() == 1, "o nome digitado achou o produto da planilha")
        shot("manual-busca")
        view.matches.selection_set(0)
        view._use_match()
        settle(300)
        chosen = view.current()
        check((chosen.model, chosen.price, chosen.second) == ("two", "14,99", "13,99"), f"o produto preencheu o cartaz ({chosen})")
        view._clear_form()
        warned: list[str] = []
        messagebox.showwarning = lambda _title, text, **_options: warned.append(text)
        messagebox.askyesno = lambda *_args, **_options: True
        target = out / "home120" / "cinco.pdf"
        saved: list[Path] = []
        view._generate(view.batch(), target, saved.append)
        for _ in range(60):
            settle(500)
            if saved:
                break
        check(bool(saved) and len(PdfReader(str(target)).pages) == 5, "o PDF tem os cinco cartazes")
        print("avisos do PDF:", warned, flush=True)
        check(len(view.book.items) == 5 and not view.items, "os cartazes ficaram em Fazer de novo e a lista esvaziou")
        view.vars["name"].set("Alho")
        view._ready()
        settle(200)
        check("preço" in view.hint.cget("text").lower(), "sem preço a tela diz o que falta")
        shot("manual-falta")

        # Fila do celular
        app._init_mobile(app.data_dir / "android-requests")
        store = app._mobile_receiver.store
        orders = [PosterRequest.parse({"id": str(uuid4()), "kind": "promotion", "unit": "UN", "name": name, "requester": "Ana", "price": "9,99"})
                  for name in ("ARROZ 5KG", "FEIJAO CARIOCA 1KG", "LEITE INTEGRAL 1L")]
        for order in orders:
            store.submit(order)
        store.reject(orders[0].id)
        app._announce_requests()
        settle(700)
        check(len(app.toast.active) == 1, "pedido novo do celular avisa")
        shot("aviso-pedido")
        app._announce_requests()
        check(len(app.toast.active) == 1, "o mesmo pedido não avisa duas vezes")
        app._open_mobile_requests()
        window = app._mobile_window
        window.attributes("-topmost", True)
        settle(1500)
        shot("pedidos", window)
        messagebox.askyesnocancel = lambda *_args, **_options: False
        window._clear()
        settle(300)
        check(len(window.rows) == 2, "limpar só os resolvidos deixou os dois que faltam")
        messagebox.askyesno = lambda *_args, **_options: True
        window._clear()
        settle(300)
        check(not window.rows, "limpar todos esvaziou a fila")
        window.withdraw()
        store.submit(PosterRequest.parse({"id": str(uuid4()), "kind": "club", "unit": "UN", "name": "OLEO DE SOJA", "requester": "Bia", "price": "5,99"}))

        # Central
        made.record(app.data_dir, target, ["ARROZ TIO JOAO 5KG", "CAFE PILAO 500G"], 2, now=datetime.now() - timedelta(minutes=1))
        for theme in ("light", "dark"):
            app.set_ui_theme(theme)
            app.navigate("Central 5.0")
            settle(1500)
            central = render_studio_shell.view_of(app)
            if theme == "light":
                keys = {item.key for item in central._items()}
                check({"ended", "ending", "phone_requests"} <= keys, f"a Central achou o que resolver: {sorted(keys)}")
                central.query.set("cafe")
                central._search()
                settle(200)
                check(central._chosen() is not None and "limite 3 UN" in central.found.cget("text"), "a consulta de preço achou o café")
            shot(f"central-{theme}")
            app.navigate("Configurações")
            settle(1200)
            shot(f"configuracoes-{theme}")
            app.navigate("Cartaz manual")
            settle(700)
            shot(f"manual-{theme}")
            app._person_menu()
            settle(500)
            panel = app._profile_panel
            check(panel is not None and "Gerenciar usuários" in panel.rows, f"o dono vê Gerenciar usuários ({theme})")
            shot(f"perfil-{theme}")
            if panel is not None:
                panel.close()
        app.set_ui_theme("light")
        access.use(access.Person("ana", "Ana", "operator", access.permissions_of("operator")))
        app._paint_person()
        app._person_menu()
        settle(400)
        check(app._profile_panel is not None and "Gerenciar usuários" not in app._profile_panel.rows and "Trocar de usuário" in app._profile_panel.rows,
              "quem não pode não vê Gerenciar usuários")
        if app._profile_panel is not None:
            app._profile_panel.close()
        app.set_setting(start_page="Encartes Studio")
        check(app.start_page() == "Início", "tela inicial sem permissão volta para o Início")
        app.set_setting(start_page="Cartaz manual")
        check(app.start_page() == "Cartaz manual", "tela inicial escolhida vale")
        access.use(person)
        central_poster = manual.from_product(items[3], wholesale=True)
        app.open_manual_poster(central_poster)
        settle(400)
        view = render_studio_shell.view_of(app)
        check(view.current().model == "wholesale" and view.current().price == "5,83", "Fazer cartaz leva o produto da Central preenchido")

        boxes = []

        def walk(widget) -> None:
            if isinstance(widget, ttk.Combobox):
                boxes.append(widget)
            for child in widget.winfo_children():
                walk(child)

        app.navigate("Configurações")
        settle(500)
        walk(app.content)
        for box in boxes:
            if "2 minutos" in box.cget("values"):
                box.set("2 minutos")
                box.event_generate("<<ComboboxSelected>>")
        settle(200)
        check(app.session.interval == 120, "o salvamento automático mudou na hora")
        app.toast.sounder.level = "low"
        rang = app.toast.sounder.ring("request", now=True)
        print("som tocado:", rang, sorted(path.name for path in (app.data_dir / "sons").glob("*")), flush=True)
        if os.name == "nt":
            check(rang, "o Windows tocou o som")
        app.navigate("Início")
        settle(1200)
        shot("inicio")
        # Um computador com a tela menor: nada pode ficar cortado.
        app.state("normal") if os.name == "nt" else app.attributes("-zoomed", False)
        app.geometry("1366x728+0+0")
        for name, slug in (("Início", "inicio"), ("Cartaz manual", "manual"), ("Central 5.0", "central"), ("Configurações", "configuracoes")):
            app.navigate(name)
            settle(900)
            if name == "Cartaz manual":
                view = render_studio_shell.view_of(app)
                view._fill(manual.ManualPoster("two", "Cerveja Skol lata 350ml", "fim de semana", "3,49", "2,99", validity="25/12 A 27/12/2026"))
                settle(300)
            shot(f"pequena-{slug}")
    except Exception:  # noqa: BLE001
        failures.append(traceback.format_exc())
        shot("erro")
    print("impressoras:", printing.printers() if printing.available() else "-", flush=True)
    print("\n".join(failures) or "Tudo certo nas telas da 1.20.", flush=True)
    try:
        app.destroy()
    except tk.TclError:
        pass
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
