"""Encartes fiéis: medidas e textos conferidos contra os PNG originais do SR."""
from __future__ import annotations

import pytest

from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.item_slots import set_reference_price_mode
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.reference_flyers import (
    CAMPAIGN_STYLE, LAYOUTS, fit_name, missing_price_products, reference_campaign_assets, suggest_campaign,
)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _products(count, **extra):
    return [{"id": f"P{i}", "code": f"P{i}", "name": f"PRODUTO {i}", "price": f"{i + 2},99", "unit": "KG", **extra}
            for i in range(count)]


def _build(products, **command):
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = products
    router = GraphicsCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", **command})
    assert result.ok, result.message
    return session, router, result


def _texts(page, slot):
    return {role: page.node(node_id).text for role, node_id in slot.node_by_role.items()
            if role != "image" and page.node(node_id).visible}


def test_every_campaign_has_verified_original_art():
    available = {(a["campaign_id"], a["kind"]) for a in reference_campaign_assets()}
    assert {(c, "background") for c in CAMPAIGN_STYLE} <= available
    assert {(c, "seal") for c in ("terca-verde", "quarta-cafe", "quinta-file")} <= available


@pytest.mark.parametrize("count", list(range(1, 27)))
def test_every_product_appears_once_inside_the_page_and_undo_restores(count):
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(count)
    router = GraphicsCommandRouter(session)
    before = session.document.to_dict()
    assert router.dispatch({"name": "apply_reference_promotion"}).ok
    filled = [s.product_id for p in session.document.pages for s in p.slots.values()]
    assert sorted(filled) == sorted(p["id"] for p in _products(count))
    for page in session.document.pages:
        assert page.nodes, "página em branco sairia no PDF"
        for slot in page.slots.values():
            for role, node_id in slot.node_by_role.items():
                rect = page.node(node_id).rect
                assert rect.x >= -1 and rect.right <= page.width + 1, (count, role)
                assert rect.bottom <= page.height + 1, (count, role)
    assert router.dispatch({"name": "undo"}).ok
    assert session.document.to_dict() == before


def test_layouts_do_not_overlap_prices():
    for count, layout in LAYOUTS.items():
        assert layout.count == count
        session, _, _ = _build(_products(count))
        page = session.document.pages[0]
        plates = [n.rect for n in page.nodes.values() if n.name == "Plaqueta de preço"]
        for i, a in enumerate(plates):
            for b in plates[i + 1:]:
                assert not (a.x < b.right and b.x < a.right and a.y < b.bottom and b.y < a.bottom), count


def test_club_price_limit_and_unit_are_never_lost():
    product = {"id": "1", "name": "OLEO DE SOJA 900ML", "price": "7.5", "app_price": "6.99", "unit": "UN",
               "cpf_limit": "3"}
    for count in (1, 3, 7, 11):
        session, _, _ = _build([{**product, "id": str(i)} for i in range(count)])
        page = session.document.pages[0]
        for slot in page.slots.values():
            texts = _texts(page, slot)
            assert (texts["price_reais"], texts["price_cents"], texts["unit"]) == ("6", ",99", "UN")
            extra = slot.metadata["reference_extra"]
            shown = " ".join(page.node(extra[k]).text for k in ("info", "pill_text") if page.node(extra[k]).visible)
            second = "".join(page.node(extra[k]).text for k in ("second_label", "second_integer", "second_cents")
                             if page.node(extra[k]).visible)
            assert second == "NA PROMOÇÃO7,50" and "CLUBE" in shown and "LIMITE 3 UN POR CPF" in shown


def test_price_mode_one_uses_regular_price_and_returns():
    session, _, _ = _build([{"id": "1", "name": "CAFÉ", "price": "20", "app_price": "18.5", "unit": "UN"}])
    page = session.document.pages[0]
    slot = next(iter(page.slots.values()))
    set_reference_price_mode(session, [slot.id], "one")
    assert _texts(page, slot)["price_reais"] == "20"
    set_reference_price_mode(session, [slot.id], "auto")
    assert _texts(page, slot)["price_reais"] == "18"


