#!/usr/bin/env python3
"""Montar encarte e a escolha por tipo, com a janela de verdade (Beta 1.37)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROWS = (
    ("OFERTAS DE NATAL", ("PANETTONE", "ARROZ TIO JOAO 5KG", "FEIJAO CARIOCA 1KG", "AZEITE GALLO 500ML", "LEITE CONDENSADO MOCA", "CREME DE LEITE",
                          "REFRIGERANTE COCA COLA 2L", "CHOCOLATE LACTA", "UVA PASSA", "MACARRAO", "MOLHO DE TOMATE", "OLEO DE SOJA")),
    ("OFERTA DAS CERVEJAS", ("CERVEJA SKOL LATA 350ML", "CERVEJA BRAHMA LATA 350ML", "CERVEJA HEINEKEN 330ML", "CERVEJA AMSTEL 350ML", "CERVEJA ORIGINAL 600ML")),
    ("OFERTAS DA LIMPEZA", ("DETERGENTE YPE 500ML", "SABAO EM PO OMO 1,6KG", "AMACIANTE DOWNY 500ML")),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["render-137"])
    document = GraphicsDocument()
    document.metadata["products"] = [
        {"id": f"{n}-{i}", "code": f"{n}{i}", "name": name, "price": 4.98 + i, "unit": "UN",
         **({"image_path": str(found["path"])} if (found := find_bank_photo(name)) else {}),
         "metadata": {"section": title, "section_number": n}}
        for n, (title, names) in enumerate(ROWS) for i, name in enumerate(names)]

    def child(window, name):
        return window.findChild(QObject, name)

    def pick(window, group):
        dialog, picker = child(window, "autoPromotionDialog"), child(window, "themePicker")
        sections = window.property("autoSections")
        first = (sections.toVariant() if hasattr(sections, "toVariant") else sections)[0]
        dialog.setProperty("pickingKey", first["key"])
        picker.setProperty("title", f"Encarte para {first['label']}")
        picker.setProperty("group", group)
        dialog.setProperty("picking", True)

    def dark(window):
        from PySide6.QtQml import QQmlEngine
        QQmlEngine.contextForObject(window).contextProperty("sceneBridge").setUiTheme("dark")

    def back(window):
        child(window, "themeSearch").setProperty("text", "")
        child(window, "autoPromotionDialog").setProperty("picking", False)

    steps = iter((
        ("", lambda w: (w.resize(1600, 950), QMetaObject.invokeMethod(w, "previewAutoPromotion"))),
        ("1-janela", lambda w: None),
        ("2-terca-verde", lambda w: pick(w, "Terça Verde")),
        ("3-datas", lambda w: child(w, "themePicker").setProperty("group", "Datas e festas")),
        ("4-busca", lambda w: child(w, "themeSearch").setProperty("text", "natal")),
        ("5-opcoes", lambda w: (back(w), child(w, "autoPromotionDialog").setProperty("moreOptions", True))),
        ("6-inteiro", lambda w: (child(w, "autoPromotionDialog").setProperty("moreOptions", False), w.setProperty("autoBySection", False))),
        ("7-pequena", lambda w: (w.setProperty("autoBySection", True), w.resize(1100, 680))),
        ("8-pequena-escolha", lambda w: pick(w, "Açougue")),
        ("9-escuro-escolha", lambda w: (w.resize(1600, 950), dark(w))),
        ("9-escuro-janela", back),
    ))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        name, change = next(steps, ("fim", None))
        if change is None:
            timer.stop()
            app.quit()
            return
        change(windows[0])

        def grab() -> None:
            if name:
                windows[0].grabWindow().save(str(root / f"escolher-137-{name}.png"))
        QTimer.singleShot(1500, grab)

    timer = QTimer()
    timer.setInterval(2500)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
