#!/usr/bin/env python3
"""O recorte automático no Estúdio de verdade (Beta 1.30): a foto entra com fundo e a janela mostra o que acontece."""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PRODUCTS = (("ACÉM BOVINO", 33.86), ("SALSICHA", 8.66), ("CARNE MOÍDA", 29.63), ("PATINHO BOVINO", 42.87), ("PÉ DE FRANGO", 12.86), ("MOCOTÓ", 17.76))


def with_background(cut: Path, ground, target: Path) -> Path:
    """A foto como viria da internet ou do celular: o produto em cima de um fundo, com sombra."""
    from PIL import Image, ImageFilter
    product = Image.open(cut).convert("RGBA")
    product.thumbnail((700, 700))
    size = (product.width + 160, product.height + 160)
    image = Image.new("RGB", size, ground) if isinstance(ground, tuple) else Image.open(ground).convert("RGB").resize(size)
    shadow = Image.new("L", size)
    shadow.paste(product.getchannel("A").point(lambda v: v * 2 // 5), (92, 100))
    image.paste((0, 0, 0), mask=shadow.filter(ImageFilter.GaussianBlur(14)))
    image.paste(product, (80, 80), product)
    image.save(target, quality=90)
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PIL import Image
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_cutout, qt_host
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    assert product_cutout.available(), "Baixe os modelos com tools/fetch_cutout_model.py"
    app = QGuiApplication.instance() or QGuiApplication(["render-130"])
    assets = Path(product_cutout.__file__).parents[1] / "assets"
    photos = sorted((assets / "product_bank" / "images").glob("*.webp"))
    random.Random(8).shuffle(photos)
    scenes = sorted((assets / "flyer_gallery").glob("background*.webp"))
    grounds = [(255, 255, 255), (246, 246, 246), (225, 40, 44), (250, 205, 30), *(scenes[n % len(scenes)] for n in (0, 5, 9, 14)), (255, 255, 255), scenes[3 % len(scenes)], (40, 120, 200), scenes[7 % len(scenes)]]
    before, after, spent = [], [], []
    for index, ground in enumerate(grounds):  # folha de prova: com fundo em cima, sem fundo embaixo
        source = with_background(photos[index], ground, root / f"entrada-{index}.jpg")
        start = time.perf_counter()
        made = product_cutout.cut_photo(source)
        spent.append(time.perf_counter() - start)
        for sheet, path in ((before, source), (after, made.path)):
            picture = Image.new("RGBA", (300, 300), (20, 92, 60, 255))
            tile = Image.open(path).convert("RGBA")
            tile.thumbnail((290, 290))
            picture.alpha_composite(tile, ((300 - tile.width) // 2, (300 - tile.height) // 2))
            sheet.append(picture)
    proof = Image.new("RGB", (1800, 1200))
    for index in range(12):
        x, y = index % 6 * 300, index // 6 * 600
        proof.paste(before[index].convert("RGB"), (x, y))
        proof.paste(after[index].convert("RGB"), (x, y + 300))
    proof.save(root / "fundo-130-prova.png")
    print("segundos por foto:", [round(value, 1) for value in spent], "processadores:", os.cpu_count())

    rows = []
    for index, (name, price) in enumerate(PRODUCTS):
        found = find_bank_photo(name)
        path = with_background(Path(str(found["path"])), scenes[index % len(scenes)] if index % 2 else (255, 255, 255), root / f"produto-{index}.jpg")
        rows.append({"id": str(index), "code": f"T{index}", "name": name, "price": price, "unit": "KG", "image_path": str(path)})
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = rows
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-acougue", "city": "nova-ponte", "date": "21 A 23/12/2026"})
    assert result.ok, result.message
    bridges = []
    original = qt_host.photo_slots

    def watched(base, host):
        made = original(base, host)

        class Watched(made):
            def __init__(self, *args) -> None:
                super().__init__(*args)
                bridges.append((self, host))
        return Watched
    qt_host.photo_slots = watched
    state = {"step": 0, "since": time.perf_counter()}
    loose = root / "entrada-6.jpg"

    def shoot(name: str) -> None:
        for _ in range(40):
            app.processEvents()
        window = next(item for item in QGuiApplication.topLevelWindows() if hasattr(item, "grabWindow"))
        window.grabWindow().save(str(root / f"fundo-130-tela-{name}.png"))

    def tick() -> None:
        if not bridges or not any(hasattr(item, "grabWindow") for item in QGuiApplication.topLevelWindows()):
            return
        bridge, host = bridges[0]
        waited = time.perf_counter() - state["since"]
        if waited > 240:
            raise SystemExit("O recorte no Estúdio não terminou.")
        if bridge._cutouts.waiting or waited < 5:
            return
        step, state["step"], state["since"] = state["step"], state["step"] + 1, time.perf_counter()
        if step == 0:
            shoot("1-com-fundo")
            bridge._cut_catalog()  # o que acontece quando a planilha é aberta no Estúdio
        elif step == 1:
            shoot("2-sem-fundo")
            answer = json.loads(bridge.dispatch(json.dumps({"name": "add_image", "source": loose.as_uri(), "x": 540, "y": 1000})))
            state["node"] = answer["payload"]["node_id"]
            shoot("3-solta-na-hora")
        elif step == 2:
            assert bridge.photoHasBackgroundCopy(state["node"]), "A imagem solta não foi recortada: " + bridge._status
            shoot("4-solta-sem-fundo")
            bridge.restoreBackground(state["node"])
            shoot("5-fundo-devolvido")
        else:
            node = host.session.page.node(state["node"])
            assert node.metadata["bound_image_source"].endswith(".jpg") and not bridge.photoHasBackgroundCopy(state["node"])
            sources = {item["image_path"] for item in host.session.document.metadata["products"]}
            assert all(value.endswith(".png") for value in sources), sources
            timer.stop()
            app.quit()

    timer = QTimer()
    timer.setInterval(500)
    timer.timeout.connect(tick)
    timer.start()
    qt_host.launch_qt_quick_editor(session.document, graphics_api="software")
    assert state["step"] == 4, state
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
