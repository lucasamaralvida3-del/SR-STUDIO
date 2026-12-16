"""Nome igual ao da planilha, PNG leve, parênteses inteiros e unidade dentro da plaqueta."""
from __future__ import annotations

import os

import pytest
from PIL import Image
from test_flyer_check_beta91 import _built, _kinds, _slot
from test_sheet_sections_beta88 import HEADER, _sheet, isolated_home  # noqa: F401

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_check import check_flyer
from srstudio.graphics2.model import GraphicsDocument
from srstudio.posters.orthography import PosterOrthographyCorrector

ROWS = [(700 + i, "UN", name, 12.99, 8.44 + i, None) for i, name in enumerate(
    ("MANDIOCA SABOROSA PCT 1KG", "ARROZ MARCA 5KG", "CARNE MOIDA KG", "BACON FATIADO KG", "LOMBO SUINO KG"))]
BLOCKS = (("OFERTA QUINTA FILÉ SANJU 17/12/2026", HEADER, ROWS),)


@pytest.mark.parametrize("name", [
    "MANDIOCA SABOROSA PCT 1KG", "REFRESCO FRISCO 18G", "ENXAGUANTE BUCAL BIANCO 500ML", "BOLACHA RECHEADA 100G",
    "MOLHO DE PIMENTA 150ML", "FRUTAS SORTIDAS", "IOGURTE CEREJA", "RABANADA DOCE", "FRANGO DAGRANJA KG",
    "ACHOCOLATADO 3 CORACOES CHOCOLATTO 700G", "SABOR ADICIONAL", "FOLHAS DE LOURO", "VINHO RESERVADO 750ML",
])
def test_a_right_word_never_becomes_another_one(name) -> None:
    fixer = PosterOrthographyCorrector()
    assert fixer._key(fixer.correct(name)) == fixer._key(name)


def test_typing_mistakes_and_accents_are_still_fixed() -> None:
    fixer = PosterOrthographyCorrector()
    assert fixer.correct("CHCOOLATE PREMIUN") == "CHOCOLATE PREMIUM"
    assert fixer.correct("DETERGNTE EM PO") == "DETERGENTE EM PÓ"
    assert fixer.correct("INCOPE FILE DE TILAPIA 500G") == "INCOPE FILÉ DE TILÁPIA 500G"


def _with_old_name(router, code, original, wrong):
    """Um encarte salvo antes: o corretor antigo já tinha trocado a palavra."""
    session = router.session
    page, slot = _slot(session, code)
    meta = {"orthography_original": original, "orthography_corrected": wrong, "orthography_changed": True}
    for data in (slot.metadata["product_snapshot"], slot.metadata["original_product_snapshot"],
                 *(p for p in session.document.metadata["products"] if str(p.get("code")) == str(code))):
        data["display_name"] = wrong
        data["metadata"] = {**(data.get("metadata") or {}), **meta}
    ref.refresh_reference_content(page, slot)
    return page.id, slot.id


def _printed_name(session, page_id, slot_id):
    page = session.document.page(page_id)
    return " ".join(page.node(page.slots[slot_id].node_by_role["name"]).text.split())


def test_name_changed_by_the_old_corrector_is_caught_and_fixed_with_one_undo(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "q.xlsx", BLOCKS))
    session = router.session
    assert "name" not in _kinds(session)
    where = _with_old_name(router, 700, "MANDIOCA SABOROSA PCT 1KG", "MANDIOCA SABORES PCT 1KG")
    assert _printed_name(session, *where) == "MANDIOCA SABORES PCT 1KG"
    row = next(row for row in check_flyer(session.document)["rows"] if row["kind"] == "name")
    assert row["level"] == "error" and row["fix"] and "MANDIOCA SABOROSA PCT 1KG" in row["detail"]

    assert router.dispatch({"name": "fix_from_sheet", "kinds": ["name"]}).ok
    assert _printed_name(session, *where) == "MANDIOCA SABOROSA PCT 1KG"
    assert "name" not in _kinds(session)
    listed = next(p for p in session.document.metadata["products"] if str(p.get("code")) == "700")
    assert listed["display_name"] == "MANDIOCA SABOROSA PCT 1KG"
    session.undo()
    assert _printed_name(session, *where) == "MANDIOCA SABORES PCT 1KG"