def test_legacy_single_slot_keeps_club_price_in_automatic_layout():
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(6, app_price="1,49")
    assert GraphicsCommandRouter(session).dispatch({"name": "apply_auto_promotion"}).ok
    page = session.document.pages[1]
    for slot in page.slots.values():
        assert page.node(slot.node_by_role["price_reais"]).text == "1"
        assert slot.metadata["limpeza_blue_price_mode"] == "two"


def test_city_and_date_are_editable_text():
    session, router, _ = _build(_products(2), city="santa-juliana", date="16/12/2026")
    page = session.document.pages[0]
    assert "SANTA JULIANA" in page.node(page.metadata["campaign_city_node"]).text
    assert page.node(page.metadata["campaign_date_node"]).text == "16/12/2026"
    assert router.dispatch({"name": "set_reference_city", "city": "nova-ponte"}).ok
    assert "NOVA PONTE" in page.node(page.metadata["campaign_city_node"]).text


def test_resize_keeps_type_proportional_to_the_slot():
    session, _, _ = _build(_products(1))
    page = session.document.pages[0]
    slot = next(iter(page.slots.values()))
    node = page.node(slot.node_by_role["price_reais"])
    root = page.node(slot.metadata["root_node_id"])
    ratio, size = node.style["font_size"] / node.transform.height, node.style["font_size"]
    r = root.rect
    session.resize_node(root.id, x=r.x, y=r.y, width=r.width / 2, height=r.height / 2)
    assert node.style["font_size"] == pytest.approx(size / 2)
    assert node.style["font_size"] / node.transform.height == pytest.approx(ratio)


def test_scene_round_trip():
    session, _, _ = _build(_products(11))
    data = session.document.to_dict()
    assert GraphicsDocument.from_dict(data).to_dict() == data


def test_missing_price_is_reported():
    session, _, result = _build([{"id": "1", "name": "ARROZ", "unit": "UN"}, *_products(1)])
    assert result.payload["missing_price"] == ["ARROZ"]
    assert missing_price_products(session.document) == ["ARROZ"]


@pytest.mark.parametrize("names,source,expected", [
    (["ARROZ 5KG", "FEIJÃO 1KG"], "ofertas.xlsx", "ofertas-especiais"),
    (["DETERGENTE LIMÃO", "SABÃO DE COCO", "AMACIANTE"], "ofertas.xlsx", "ofertas-especiais"),
    (["CALDO DE FRANGO", "RAÇÃO CARNE"], "ofertas.xlsx", "ofertas-especiais"),
    (["MAÇÃ NACIONAL", "MANGA PALMER", "CENOURA"], "ofertas.xlsx", "terca-verde"),
    (["MAÇÃ DO PEITO NOVILHA", "ACÉM BOVINO"], "ofertas.xlsx", "quinta-file"),
    (["PÃO FRANCÊS", "BOLO DE CENOURA"], "ofertas.xlsx", "quarta-cafe"),
    (["ARROZ"], r"C:\\planilhas\\Quinta Filé.xlsx", "quinta-file"),
])
def test_campaign_suggestion(names, source, expected):
    assert suggest_campaign([{"name": n} for n in names], source) == expected


def test_names_break_like_the_originals():
    assert fit_name("BIFÃO PARA CHURRASCO", 289, (59, 41, 27))[0] == ["BIFÃO PARA", "CHURRASCO"]
    assert fit_name("VAGEM", 289, (59, 41, 27))[0] == ["VAGEM"]


def test_spreadsheet_units_prices_and_cover_sheet(tmp_path):
    from openpyxl import Workbook

    from srstudio.importers.excel.reader import ExcelImporter
    for header in ("PREÇO VENDA", "VALOR", "PREÇO OFERTA", "PREÇO POR"):
        book = Workbook()
        book.active.append(["RESUMO DA SEMANA"])
        sheet = book.create_sheet("Ofertas")
        sheet.append(["CÓDIGO", "PRODUTO", header, "UNIDADE"])
        sheet.append([1, "FEIJÃO CARIOCA 1KG", 8.99, "PCT 1KG"])
        sheet.append([2, "COSTELA", 29.9, "KG"])
        path = tmp_path / "ofertas.xlsx"
        book.save(path)
        result = ExcelImporter().import_file(path)
        assert [p["unit"] for p in result.products] == ["UN", "KG"]
        assert not [i for i in result.issues if i.field == "price"], header


