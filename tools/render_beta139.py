#!/usr/bin/env python3
"""A frase da validade em fundo claro, desenhada pelo Qt de verdade (Beta 1.39)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
THEMES = ("terca-verde", "quarta-cafe", "ofertas-especiais", "ofertas-bebidas", "hora-gelada-nova", "ofertas-fim-de-semana", "aniversario", "selecao-ofertas",
          "terca-verde-ano-novo", "quarta-cafe-ano-novo")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-139"])
    for theme in THEMES:
        for kind, date in (("um-dia", "30/12/2026"), ("periodo", "28 A 31/12/2026")):
            session = GraphicsSession(GraphicsDocument())
            session.document.metadata["products"] = [{"id": str(i), "code": f"T{i}", "name": f"PRODUTO {i} 500G", "price": 4.99 + i, "unit": "UN"} for i in range(5)]
            result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": theme, "city": "nova-ponte", "date": date})
            assert result.ok, result.message
            render_png(session.document, root / f"validade-139-{theme}-{kind}.png", target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