def test_a_name_written_by_the_user_is_not_flagged(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "q.xlsx", BLOCKS))
    page_id, slot_id = _with_old_name(router, 700, "MANDIOCA SABOROSA PCT 1KG", "MANDIOCA SABORES PCT 1KG")
    page = router.session.document.page(page_id)
    router.session.document.active_page_id = page_id
    node = page.slots[slot_id].node_by_role["name"]
    assert router.dispatch({"name": "edit_text", "node_id": node, "text": "MANDIOCA DA CASA"}).ok
    assert "name" not in _kinds(router.session)


@pytest.mark.parametrize("unit", ["À LATA", "CADA", "À UNIDADE", "KG"])
@pytest.mark.parametrize("price", ["2,99", "24,76"])
def test_unit_stays_inside_the_plate_and_off_the_price(tmp_path, unit, price) -> None:
    router = _built(_sheet(tmp_path / "q.xlsx", BLOCKS))
    checked = 0
    for page in router.session.document.pages:
        for slot in page.slots.values():
            if slot.metadata.get(ref.STYLE_KEY) not in {"card", "tag"} or not slot.product_id:
                continue
            slot.metadata["product_snapshot"].update(unit=unit, promotion_price=price, price=price)
            ref.refresh_reference_content(page, slot)
            root = page.node(slot.metadata["root_node_id"]).rect.normalized()
            plate = ref._abs(slot.metadata["reference_geometry"]["plate"], root)
            k = plate.width / ref.PLATE_W

            def ink(role, page=page, slot=slot):
                node = page.node(slot.node_by_role[role])
                half = ref.text_width_em(node.text) * node.style["font_size"] / 2
                center = node.transform.x + node.transform.width / 2 - ref.LETTER_SPACING * node.style["font_size"] / 2
                return center - half, center + half

            assert ink("unit")[1] <= plate.x + (ref.UNIT_RIGHT + .5) * k
            assert ink("unit")[0] >= ink("price_reais")[1] + 2 * k
            checked += 1
    assert checked


# -- exportação (precisa do Qt) ---------------------------------------------
@pytest.fixture
def qt():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    yield QGuiApplication.instance() or QGuiApplication([])


def _footer_page():
    document = GraphicsDocument()
    page = document.active_page
    page.width, page.height, page.background = 1080, 1350, "#440000"
    node = ref._text_node(page, "", "Cidade", "", None, 5, "#F0C44C")
    return document, page, node


def test_png_is_compressed_and_keeps_every_pixel(tmp_path, qt) -> None:
    from srstudio.graphics2.qt_renderer import render_png
    document, _page, node = _footer_page()
    ref._set_text(node, "( OFERTAS )", cx=540, cap_center=600, size=80)
    output = render_png(document, tmp_path / "a.png", dpi=300).output
    with Image.open(output) as image:
        assert image.size == (3375, 4219) and image.convert("RGB").getpixel((5, 5)) == (0x44, 0, 0)
        assert output.stat().st_size < image.width * image.height * 4 / 10


@pytest.mark.parametrize("size", [31.6, 30.5, 22.5])
@pytest.mark.parametrize("rows", [1, 2])
def test_parentheses_are_whole_in_the_exported_file(tmp_path, qt, size, rows) -> None:
    from srstudio.graphics2.qt_renderer import render_png
    document, _page, node = _footer_page()
    text = "( OFERTAS VÁLIDAS SOMENTE PARA SANTA JULIANA )"
    ref._set_text(node, [text] * rows, cx=540, cap_center=600, size=size)

    def ink():
        with Image.open(render_png(document, tmp_path / "a.png", dpi=300).output) as image:
            return image.convert("L").point(lambda v: 255 if v > 90 else 0).getbbox()

    tight = ink()
    node.transform.x -= 60
    node.transform.width += 120
    wide = ink()
    assert abs(tight[0] - wide[0]) <= 2 and abs(tight[2] - wide[2]) <= 2
