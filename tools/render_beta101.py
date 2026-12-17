#!/usr/bin/env python3
"""Aba TV com o Qt e o codificador reais: cliques, prévia tocando, estilos e vídeo em 4K."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata101")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave101")
    import av
    from PIL import Image
    from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import product_bank, tv_plan, wall_export, wall_video
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["beta101"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:26]
    rows = [{"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": (12.89, 45.90, 7.48, 129.90)[i % 4],
             "retail_price": 150.0, "unit": ("KG", "UN")[i % 2], "image_path": str(product_bank.find_bank_photo(name)["path"])}
            for i, name in enumerate(picked)]

    def flyer(campaign: str, count: int):
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [dict(row) for row in rows[:count]]
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana",
                                                          "date": "17/12/2026", "model": "original"})
        assert result.ok, result.message
        return session
    failures: list[str] = []

    # Quadros de todos os estilos, desenhados pelo Qt de verdade.
    for campaign, count in (("quinta-file", 11), ("terca-verde", 9)):
        document, bank, stage = flyer(campaign, count).document, wall_video.preview_bank(), wall_video.Stage((1920, 360))
        boards, started = [], time.time()
        for style in wall_video.STYLES:
            program = wall_video.make_program(document, stage, root, options={**tv_plan.OPTIONS, "style": style, "opening": style == "risco"}, bank=bank, sharp=1 / 3)
            wanted = ([1.2] if style == "risco" else []) + [s.start / 30 + s.seconds * share for s in program.segments[-5:] for share in (.22, .8)]
            board = Image.new("RGB", (960, 92))
            for place, moment in enumerate(wanted[:2] + wanted[-3:-1] + wanted[4:6]):
                board.paste(program.frame(int(moment * 30)).resize((318, 60), Image.Resampling.LANCZOS).crop((0, 0, 318, 45)), ((place % 3) * 320, (place // 3) * 46))
            boards.append(board)
        sheet = Image.new("RGB", (1924, 96 * -(-len(boards) // 2)), "white")
        for place, board in enumerate(boards):
            sheet.paste(board, ((place % 2) * 964, (place // 2) * 96))
        sheet.save(root / f"quadros-estilos-{campaign}.png")
        print("estilos", campaign, len(boards), round(time.time() - started, 1), "s")

    # Todos os layouts, no desenho de verdade.
    from srstudio.graphics2.tv_layouts import LAYOUTS
    for campaign in ("quinta-file", "terca-verde"):
        document, bank = flyer(campaign, 11).document, wall_video.preview_bank()
        walls = tv_plan.plan_walls(document)
        items = [item for wall in walls for item in wall.items]
        sheet = Image.new("RGB", (1924, 183 * 6), "white")
        for place, (layout, value) in enumerate(LAYOUTS.items()):
            started = time.time()
            wall = wall_export.Wall(walls[0].page, items[:value.most], layout=layout)
            image = wall_video.Cast(document, [wall], wall_video.Stage((1920, 360)), root, bank=bank, sharp=1 / 3).act(0).full
            sheet.paste(image.resize((960, 180), Image.Resampling.LANCZOS), ((place % 2) * 964, (place // 2) * 183))
            print("layout", campaign, layout, round(time.time() - started, 2), "s")
        sheet.save(root / f"painel-layouts-{campaign}.png")

    # Painel parado e um vídeo inteiro com escolhas da pessoa.
    session = flyer("quinta-file", 11)
    router = GraphicsCommandRouter(session)
    keys = tv_plan.plan_walls(session.document)[0].keys
    for command in ({"name": "tv_lead", "key": keys[3]}, {"name": "tv_giant", "key": keys[6]}, {"name": "tv_hide", "key": keys[8]},
                    {"name": "tv_set", "values": {"layout": "solto", "style": "cutelo", "opening": True, "note": "Só hoje"}}):
        result = router.dispatch(command)
        assert result.ok, result.message
    folder, amount = wall_export.export_wall(session.document, root)
    with Image.open(sorted(folder.glob("*.png"))[0]) as image:
        print("painel", amount, image.size)
        image.resize((1920, 360), Image.Resampling.LANCZOS).save(root / "painel-escolhas.png")
    started = time.time()
    target, seconds = wall_video.export_wall_video(session.document, root / "video-cutelo.mp4")
    moments = (1.6, 4.6, 6.8, 9.0, 18.4, 23.8)
    with av.open(str(target)) as opened:
        stream = opened.streams.video[0]
        shape = (stream.codec_context.name, stream.codec_context.pix_fmt, stream.width, stream.height, float(stream.average_rate))
        board, wanted = Image.new("RGB", (1280, 244 * len(moments))), [round(moment * 30) for moment in moments]
        for number, frame in enumerate(opened.decode(stream)):
            if number in wanted:
                board.paste(frame.to_image().resize((1280, 240)), (0, 244 * wanted.index(number)))
    board.save(root / "quadros-cutelo.png")
    print("video", shape, seconds, "s de vídeo em", round(time.time() - started), "s;", round(target.stat().st_size / 1e6, 1), "MB")
    if shape != ("h264", "yuv420p", 3840, 2160, 30.0):
        failures.append(f"vídeo: {shape}")
    target.unlink()

    # Efeitos especiais, no desenho de verdade.
    specials = {"scene": "auto", "alive": True, "leap": True, "duel": True, "cart": True, "brand": True, "brand_text": "Sempre perto de você"}
    session = flyer("terca-verde", 24)
    program = wall_video.make_program(session.document, wall_video.Stage((1920, 360)), root, bank=wall_video.preview_bank(), sharp=1 / 3,
                                      options={**tv_plan.OPTIONS, **specials})
    board, places = Image.new("RGB", (1924, 183 * 4), "white"), (("assinatura", 2.4), ("leitura", .9), ("gigante", 1.5), ("gigante", 3.2), ("duelo", 2.2), ("duelo", 4.0), ("carrinho", 3.4), ("carrinho", 6.4))
    for place, (kind, moment) in enumerate(places):
        segment = next(s for s in program.segments if s.kind == kind)
        board.paste(program.frame(segment.start + int(moment * 30)).resize((960, 180), Image.Resampling.LANCZOS), ((place % 2) * 964, (place // 2) * 183))
    board.save(root / "quadros-especiais.png")
    GraphicsCommandRouter(session).dispatch({"name": "tv_set", "values": specials})
    started = time.time()
    target, seconds = wall_video.export_wall_video(session.document, root / "video-especiais.mp4")
    print("video especial", round(seconds, 1), "s de vídeo em", round(time.time() - started), "s;", round(target.stat().st_size / 1e6, 1), "MB")
    target.unlink()
    from srstudio.graphics2 import video_gpu
    print("placa de vídeo:", video_gpu.best_codec(wall_video.SIZE) or "nenhuma")

    # A aba, com cliques de verdade.
    session = flyer("quinta-file", 26)
    seen: dict[str, object] = {}

    def find(window, name: str, number: int = 0):
        """Procura pela árvore do que está na tela: os itens de lista não são filhos do QObject."""
        waiting, found = [window.contentItem()], []
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if item.objectName() == name:
                found.append(item)
            waiting += item.childItems()
        return found[number] if len(found) > number else None

    def center(item) -> QPoint:
        return item.mapToScene(QPointF(item.property("width") / 2, item.property("height") / 2)).toPoint()

    def click(window, name: str, number: int = 0) -> None:
        item = find(window, name, number)
        if item is None:
            failures.append(f"não achei {name}")
            return
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, center(item))

    def shot(window, name: str) -> None:
        window.grabWindow().save(str(root / f"tela-{name}.png"))

    def studio(window):
        return find(window, "tvStudio")

    def options() -> dict:
        return tv_plan.options(session.document)

    def check(what: str, ok: bool) -> None:
        print("ok " if ok else "FALHOU", what)
        if not ok:
            failures.append(what)

    def open_tab(window) -> None:
        window.setProperty("studioSection", 9)

    def wait(window) -> None:
        tab = studio(window)
        print("depois de 3 s:", tab.property("serial") if tab else "sem aba", "quadros")

    def first_look(window) -> None:
        tab = studio(window)
        check("a prévia está tocando", tab is not None and bool(tab.property("playing")) and tab.property("serial") > 5)
        seen["serial"] = tab.property("serial") if tab else 0
        shot(window, "aba")

    def pick_offer(window) -> None:
        tab = studio(window)
        print("quadros em 3 s:", tab.property("serial") - seen["serial"])
        click(window, "tvOffer", 2)

    def make_giant(window) -> None:
        shot(window, "oferta-escolhida")
        click(window, "tvGiant")

    def make_lead(window) -> None:
        check("oferta marcada para as 3 TVs", len(tv_plan.plan_walls(session.document)[0].giants) == 2)
        seen["lead"] = tv_plan.plan_walls(session.document)[0].keys[2]
        click(window, "tvLead")

    def drag(window) -> None:
        keys = tv_plan.plan_walls(session.document)[0].keys
        check("oferta virou o destaque da tela", keys[0] == seen["lead"])
        a, b = center(find(window, "tvOffer", 3)), center(find(window, "tvOffer", 5))
        seen["pair"] = (keys[3], keys[5])
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, a)
        for step in range(1, 9):
            QTest.mouseMove(window, a + (b - a) * step / 8)
            app.processEvents()
        shot(window, "arrastando")
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, b)

    def layouts(window) -> None:
        click(window, "tvShelfLayouts")
        app.processEvents()
        listing = find(window, "tvLayouts")
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, listing.mapToScene(QPointF(100, 200)).toPoint())

    def layout_seen(window) -> None:
        check("layout trocado pelo clique", options()["layout"] == "cheia")
        shot(window, "layout")
        listing = find(window, "tvLayouts")
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, listing.mapToScene(QPointF(100, 50)).toPoint())
        app.processEvents()
        check("volta para o layout anterior", options()["layout"] == "solto")

    def styles(window) -> None:
        keys = tv_plan.plan_walls(session.document)[0].keys
        check("arrastar troca as ofertas de lugar", (keys[5], keys[3]) == seen["pair"])
        click(window, "tvHideOffer")
        app.processEvents()
        click(window, "tvShelfStyles")

    def pick_style(window) -> None:
        listing = find(window, "tvStyles")
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, listing.mapToScene(QPointF(100, 200)).toPoint())

    def surprise(window) -> None:
        check("oferta saiu da TV", len(tv_plan.saved(session.document).get("hidden") or []) == 1)
        check("estilo trocado pelo clique", options()["style"] == "cutelo")
        click(window, "tvSurprise")

    def opening(window) -> None:
        check("combinação sorteada", bool(options()["transition"] and options()["giant"]))
        shot(window, "sorteio")
        click(window, "tvOpening")

    def effects(window) -> None:
        click(window, "tvShelfEffects")
        app.processEvents()
        click(window, "tvSpecial_scene_switch")

    def scene_on(window) -> None:
        check("cenário ligado pelo clique", options()["scene"] == "auto")
        shot(window, "cenario")
        click(window, "tvScene_natal")

    def leap_on(window) -> None:
        check("cenário trocado", options()["scene"] == "natal")
        click(window, "tvScene_auto")
        click(window, "tvSpecial_leap_switch")

    def leap_seen(window) -> None:
        check("3D ligado", options()["leap"])
        shot(window, "salto")
        click(window, "tvSpecial_alive_switch")
        find(window, "tvEffects").setProperty("contentY", 420)

    def duel_on(window) -> None:
        check("foto viva ligada", options()["alive"])
        click(window, "tvSpecial_duel_switch")

    def duel_seen(window) -> None:
        check("duelo ligado", options()["duel"])
        check("a prévia foi para o duelo", "Duelo" in str(studio(window).property("chapterName")))
        shot(window, "duelo")
        view = find(window, "tvEffects")
        view.setProperty("contentY", view.property("contentHeight") - view.property("height"))
        app.processEvents()
        click(window, "tvSpecial_cart_switch")

    def brand_on(window) -> None:
        check("carrinho ligado", options()["cart"])
        shot(window, "carrinho")
        view = find(window, "tvEffects")
        view.setProperty("contentY", view.property("contentHeight") - view.property("height"))
        app.processEvents()
        click(window, "tvSpecial_brand_switch")

    def effects_off(window) -> None:
        check("assinatura ligada", options()["brand"])
        view = find(window, "tvEffects")
        view.setProperty("contentY", view.property("contentHeight") - view.property("height"))
        app.processEvents()
        shot(window, "efeitos")
        click(window, "tvEffectsOff")

    def still(window) -> None:
        check("tudo desligado de uma vez", not any(options()[key] for key in ("scene", *tv_plan.SPECIALS)))
        check("abertura ligada", options()["opening"])
        shot(window, "abertura")
        click(window, "tvModeStill")

    def big(window) -> None:
        shot(window, "normal")
        click(window, "tvBig")

    def undo(window) -> None:
        shot(window, "grande")
        studio(window).setProperty("big", False)
        click(window, "tvAutomatic")

    def back_to_video(window) -> None:
        check("telas automáticas", "hidden" not in tv_plan.saved(session.document))
        click(window, "tvModeVideo")

    def menu(window) -> None:
        from srstudio.settings.store import SettingsStore
        store = SettingsStore()
        settings = store.load()
        settings.theme = "dark"
        store.save(settings)
        studio(window).setProperty("picked", tv_plan.plan_walls(session.document)[0].keys[4])
        app.processEvents()
        seen["serial"], seen["time"] = studio(window).property("serial"), time.time()

    def night(window) -> None:
        print("quadros por segundo na prévia:", round((studio(window).property("serial") - seen["serial"]) / (time.time() - seen["time"]), 1))
        click(window, "tvMove")
        for _ in range(40):
            app.processEvents()
        shot(window, "noturno")
        QTest.keyClick(window, Qt.Key_Escape)

    def leave(window) -> None:
        shot(window, "volta")
        window.setProperty("studioSection", 0)

    def export_choice(window) -> None:
        from PySide6.QtCore import QMetaObject
        shot(window, "produtos")
        QMetaObject.invokeMethod(window, "openExport", Qt.DirectConnection)
        window.setProperty("exportFormat", "tv")
        window.setProperty("tvMode", "animado")

    def finish(window) -> None:
        shot(window, "exportar")

    steps = iter((open_tab, wait, first_look, pick_offer, make_giant, make_lead, drag, layouts, layout_seen, styles, pick_style, surprise, opening, effects, scene_on, leap_on, leap_seen, duel_on, duel_seen, brand_on, effects_off, still, big, undo, back_to_video, menu, night, leave, export_choice, finish))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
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
            failures.append(f"{step.__name__}: {type(exc).__name__}: {exc}")

    timer = QTimer()
    timer.setInterval(3000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
