#!/usr/bin/env python3
"""Beta 1.24: datas, cores e páginas cheias com o motor de verdade, a tela do Estúdio igual ao arquivo e a TV com poucas ofertas."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata124")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave124")
    from PIL import Image, ImageDraw
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_bank, qt_host, tv_layouts, tv_plan, wall_video
    from srstudio.graphics2.campaign_change import campaign_gallery
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-124"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    failures: list[str] = []

    def flyer(campaign: str, count: int) -> GraphicsSession:
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [
            {"id": str(i), "code": f"T{i}", "name": names[(i * 37) % len(names)], "price": round(2.99 + i * 3.1, 2), "unit": "KG" if i % 3 == 0 else "UN",
             **({"app_price": round(2.49 + i * 3, 2), "cpf_limit": "3"} if i % 3 == 1 else {})} for i in range(count)]
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana",
                                                          "date": "30/12/2026 A 02/01/2027", "model": "original"})
        assert result.ok, result.message
        return session

    # Todas as campanhas, com uma data comprida: capa e segunda página.
    shots: list[tuple[str, Image.Image]] = []
    for row in campaign_gallery():
        document = flyer(row["id"], 14).document
        for number, page in enumerate(document.pages[:2], 1):
            document.active_page_id = page.id
            path = root / f"b124-{row['id']}-{number}.png"
            render_png(document, path, page_index=number - 1, target_width=1080)
            shots.append((f"{row['id']} {number}", Image.open(path).convert("RGB").resize((360, 450), Image.Resampling.LANCZOS)))
            path.unlink()
    for part in range(0, len(shots), 18):
        board = Image.new("RGB", (9 * 364, 2 * 468), "white")
        for place, (label, image) in enumerate(shots[part:part + 18]):
            x, y = place % 9 * 364, place // 9 * 468
            ImageDraw.Draw(board).text((x + 4, y + 2), label, fill="black")
            board.paste(image, (x, y + 16))
        board.save(root / f"tela-124-temas-{part // 18 + 1}.png")

    # TV com uma e duas ofertas.
    stage, found = wall_video.Stage((3840, 720)), []
    for count, campaign, layout in ((1, "quarta-cafe", "solto"), (1, "terca-verde", "mercado"), (1, "fim-de-ano", "cartoes"), (2, "ofertas-bebidas", "vidro"),
                                    (2, "quinta-file", "duplas")):
        session = flyer(campaign, count)
        assert layout in tv_layouts.LAYOUTS and GraphicsCommandRouter(session).dispatch({"name": "tv_set", "values": {"layout": layout}}).ok
        program = wall_video.make_program(session.document, stage, root, options={**tv_plan.OPTIONS}, sharp=2 / 3)
        found.append(program.frame(next(s.start for s in program.segments if s.kind == "leitura")))
    board = Image.new("RGB", (1600, 304 * len(found)), "white")
    for place, image in enumerate(found):
        board.paste(image.resize((1600, 300), Image.Resampling.LANCZOS), (0, 304 * place))
    board.save(root / "tela-124-tv-poucas.png")

    # A janela do Estúdio com etiqueta em pé, etiqueta com filete e plaqueta clara.
    turn = iter(("fds-ofertao", "ofertas-bebidas", "ano-novo"))
    for campaign in turn:
        document = flyer(campaign, 14).document
        render_png(document, root / f"b124-{campaign}.png", target_width=1080)

        def grab(name=campaign) -> None:
            windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow") and w.isVisible()]
            if not windows:
                failures.append(f"janela não abriu: {name}")
            else:
                windows[0].grabWindow().save(str(root / f"tela-124-estudio-{name}.png"))
                windows[0].close()
            app.quit()
        QTimer.singleShot(4500, grab)
        qt_host.launch_qt_quick_editor(document, graphics_api="software")
    print("falhas:", failures or "nenhuma")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
