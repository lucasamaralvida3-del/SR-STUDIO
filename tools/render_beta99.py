#!/usr/bin/env python3
"""Painel de 3 TVs com o Qt e o codificador reais: imagem parada, vídeo em 4K e a janela de exportar."""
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
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata99")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave99")
    import av
    from PIL import Image
    from PySide6.QtCore import QMetaObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_bank, wall_export, wall_video
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["beta99"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:11]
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
    for campaign, count in (("quinta-file", 11), ("terca-verde", 9), ("natal-economia", 6), ("quinta-file", 2)):
        started = time.time()
        folder, amount = wall_export.export_wall(flyer(campaign, count).document, root)
        with Image.open(sorted(folder.glob("*.png"))[0]) as image:
            print("painel", campaign, count, amount, image.size, round(time.time() - started, 1), "s")
            image.resize((1920, 360), Image.Resampling.LANCZOS).save(root / f"painel-{campaign}-{count}.png")
    session = flyer("quinta-file", 11)
    for style, moments in (("completa", (.45, 1.1, 2.4, 5.0, 12.5, 14.5)), ("gigante", (1.6, 5.0)), ("esteira", (.1, 4.0))):
        document = session.document if style != "gigante" else flyer("terca-verde", 3).document
        started = time.time()
        target, seconds = wall_video.export_wall_video(document, root / f"video-{style}.mp4", style=style)
        with av.open(str(target)) as opened:
            stream = opened.streams.video[0]
            shape = (stream.codec_context.name, stream.codec_context.pix_fmt, stream.width, stream.height, float(stream.average_rate))
            wanted = [round(moment * 30) for moment in moments]
            board = Image.new("RGB", (1280, 244 * len(wanted)))
            for number, frame in enumerate(opened.decode(stream)):
                if number in wanted:
                    board.paste(frame.to_image().resize((1280, 240)), (0, 244 * wanted.index(number)))
        board.save(root / f"quadros-{style}.png")
        print("video", style, shape, seconds, "s de vídeo em", round(time.time() - started), "s;", round(target.stat().st_size / 1e6, 1), "MB")
        if shape != ("h264", "yuv420p", 3840, 2160, 30.0):
            failures.append(f"{style}: {shape}")
        target.unlink()
    steps = iter(("painel", "animado"))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        step, window = next(steps, None), windows[0]
        if step is None:
            timer.stop()
            app.quit()
            return
        QMetaObject.invokeMethod(window, "openExport", Qt.DirectConnection)
        window.setProperty("exportFormat", "tv")
        window.setProperty("tvMode", step)
        for _ in range(80):
            app.processEvents()
        window.grabWindow().save(str(root / f"tela-exportar-{step}.png"))

    timer = QTimer()
    timer.setInterval(4000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
