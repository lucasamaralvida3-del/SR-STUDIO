#!/usr/bin/env python3
"""Mede a rapidez do SR Studio num tamanho parecido com o da loja. Uso: measure_speed.py studio|shell

Escreve linhas ``MEDIDA|nome|milissegundos`` para comparar uma versão com a outra.
"""
from __future__ import annotations

import cProfile
import io
import json
import os
import pstats
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tools")]
os.environ["SR_STUDIO_SKIP_LOGIN"] = "1"
START = time.perf_counter()


def say(name: str, value: float) -> None:
    print(f"MEDIDA|{name}|{value:.1f}", flush=True)


def home() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="sr-medida-"))
    for key in ("APPDATA", "LOCALAPPDATA", "HOME", "USERPROFILE"):
        os.environ[key] = str(folder)
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(folder / "autosave")
    return folder


def difference(one, two, where: str = "") -> str:
    """O primeiro ponto em que duas cenas não batem."""
    if type(one) is not type(two) or not isinstance(one, (dict, list)):
        return "" if one == two else f"{where}: {str(one)[:80]} | {str(two)[:80]}"
    if isinstance(one, dict):
        if one.keys() != two.keys():
            return f"{where}: campos {sorted(one.keys() ^ two.keys())[:6]}"
        pairs = [(one[key], two[key], f"{where}/{key}") for key in one]
    else:
        if len(one) != len(two):
            return f"{where}: {len(one)} | {len(two)} itens"
        pairs = [(a, b, f"{where}[{index}]") for index, (a, b) in enumerate(zip(one, two, strict=True))]
    return next((text for a, b, path in pairs if (text := difference(a, b, path))), "")


def hot(profile: cProfile.Profile, title: str, rows: int = 14) -> None:
    text = io.StringIO()
    pstats.Stats(profile, stream=text).sort_stats("tottime").print_stats(rows)
    print(f"--- {title}\n" + "\n".join(line[:170] for line in text.getvalue().splitlines()[4:] if line.strip()), flush=True)


def callers(profile: cProfile.Profile, title: str) -> None:
    """Quem pediu o trabalho que o Tk fez (a linha ``call`` do perfil não diz)."""
    text = io.StringIO()
    pstats.Stats(profile, stream=text).sort_stats("cumtime").print_callers("method 'call' of '_tkinter")
    rows = [line for line in text.getvalue().splitlines() if "(" in line and line.strip()]
    def cost(line: str) -> float:
        numbers = [part for part in line.replace("<-", " ").split() if part.replace(".", "", 1).isdigit()]
        return float(numbers[1]) if len(numbers) > 1 else 0.0
    print(f"--- {title}: quem chama o Tk\n" + "\n".join(line.strip()[-150:] for line in sorted(rows, key=cost, reverse=True)[:14]), flush=True)


