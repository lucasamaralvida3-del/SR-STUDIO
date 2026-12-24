#!/usr/bin/env python3
"""Beta 1.23: a troca da própria senha, as colunas da planilha, a Central com o histórico, o menu e a faixa no Estúdio."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def shell(out: Path) -> list[str]:
    home = out / "home123"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from datetime import date, timedelta

    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import access_view, advanced_posters, cartazes_productivity, columns_window, professional, turbo_posters
    from srstudio.core.models import Product, StudioProject
    from srstudio.importers.columns import UnknownColumns, learned
    from srstudio.products.offers import dearer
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
        settle(500)
        app.update_idletasks()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + app.winfo_width(), y + app.winfo_height())).save(out / f"tela-123-{name}.png")
    app.set_setting(opening_animation=False)
    professional._show_splash(app)
    settle(2500)
    person = access.Person("ana", "Ana", "operator", access.permissions_of("owner"))
    access.use(person)
    app._paint_person()

    today = date.today()

    def week(back: int, prices) -> list[Product]:
        day = today - timedelta(days=7 * back)
        return [Product(code=code, original_name=name, price=price, app_price=club, unit="UN", campaign="TERÇA VERDE!!", validity=f"{day:%d/%m/%Y}")
                for code, name, price, club in prices]
    for back, prices in ((2, (("1", "TOMATE", "9.90", None), ("2", "ARROZ TIO JOÃO 5KG", "22.90", None), ("9", "TOMATE CEREJA 180G", "4.99", None))),
                         (1, (("1", "TOMATE", "8.99", None), ("2", "ARROZ TIO JOÃO 5KG", "21.90", "19.90")))):
        old = StudioProject()
        old.products = week(back, prices)
        app.workflow.product_sync.sync_project(old)
    now = week(0, (("1", "TOMATE", "10.49", None), ("2", "ARROZ TIO JOÃO 5KG", "24.90", None), ("3", "CAFÉ PILÃO 500G", "14.99", "13.99")))
    app.project.settings["dearer_offers"] = [{"name": rise.name, "before": str(rise.before), "now": str(rise.now)} for rise in dearer(app.product_db, now)]
    app.project.products.extend(now)
    app.project.settings["poster_queues"] = {"promotion": [product.id for product in now], "wholesale": []}
    app.workflow.product_sync.sync_project(app.project)
    check(len(app.project.settings["dearer_offers"]) == 2, "achou as duas ofertas que subiram")
    try:
        app.navigate("Início")
        shot("inicio")
        check("SR IA" not in app.nav_buttons and "Central 5.0" in app.nav_buttons, "o menu não tem mais a SR IA")
        app.navigate("Central 5.0")
        settle(600)
        central = render_studio_shell.view_of(app)
        central.query.set("tomate")
        central._search(pick=True)
        shot("central")
        check("Ofertas anteriores" in central.found.cget("text"), "a consulta mostra as ofertas anteriores")
        check(any(row.origin == "Já foi oferta" for row in central.rows), "a consulta alcança planilhas antigas")

        sent: list[dict] = []
        window = access_view.PinWindow(app, app._door, person, sent.append, typed="1234")
        app._apply_ui_theme()
        shot("senha-pergunta")
        window.yes.invoke()
        shot("senha-campos")
        window.new.set("5678")
        window.again.set("5679")
        window._save()
        settle(400)
        check("diferentes" in window.status.get() and not sent, "senhas diferentes não vão para o servidor")
        shot("senha-erro")
        window.again.set("5678")
        window._save()
        settle(600)
        check(bool(sent) and sent[0]["new_password"] == "5678" and not window.winfo_exists(), "a senha nova foi mandada e a janela fechou")

        again: list[int] = []
        window = columns_window.ColumnsWindow(app, UnknownColumns("OFERTAS", 2, ("ARTIGO", "LEVA POR", "TIPO"), (("unit", "TIPO"),)), lambda: again.append(1))
        app._apply_ui_theme()
        window._save()
        shot("colunas")
        window.picked["name"].set("ARTIGO")
        window.picked["promo_price"].set("LEVA POR")
        window._save()
        check(again == [1] and learned().get("LEVA POR") == "promo_price", "as colunas apontadas ficaram guardadas")
        app.set_ui_theme("dark")
        app.navigate("Central 5.0")
        access_view.PinWindow(app, app._door, person, sent.append, typed="1234")
        app._apply_ui_theme()
        shot("noite")
    except Exception as exc:
        failures.append(f"{type(exc).__name__}: {exc}")
        import traceback
        traceback.print_exc()
    access.use(None)
    app.destroy()
    return failures


def studio(out: Path) -> list[str]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(out / "appdata123")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(out / "autosave123")
    from PySide6.QtCore import QPointF, QSettings, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import qt_host
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    app = QGuiApplication.instance() or QGuiApplication(["render-123"])
    QSettings("SRStudio", "GraphicsEditor").remove("advancedTools")
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    made = router.dispatch({"name": "add_multi_item_slot", "count": 5, "price_mode": "auto"})
    assert made.ok, made.message
    first = str(made.payload["slot_ids"][0])
    failures: list[str] = []

    def find(window, name: str):
        waiting = [window.contentItem()]
        while waiting:
            item = waiting.pop()
            if item.objectName() == name and item.isVisible():
                return item
            waiting += item.childItems()
        return None

    def click(name: str):
        def act(window) -> None:
            item = find(window, name)
            if item is None:
                failures.append(f"não achei {name}")
                return
            at = item.mapToScene(QPointF(item.property("width") / 2, item.property("height") / 2)).toPoint()
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at)
        return act

    def count(wanted: int):
        def act(window) -> None:
            item = find(window, "stripSize")
            shown = item.property("count") if item is not None else None
            print("ok " if shown == wanted else "FALHOU", f"faixa com {wanted} (mostra {shown})")
            if shown != wanted:
                failures.append(f"faixa mostra {shown}, esperado {wanted}")
        return act
    steps = iter((lambda window: window.setProperty("selectedSlotId", first), count(5), lambda w: w.grabWindow().save(str(out / "tela-123-faixa-5.png")),
                  click("stripMore"), count(6), click("stripMore"), count(7), lambda w: w.grabWindow().save(str(out / "tela-123-faixa-7.png")),
                  click("stripLess"), count(6)))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow") and w.isVisible()]
        if not windows:
            return
        step = next(steps, None)
        if step is None:
            timer.stop()
            app.quit()
            return
        try:
            step(windows[0])
        except Exception as exc:
            failures.append(f"{type(exc).__name__}: {exc}")
        for _ in range(12):
            app.processEvents()
    timer = QTimer()
    timer.setInterval(1200)
    timer.timeout.connect(tick)
    timer.start()
    qt_host.launch_qt_quick_editor(session.document, graphics_api="software")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--part", choices=("shell", "studio"))
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.part is None:  # Tk e Qt em processos separados, como no programa
        return max(subprocess.run([sys.executable, __file__, "--output-dir", str(out), "--part", part], check=False).returncode for part in ("shell", "studio"))
    failures = (shell if args.part == "shell" else studio)(out)
    print("falhas:", failures or "nenhuma", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
