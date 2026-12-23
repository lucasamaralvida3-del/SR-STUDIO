#!/usr/bin/env python3
"""Fotografa todas as partes do Estúdio e compara duas versões do código, ponto a ponto.

    python tools/compare_editor_screens.py fotos --output-dir depois [--source outra/copia/src]
    python tools/compare_editor_screens.py comparar antes depois

Serve para mexer na organização das telas sem mudar o que aparece. Também guarda os avisos do Qt.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("CAFÉ 3 CORAÇÕES 500G", "ARROZ SMART 5KG", "LEITE CAMPONESA 1L INTEGRAL", "ROSQUINHA FLAMBOYANT COCO 600G", "ACÉM", "PRODUTO SEM FOTO XYZ 1KG")
# Nome da foto e o que fazer antes dela, na linguagem das telas.
STEPS = (
    ("vazio", "studioSection = 0"),
    ("produtos", "@flyer"),
    ("produto-sem-foto", "showProductImageReview = true"),
    ("banco", "refreshImageBank(); imageBankShowAll = true"),
    ("banco-uma", "bankReviewConfirm.open()"),
    ("banco-varias", "bankReviewConfirm.close(); bankBatchConfirm.open()"),
    ("cartoes", "bankBatchConfirm.close(); showProductImageReview = false; studioSection = 1"),
    ("modelos", "studioSection = 2"),
    ("textos", "studioSection = 4"),
    ("formas", "studioSection = 5"),
    ("fundo", "studioSection = 6"),
    ("conferir", "studioSection = 0; showCheck = true"),
    ("avancado", "@name"),
    ("avancado-preco", "@price"),
    ("avancado-foto", "@image"),
    ("escrever", "showAdvancedPanel = false; openTalk()"),
    ("exportar-jpg", 'talkPopup.close(); openExport()'),
    ("exportar-pdf", 'exportFormat = "pdf"'),
    ("exportar-tv", 'exportFormat = "tv"'),
    ("exportar-video", 'exportFormat = "video"'),
    ("precos", "exportDialog.close(); priceUpdateDialog.open()"),
    ("montar", "priceUpdateDialog.close(); previewAutoPromotion()"),
    ("escuro", "@dark"),
    ("escuro-modelos", "autoPromotionDialog.close(); studioSection = 2"),
    ("escuro-conferir", "studioSection = 0; showCheck = true; showAdvancedPanel = true"),
    ("escuro-exportar", "showCheck = false; openExport()"),
)


def take(folder: Path, source: Path, dark: bool) -> int:
    sys.path.insert(0, str(source))
    root = folder.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import Q_ARG, QMetaObject, QTimer, qInstallMessageHandler
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlExpression, qmlContext

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor

    if dark:
        from srstudio.settings.store import SettingsStore
        SettingsStore().update(theme="dark")
    warnings: list[str] = []
    qInstallMessageHandler(lambda _kind, _context, text: warnings.append(text.replace(str(source), "").replace(source.as_posix(), "")))
    app = QGuiApplication.instance() or QGuiApplication(["comparar"])
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"L{i}", "name": name, "price": (3.99, 6.64, 8.73)[i % 3], "unit": "UN", "app_price": (3.79, None, 8.49)[i % 3],
         "image_path": str((product_bank.find_bank_photo(name) or {}).get("path", ""))} for i, name in enumerate(NAMES)]
    state = {"step": 0, "wait": 0}

    def node(role: str) -> str:
        return next(iter(session.page.slots.values())).node_by_role[role]

    def act(window, what: str) -> None:
        context = qmlContext(window)
        bridge = context.contextProperty("sceneBridge")

        def command(**payload) -> None:
            bridge.dispatch(json.dumps(payload))

        if what == "@flyer":
            command(name="apply_reference_promotion", campaign_id="quarta-cafe", model="original")
        elif what == "@dark":
            QMetaObject.invokeMethod(bridge, "setUiTheme", Q_ARG(str, "dark"))
        elif what.startswith("@"):
            window.setProperty("showCheck", False)
            window.setProperty("showAdvancedPanel", True)
            command(name="select", node_id=node({"@name": "name", "@price": "price_reais", "@image": "image"}[what]))
        else:
            expression = QQmlExpression(context, window, "{ " + what + " }")
            expression.evaluate()
            if expression.hasError():
                warnings.append(f"PASSO {what}: {expression.error().toString()}")

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow") and w.isVisible()]
        if not windows:
            return
        window = windows[0]
        if state["wait"]:
            state["wait"] -= 1
            if state["wait"] == 0:
                window.grabWindow().save(str(root / f"{state['step']:02d}-{STEPS[state['step'] - 1][0]}.png"))
            return
        if state["step"] == len(STEPS):
            timer.stop()
            app.quit()
            return
        act(window, STEPS[state["step"]][1])
        state["step"] += 1
        state["wait"] = 4

    timer = QTimer()
    timer.setInterval(500)
    timer.timeout.connect(tick)
    timer.start()
    try:
        launch_qt_quick_editor(session.document, graphics_api="software")
    except RuntimeError:
        print("\n".join(warnings[:30]))
        raise
    (root / "avisos.txt").write_text("\n".join(warnings) + "\n", encoding="utf-8")
    print("fotos", len(list(root.glob("*.png"))), "avisos", len(warnings))
    return 0


def compare(before: Path, after: Path) -> int:
    from PIL import Image, ImageChops

    changed = 0
    for old in sorted(before.glob("*.png")):
        new = after / old.name
        if not new.is_file():
            print("FALTA", old.name)
            changed += 1
            continue
        a, b = (Image.open(path).convert("RGB") for path in (old, new))
        if a.size != b.size:
            print("TAMANHO", old.name, a.size, b.size)
            changed += 1
            continue
        delta = ImageChops.difference(a, b).convert("L").point(lambda value: 255 if value > 12 else 0)
        points = delta.histogram()[255]
        if points > 40:  # sobra para a borda suave de uma letra
            changed += 1
            print("MUDOU", old.name, points, delta.getbbox())
        else:
            print("igual", old.name)
    seen = set((before / "avisos.txt").read_text(encoding="utf-8").splitlines())
    fresh = [line for line in (after / "avisos.txt").read_text(encoding="utf-8").splitlines() if line not in seen]
    print("avisos novos:", len(fresh))
    for line in list(dict.fromkeys(fresh))[:40]:
        print("AVISO", line[:300])
    return 1 if changed else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    shots = modes.add_parser("fotos")
    shots.add_argument("--output-dir", type=Path, required=True)
    shots.add_argument("--source", type=Path, default=ROOT / "src")
    shots.add_argument("--dark", action="store_true", help="abre o Estúdio já no escuro, como quem deixou assim")
    pair = modes.add_parser("comparar")
    pair.add_argument("before", type=Path)
    pair.add_argument("after", type=Path)
    args = parser.parse_args()
    return take(args.output_dir, args.source.resolve(), args.dark) if args.mode == "fotos" else compare(args.before, args.after)


if __name__ == "__main__":
    raise SystemExit(main())
