#!/usr/bin/env python3
"""Aba TV: todos os layouts com ofertas de dois preços (Clube e promoção) e limite por CPF."""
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
    parser.add_argument("--fake-qt", action="store_true", help="sem PySide6: fundo liso no lugar da página da campanha")
    root = parser.parse_args().output_dir.resolve()
    fake = "--fake-qt" in sys.argv
    root.mkdir(parents=True, exist_ok=True)
    for key in ("APPDATA", "LOCALAPPDATA"):
        os.environ[key] = str(root / "casa108")
    from openpyxl import Workbook
    from PIL import Image

    from srstudio.graphics2 import product_bank, tv_plan, wall_export
    from srstudio.graphics2 import wall_video as video
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.tv_layouts import LAYOUTS
    if fake:
        sys.path.insert(0, str(ROOT / "tests"))
        import pytest
        from test_wall_beta99 import fake_drawing
        patch = pytest.MonkeyPatch()
        fake_drawing(patch)
    else:
        from PySide6.QtGui import QGuiApplication
        _app = QGuiApplication.instance() or QGuiApplication(["beta108"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:11]
    book = Workbook()
    sheet = book.active
    sheet.append(["OFERTA QUINTA FILÉ SANJU 18/12/2026"])
    sheet.append(["CODIGO", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE"])
    for number, name in enumerate(picked):
        # Metade com Clube e promoção; algumas com limite por CPF; uma só com o preço.
        club = round(24.9 + number - 2.0, 2) if number % 2 == 0 else None
        sheet.append([500 + number, ("KG", "UN")[number % 2], name, 39.9 + number, 24.9 + number, club, (2, None, 3)[number % 3]])
    book.save(root / "planilha.xlsx")
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    assert router.dispatch({"name": "import_product_catalog", "path": str(root / "planilha.xlsx")}).ok
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "18/12/2026", "model": "original"})
    assert result.ok, result.message
    walls = tv_plan.plan_walls(session.document)
    items = [item for wall in walls for item in wall.items]
    failures: list[str] = []
    bank = video.preview_bank()
    for layout in LAYOUTS:
        wall = wall_export.Wall(walls[0].page, items[: LAYOUTS[layout].most], layout=layout)
        cast = video.Cast(session.document, [wall], video.Stage((2880, 540)), root, bank=bank, sharp=1 / 2)
        texts = [cast.texts(0, place) for place in range(len(wall.items))]
        if not any(t["promo"] for t in texts) or not any(t["limit"] for t in texts):
            failures.append(f"{layout}: sem Clube ou limite nos textos")
        image = wall_export.compose(cast.scene(0)).convert("RGB")
        image.save(root / f"tv-{layout}.jpg", quality=86)
        giant = cast.giant(0, 0)
        board = Image.new("RGB", video.Stage((2880, 540)).size)
        for sprite in (giant.digits,):
            board.paste(sprite.image, (round(sprite.x - sprite.image.width / 2), round(sprite.y - sprite.image.height / 2)), sprite.image)
    board.save(root / "tv-gigante-preco.jpg", quality=86)
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
