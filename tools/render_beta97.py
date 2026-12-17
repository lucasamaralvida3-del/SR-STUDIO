#!/usr/bin/env python3
"""Telas da TV, destaque da página e janela "O que mudou na planilha", com o Qt real."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PIL import Image
    from PySide6.QtCore import QMetaObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.tv_export import export_tv
    app = QGuiApplication.instance() or QGuiApplication(["beta97"])
    import json
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]

    def flyer(campaign: str, category: str, count: int, **extra):
        picked = [name for name in names if category_of_name(name) == category][:count + 1]
        session = GraphicsSession(GraphicsDocument())
        rows = [{"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": (12.89, 45.90, 7.48, 29.90)[i % 4],
                 "retail_price": (15.90, 49.90, 12.90, 34.90)[i % 4], "unit": "KG", "image_path": str(product_bank.find_bank_photo(name)["path"])}
                for i, name in enumerate(picked)]
        session.document.metadata["products"] = rows[:count]
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign,
                                                          "city": "santa-juliana", "date": "17/12/2026", "model": "original", **extra})
        assert result.ok, result.message
        return session, rows

    sample = None
    for campaign, category, count in (("quinta-file", "acougue", 9), ("ofertas-limpeza", "limpeza", 4), ("terca-verde", "hortifruti", 3),
                                      ("ofertas-bebidas", "bebidas", 1), ("muito-economia", "cesta", 7)):
        session, rows = flyer(campaign, category, count)
        sample = sample or (session, rows)
        with tempfile.TemporaryDirectory() as temporary:
            folder, _count = export_tv(session.document, Path(temporary))
            for path in sorted(folder.glob("*.jpg")):
                Image.open(path).save(root / f"tv-{campaign}-{path.name[:2]}.png")
            if campaign == "quinta-file":
                shutil.copy2(folder / "Abrir na TV.html", root / "tv.html")
    # Vídeo da primeira campanha: uma folha com os quadros, para conferir o movimento.
    import av

    from srstudio.graphics2.video_export import export_video
    for video_format in ("status", "feed"):
        video, seconds = export_video(sample[0].document, root / video_format, video_format=video_format)
        print("video", video_format, round(seconds, 1), "s", video.stat().st_size)
        with av.open(str(video)) as container:
            stream = container.streams.video[0]
            print("codec", stream.codec_context.name, stream.codec_context.pix_fmt, stream.width, stream.height, stream.average_rate)
            pictures = [frame.to_image() for number, frame in enumerate(container.decode(stream)) if number % 11 == 0]
        size = (200, round(200 * pictures[0].height / pictures[0].width))
        sheet = Image.new("RGB", (size[0] * 9, size[1] * -(-len(pictures) // 9)))
        for number, picture in enumerate(pictures):
            sheet.paste(picture.resize(size), (number % 9 * size[0], number // 9 * size[1]))
        sheet.save(root / f"tv-video-{video_format}.png")
        if video_format == "status":
            pictures[min(len(pictures) - 1, 14)].save(root / "tv-video-quadro.png")
    # A planilha nova que o SR Studio deixou esperando: um preço, um nome, um que entrou e um que saiu.
    session, rows = sample
    new = [dict(row) for row in rows]
    new[1]["price"] = 39.90
    new[2].update(name=new[2]["name"] + " ESPECIAL", original_name=new[2]["original_name"] + " ESPECIAL")
    session.document.metadata["pending_products"] = new[:4] + new[5:]
    steps = iter(("tela-planilha", "tela-destaque", "tela-exportar", "tela-video", "tela-pedir"))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        name = next(steps, None)
        if name is None:
            timer.stop()
            app.quit()
            return
        if name == "tela-destaque":
            QMetaObject.invokeMethod(windows[0], "confirmPriceUpdate", Qt.DirectConnection)
            windows[0].setProperty("keepPageArt", True)
            windows[0].setProperty("studioSection", 2)
        if name == "tela-exportar":
            windows[0].setProperty("studioSection", 0)
            QMetaObject.invokeMethod(windows[0], "openExport", Qt.DirectConnection)
            windows[0].setProperty("exportFormat", "tv")
        if name == "tela-video":
            windows[0].setProperty("exportFormat", "video")
        if name == "tela-pedir":
            from PySide6.QtCore import Q_ARG, QObject
            windows[0].findChild(QObject, "exportDialog").setProperty("visible", False)
            QMetaObject.invokeMethod(windows[0], "openTalk", Qt.DirectConnection)
            QMetaObject.invokeMethod(windows[0], "sendTalk", Qt.DirectConnection,
                                     Q_ARG("QVariant", "muda o fundo para churrasco, acém a 19,90 e destaca o bacon"), Q_ARG("QVariant", {}))
        for _ in range(60):
            app.processEvents()
        windows[0].grabWindow().save(str(root / f"{name}.png"))

    timer = QTimer()
    timer.setInterval(5000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