def test_editor_dialog_uses_the_faithful_builder():
    from pathlib import Path

    import srstudio.graphics2.qt_host as host
    qml = (Path(host.__file__).with_name("qml") / "GraphicsEditor.qml").read_text(encoding="utf-8")
    assert '"name":"preview_reference_promotion"' in qml
    assert '"name":"apply_reference_promotion"' in qml


def _ink(image, box, background, tolerance=110):
    x0, y0, x1, y1 = box
    xs, ys = [], []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if max(abs(a - b) for a, b in zip(image.getpixel((x, y)), background)) > tolerance:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def test_qt_output_matches_ink_measured_on_the_original_flyer(tmp_path):
    """Caixas de tinta medidas no PNG oficial da Terça Verde de 13/10/2026."""
    pytest.importorskip("PySide6")
    from PIL import Image

    from srstudio.graphics2.qt_renderer import render_pdf, render_png
    names = ("MAÇÃ NACIONAL 7,84 KG", "BANANA TERRA 5,68 KG", "CENOURA 3,54 KG", "COCO VERDE 3,87 UN",
             "ABACAXI 6,99 UN", "LIMAO 9,83 KG", "BATATA INGLESA 4,93 KG", "BATATA DOCE 3,42 KG",
             "REPOLHO VERDE 2,83 KG", "ABACATE 3,87 KG", "MANGA 3,99 KG")
    products = []
    for i, row in enumerate(names):
        name, price, unit = row.rsplit(" ", 2)
        products.append({"id": str(i), "name": name, "price": price, "unit": unit})
    session, _, _ = _build(products, campaign_id="terca-verde", city="santa-juliana", date="13/10/2026")
    output = render_png(session.document, tmp_path / "terca.png", target_width=1080).output
    image = Image.open(output).convert("RGB")
    assert image.size == (1080, 1350)
    green = (10, 96, 4)
    measured = {  # região de busca -> caixa no original
        (290, 635, 362, 750): (304, 648, 351, 739),
        (228, 670, 278, 728): (234, 677, 272, 718),
        (930, 940, 985, 1025): (937, 948, 977, 1021),
        (875, 960, 920, 1010): (882, 972, 913, 1004),
        (92, 1226, 126, 1280): (96, 1230, 120, 1270),
    }
    for region, expected in measured.items():
        found = _ink(image, region, green)
        assert all(abs(a - b) <= 3 for a, b in zip(found, expected)), (region, found, expected)
    report = render_pdf(session.document, tmp_path / "terca.pdf", dpi=96)
    assert report.ok and report.pages == 1


def test_letter_spacing_does_not_depend_on_export_resolution(tmp_path):
    """O Qt multiplicava o espaçamento pelo DPI do arquivo e colava as letras."""
    pytest.importorskip("PySide6")
    from PIL import Image

    from srstudio.graphics2.qt_renderer import render_png
    session, _, _ = _build([{"id": "1", "name": "ACÉM BOVINO", "price": "32,48", "unit": "KG"}],
                           campaign_id="quarta-cafe")
    page = session.document.pages[0]
    node = page.node(next(iter(page.slots.values())).node_by_role["name"])
    widths = []
    for dpi in (96, 300):
        path = render_png(session.document, tmp_path / f"{dpi}.png", target_width=1080, dpi=dpi).output
        box = (int(node.transform.x), int(node.transform.y) + 8, int(node.rect.right), int(node.rect.bottom) - 6)
        left, _, right, _ = _ink(Image.open(path).convert("RGB"), box, (255, 255, 255))
        widths.append(right - left)
    assert abs(widths[0] - widths[1]) <= 1, widths


def test_five_and_six_products_fill_the_page_instead_of_two_loose_rows():
    for count, cards in ((5, 1), (6, 2)):
        session, _, _ = _build(_products(count))
        styles = [slot.metadata["reference_style"] for slot in session.document.pages[0].slots.values()]
        assert sorted(styles) == ["card"] * cards + ["strip"] * 3 + ["tag"]
