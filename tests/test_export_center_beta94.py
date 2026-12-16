"""Exportar todas as páginas de uma vez, em PNG ou JPG, com a qualidade escolhida."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402
from test_photo_clearance import _flyer  # noqa: E402
from test_photo_direct_editing import _center, _errors, _item, _wait, editor  # noqa: E402, F401

from srstudio.graphics2 import export_center  # noqa: E402
from srstudio.graphics2.model import GraphicsDocument, GraphicsPage  # noqa: E402


def _document(*names, date="17/12/2026", city="santa-juliana") -> GraphicsDocument:
    document = GraphicsDocument()
    document.pages = []
    for name in names:
        page = GraphicsPage(name=name, width=1080, height=1350)
        page.metadata.update(campaign_date_display=date, campaign_city=city)
        document.pages.append(page)
    document.active_page_id = document.pages[0].id
    return document


def test_folder_and_file_names_are_readable() -> None:
    document = _document("Quinta Filé · 1", "Quinta Filé · 2")
    assert export_center.flyer_title(document) == "Quinta Filé 17-12-2026 Santa Juliana"
    assert export_center.page_file_names(document, [0, 1], ".jpg") == ["01 Quinta Filé 1.jpg", "02 Quinta Filé 2.jpg"]
    document = _document("Limpeza · 1", "Economia · 1", date="14 a 15/12/2026", city="")
    assert export_center.flyer_title(document) == "Encartes 14 a 15-12-2026"


@pytest.mark.parametrize(("raw", "clean"), [('a/b:c*?"<>|', "a-b-c"), ("  ", "Encarte"), ("con", "Encarte"), ("..", "Encarte")])
def test_names_are_valid_on_windows(raw, clean) -> None:
    assert export_center.clean_name(raw) == clean


def test_every_export_gets_its_own_folder(tmp_path) -> None:
    first = export_center.new_folder(tmp_path, "Quinta Filé")
    (first / "preco-antigo.jpg").write_bytes(b"x")
    second = export_center.new_folder(tmp_path, "Quinta Filé")
    assert second.name == "Quinta Filé (2)" and not list(second.iterdir())
    assert (first / "preco-antigo.jpg").exists()


@pytest.fixture
def qt():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    yield QGuiApplication.instance() or QGuiApplication([])


@pytest.mark.parametrize(("image_format", "name", "size"), [
    ("jpg", "social", (2160, 2700)), ("jpg", "alta", (3375, 4219)), ("png", "alta", (3375, 4219)), ("jpg", "maxima", (6750, 8438))])
def test_all_pages_come_out_in_the_chosen_size(tmp_path, qt, image_format, name, size) -> None:
    Image.MAX_IMAGE_PIXELS = None
    document = _document("Quinta Filé · 1", "Quinta Filé · 2")
    seen = []
    folder, reports = export_center.export_images(document, tmp_path, image_format=image_format, quality_name=name,
                                                  progress=lambda *step: seen.append(step[:2]))
    files = sorted(folder.iterdir())
    assert len(files) == len(reports) == 2 and seen == [(1, 2), (2, 2)]
    for file in files:
        with Image.open(file) as image:
            assert image.size == size and image.format == ("JPEG" if image_format == "jpg" else "PNG")


def test_huge_page_is_reduced_instead_of_failing(qt) -> None:
    page = GraphicsPage(name="Faixa", width=4000, height=4000)
    dpi = export_center.page_dpi(page, "maxima")
    assert dpi < 600 and (4000 * dpi / 96) ** 2 <= 100_000_000


def test_failure_in_the_middle_leaves_nothing_behind(tmp_path, qt, monkeypatch) -> None:
    from srstudio.graphics2 import export_output
    real, calls = export_output.export_jpeg, []

    def broken(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disco cheio")
        return real(*args, **kwargs)
    monkeypatch.setattr(export_output, "export_jpeg", broken)
    with pytest.raises(RuntimeError, match="disco cheio"):
        export_center.export_images(_document("A", "B"), tmp_path, image_format="jpg", quality_name="social")
    assert not list(tmp_path.iterdir())


def test_a_real_flyer_is_exported(tmp_path, qt) -> None:
    folder, reports = export_center.export_images(_flyer(11).document, tmp_path, image_format="jpg")
    assert len(reports) == len(list(folder.iterdir())) >= 1
    assert all(5_000 < Path(r.output).stat().st_size < 12_000_000 for r in reports)


def test_export_window_by_mouse(editor) -> None:  # noqa: F811
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest
    app, window, _bridge, problems, _engine = editor
    window.resize(1600, 950)
    _wait(app, 150)

    def click(name) -> None:
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, name)))
        _wait(app, 120)
    click("exportButton")
    _wait(app, 300)
    dialog = window.findChild(QObject, "exportDialog")
    assert dialog.property("visible")
    click("exportJpg")
    assert window.property("exportFormat") == "jpg"
    click("exportOneChoice")
    assert window.property("exportAll") is False
    click("exportAllChoice")
    click("exportMaxChoice")
    assert window.property("exportAll") is True and window.property("exportQuality") == "maxima"
    click("exportPdfChoice")
    assert not _item(window, "exportAllChoice").isVisible()
    dialog.setProperty("visible", False)
    window.setProperty("exportFormat", "png")
    window.setProperty("exportQuality", "alta")
    _wait(app, 200)
    assert not _errors(problems)
