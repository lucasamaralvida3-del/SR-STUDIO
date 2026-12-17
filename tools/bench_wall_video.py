#!/usr/bin/env python3
"""Mede onde vai o tempo da gravação do painel: preparar, desenhar, converter a cor e comprimir."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def flyer(products: int = 11):
    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    rows = []
    for name in names[:: max(1, len(names) // products)][:products]:
        found = product_bank.find_bank_photo(name)
        rows.append({"id": str(len(rows)), "code": f"E{len(rows)}", "name": name, "original_name": name, "price": 5 + len(rows) * 1.37,
                     "unit": ("KG", "UN")[len(rows) % 2], "image_path": str(found["path"]) if found else ""})
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = rows
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana",
                                                      "date": "17/12/2026", "model": "grade"})
    assert result.ok, result.message
    return session.document


def main() -> int:
    home = tempfile.mkdtemp(prefix="sr-bench-")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = home
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication(["bench"])
    import av

    from srstudio.graphics2 import wall_video as v
    from srstudio.graphics2.tv_motion import Stage
    import collections

    from srstudio.graphics2 import video_export as ve
    document = flyer()
    spent = collections.Counter()

    def timed(owner, name, label):
        real = getattr(owner, name)

        def run(*args, **kw):
            began = time.perf_counter()
            try:
                return real(*args, **kw)
            finally:
                spent[label] += time.perf_counter() - began
        setattr(owner, name, run)
    from srstudio.graphics2.tv_styles import Program
    timed(Program, "frame", "desenhar")
    timed(ve.Mp4Writer, "prepare", "converter")
    timed(ve.Mp4Writer, "write", "comprimir")
    timed(ve.Mp4Writer, "close", "fechar")
    timed(ve.Queued, "write", "esperar a fila")
    for name in ("_act", "ground", "_picture", "giant", "solo"):
        timed(v.Cast, name, "peça " + name)
    normal = ve.drawn_together
    for workers in (1, 2, 4):
        v.drawn_together = lambda total, draw, same=None, w=workers: normal(total, draw, same, w)
        spent.clear()
        started = time.perf_counter()
        v.export_wall_video(document, Path(home) / "painel.mp4")
        print("gravação", workers, "linhas", round(time.perf_counter() - started, 1), "s", {k: round(x, 1) for k, x in spent.items()})
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