def big_flyer(folder: Path, products: int = 80):
    from test_flyer_check_beta91 import _built
    from test_sheet_sections_beta88 import HEADER, _sheet
    blocks = tuple((title, HEADER, [(1000 * k + i, "UN", f"PRODUTO {title.split()[-1]} MARCA{i} 500G", 30 + i, 20 + i, None)
                                    for i in range(products // 4)])
                   for k, title in enumerate(("OFERTA DAS CARNES", "OFERTA DAS VERDURAS", "SEGUNDA DA LIMPEZA", "OFERTAS DA MERCEARIA")))
    return _built(_sheet(folder / "lista.xlsx", blocks)).session.document


def photo_links(count: int) -> None:
    """Um banco de fotos do tamanho do de uma loja: cada produto com a sua foto no disco."""
    from PIL import Image

    from srstudio.graphics2.product_image_library import library_root
    root = library_root()
    root.mkdir(parents=True, exist_ok=True)
    index = {}
    for i in range(count):
        path = root / f"foto-{i}.png"
        Image.new("RGB", (8, 8), (i % 255, 90, 90)).save(path)
        index[f"x{i}"] = {"product_id": f"x{i}", "name": f"PRODUTO GUARDADO {i}", "image_path": str(path), "sha256": str(i)}
    (root / "products.json").write_text(json.dumps(index), encoding="utf-8")


def studio() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    folder = home()
    document = big_flyer(folder)
    photo_links(600)
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine

    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["medida"])
    opened = time.perf_counter()
    failed: list[str] = []

    def settle(seconds: float) -> None:
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            app.processEvents()
            time.sleep(.004)

    def run() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            QTimer.singleShot(50, run)
            return
        window = windows[0]
        say("estudio: abrir a janela", (time.perf_counter() - opened) * 1000)
        try:
            window.resize(1600, 1000)
            settle(6)
            bridge = QQmlEngine.contextForObject(window).contextProperty("sceneBridge")
            scene = json.loads(bridge.sceneJson)
            say("estudio: pacote da cena em KB", len(bridge.sceneJson) / 1024)
            page = next(p for p in scene["pages"] if p["id"] == scene["active_page_id"])
            free = [n["id"] for n in page["nodes"].values() if not n.get("locked") and n.get("visible", True)][:12]

            def timed(name: str, commands: list[dict]) -> None:
                times = []
                for command in commands:
                    begin = time.perf_counter()
                    bridge.dispatch(json.dumps(command))
                    app.processEvents()
                    times.append((time.perf_counter() - begin) * 1000)
                    settle(.6)  # as miniaturas e a conferência rodam depois; não entram nesta conta
                say(f"estudio: {name}", statistics.median(times))
                say(f"estudio: {name} (pior)", max(times))

            timed("selecionar", [{"name": "select", "node_id": i} for i in free])
            from PySide6.QtQml import QQmlExpression as Ask

            def on_screen() -> list:
                value = Ask(QQmlEngine.contextForObject(window), window, "JSON.stringify([selectedIds(), anchorNode ? anchorNode.id : ''])").evaluate()
                return json.loads(value[0] if isinstance(value, tuple) else value)

            for wanted in (free[1], free[2]):  # rápido só vale se a tela mostrar o item certo
                bridge.dispatch(json.dumps({"name": "select", "node_id": wanted}))
                app.processEvents()
                if on_screen() != [[wanted], wanted]:
                    failed.append(f"selecionou {wanted}, a tela mostra {on_screen()}")
            bridge.dispatch(json.dumps({"name": "clear_selection"}))
            app.processEvents()
            if on_screen() != [[], ""]:
                failed.append(f"limpou a selecao, a tela mostra {on_screen()}")
            print("Selecao conferida na tela:", failed or "certa", flush=True)
            bridge.dispatch(json.dumps({"name": "select", "node_id": free[0]}))
            timed("mover", [{"name": "move", "dx": 1 if i % 2 else -1, "dy": 0, "snap": False} for i in range(10)])
            timed("trocar de página", [{"name": "select_page", "page_id": p["id"]} for p in scene["pages"]])
            timed("voltar às páginas já vistas", [{"name": "select_page", "page_id": p["id"]} for p in scene["pages"]])
            def same_scene(when: str) -> None:
                """A tela junta só o que mudou: o resultado tem de ser igual à cena inteira."""
                value = Ask(QQmlEngine.contextForObject(window), window, "JSON.stringify(scene)").evaluate()
                shown, real = json.loads(value[0] if isinstance(value, tuple) else value), json.loads(bridge.sceneJson)
                for unused in ("diagnostics", "item_slots"):  # a janela não mostra
                    real["editor"].pop(unused, None)
                for data in (shown, real):  # a tela não usa a marca de seleção de cada peça
                    for item in data["pages"]:
                        for node in item["nodes"].values():
                            node.pop("selected", None)
                order = [list(item["nodes"]) for item in shown["pages"]] == [list(item["nodes"]) for item in real["pages"]]
                drawn = Ask(QQmlEngine.contextForObject(window), window,
                            "JSON.stringify([paintNodes.map(function(n) { return n.id }), page.id])").evaluate()
                drawn = json.loads(drawn[0] if isinstance(drawn, tuple) else drawn)
                if shown != real or not order or drawn[1] != real["active_page_id"]:
                    failed.append(f"a tela ficou diferente do encarte: {when}: {difference(shown, real)}")
                waiting, names = [window.contentItem()], []
                while waiting:  # as peças na ordem em que são desenhadas
                    item = waiting.pop()
                    if item.objectName().startswith("sceneNode-"):
                        names.append(item.objectName()[len("sceneNode-"):])
                    waiting += reversed(item.childItems())
                if [name for name in names if name] != drawn[0]:
                    failed.append(f"peças desenhadas diferentes: {when} ({len(names)} de {len(drawn[0])})")

            same_scene("depois de mover e trocar de página")
            for command in ({"name": "add_text", "text": "OFERTA"}, {"name": "duplicate"}, {"name": "layer", "mode": "back"},
                            {"name": "edit_text", "text": "MUDOU"}, {"name": "delete"}, {"name": "undo"}, {"name": "undo"}, {"name": "redo"},
                            {"name": "duplicate_page"}, {"name": "reorder_page", "mode": "first"}, {"name": "undo"}, {"name": "undo"}):
                bridge.dispatch(json.dumps(command))
                app.processEvents()
                same_scene(command["name"])
            print("Cena conferida na tela:", failed or "igual", flush=True)
            timed("limpar seleção", [{"name": "clear_selection"} for _ in range(5)])
            begin = time.perf_counter()
            bridge.dispatch(json.dumps({"name": "select", "node_id": free[0]}))
            worst, last = 0.0, time.perf_counter()
            while time.perf_counter() - begin < 2:  # a travada que vem depois, quando as miniaturas são refeitas
                app.processEvents()
                now = time.perf_counter()
                worst, last = max(worst, (now - last) * 1000), now
            say("estudio: travada depois do clique (miniaturas)", worst)
            from PySide6.QtQml import QQmlExpression
            context = QQmlEngine.contextForObject(window)

            def part(name: str, code: str, before=lambda: None) -> None:
                times = []
                for _ in range(5):
                    before()
                    begin = time.perf_counter()
                    expression = QQmlExpression(context, window, code)
                    expression.evaluate()
                    times.append((time.perf_counter() - begin) * 1000)
                    if expression.hasError():
                        print("ERRO", expression.error().toString(), flush=True)
                    app.processEvents()
                say(f"estudio, parte: {name}", statistics.median(times))

            if hasattr(bridge, "_scene_payload"):
                begin = time.perf_counter()
                for _ in range(5):
                    bridge._scene_payload()
                say("estudio, parte: Python monta a cena", (time.perf_counter() - begin) * 200)
            part("QML lê o texto", "JSON.parse(sceneBridge.sceneJson)")
            part("QML troca a cena", "scene = JSON.parse(sceneBridge.sceneJson)")
            part("QML troca a página", "page = activePage()")
            part("QML refaz a lista de peças", "paintNodes = nodes()")
            part("QML refreshScene inteiro", "refreshScene()")
            part("QML miniaturas", "refreshThumbs()")
            part("QML opções de layout", "refreshLayoutOptions()")
            part("QML conferência", "refreshCheck()")
            profile = cProfile.Profile()
            profile.enable()
            bridge.dispatch(json.dumps({"name": "select_page", "page_id": page["id"]}))
            bridge.dispatch(json.dumps({"name": "select", "node_id": free[0]}))
            for i in range(12):
                bridge.dispatch(json.dumps({"name": "move", "dx": 1 if i % 2 else -1, "dy": 0, "snap": False}))
            profile.disable()
            hot(profile, "12 movimentos", 24)
        except Exception as exc:  # noqa: BLE001 - a medida mostra o erro e sai
            import traceback
            failed.append(repr(exc))
            traceback.print_exc()
        sys.stdout.flush()
        os._exit(1 if failed else 0)

    QTimer.singleShot(0, run)
    return launch_qt_quick_editor(document, graphics_api="software")


def shell() -> int:
    home()
    begin = time.perf_counter()
    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    from srstudio.core.models import Product
    say("programa: carregar o código", (time.perf_counter() - begin) * 1000)
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    begin = time.perf_counter()
    profile = cProfile.Profile()
    if "--perfil" in sys.argv:
        profile.enable()
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.update()
    say("programa: montar a janela", (time.perf_counter() - begin) * 1000)
    if "--perfil" in sys.argv:
        profile.disable()
        hot(profile, "montar a janela", 25)
        callers(profile, "montar a janela")
        os._exit(0)

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    settle(3000)
    names = ("Início", "Promoções", "Atacado", "Central 5.0", "Banco de Produtos", "Banco de Imagens", "SR IA", "Configurações")

    def tour(label: str) -> None:
        for name in names:
            times = []
            for _ in range(3):
                app.navigate("Início" if name != "Início" else "Configurações")
                settle(250)
                begin = time.perf_counter()
                app.navigate(name)
                app.update()
                times.append((time.perf_counter() - begin) * 1000)
                settle(250)
            say(f"programa: abrir {name} ({label})", statistics.median(times))

    tour("vazio")
    app.project.products.extend(
        Product(code=str(1000 + i), original_name=f"PRODUTO DA LISTA {i} MARCA {i % 40} 500G", price="9.90", retail_price="12.90", unit="UN",
                validity="22/12 A 24/12/2026") for i in range(500))
    for theme in ("light", "dark"):
        app.set_ui_theme(theme)
        settle(1500)
        tour("500 produtos" if theme == "light" else "500 produtos, noturno")
    for theme in ("dark", "light"):
        app.set_ui_theme(theme)
        settle(1500)
        app.navigate("Início")
        settle(800)
        profile = cProfile.Profile()
        profile.enable()
        app.navigate("Promoções")
        app.update()
        profile.disable()
        hot(profile, f"abrir Promoções com 500 produtos ({theme})", 22)
        callers(profile, f"abrir Promoções ({theme})")
    begin = time.perf_counter()
    app.session.autosave(force=True)
    say("programa: salvar sozinho", (time.perf_counter() - begin) * 1000)
    begin = time.perf_counter()
    app._refresh_dirty()
    say("programa: conferir se mudou", (time.perf_counter() - begin) * 1000)
    begin = time.perf_counter()
    for _ in range(20):
        app._sync_ui_theme_from_disk()
    say("programa: clique num campo (lê o tema do disco)", (time.perf_counter() - begin) * 50)
    worst, last, end = 0.0, time.perf_counter(), time.perf_counter() + 14
    while time.perf_counter() < end:  # parado: o que o programa faz sozinho não pode travar a tela
        app.update()
        now = time.perf_counter()
        worst, last = max(worst, (now - last) * 1000), now
        time.sleep(.003)
    say("programa: maior travada com ele parado", worst)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit({"studio": studio, "shell": shell}[sys.argv[1]]())
