"""Vários enunciados na planilha, favoritos por planilha e troca de produto entre slots."""
from __future__ import annotations

import os

import pytest
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from test_photo_clearance import _flyer

import srstudio.graphics2  # noqa: F401  (instala a importação de catálogo na sessão)
from srstudio.graphics2.auto_promotion import HighlightStore
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.sheet_sections import section_label

HEADER = ["CODIGO", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO", "KD"]
BLOCKS = (
    ("OFERTAS DA LIMPEZA SANJU 14 A 15/12/2026", HEADER,
     [(100 + i, "UN", f"DETERGENTE MARCA{i} 500ML", 5.99, 2.49 + i, None) for i in range(7)]),
    ("OFERTAS DA ECONOMIA SANJU 14 A 15/12/2026", HEADER,
     [(200 + i, "UN", f"ARROZ MARCA{i} 5KG", 29.9, 21.49 + i, None) for i in range(9)]),
    # Colunas em outra ordem: cada bloco tem o seu cabeçalho.
    ("OFERTA DAS CERVEJAS SANJU 14 A 15/12/2026", ["CODIGO", "PRODUTO", "ENTRADA", "PROMOÇÃO", "VENDA", "BZ"],
     [(300 + i, f"CERVEJA MARCA{i} 350ML", "UN", 3.19 + i, 4.99, "6CX") for i in range(4)]),
)


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    for key in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path / "home"))
    monkeypatch.setenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", str(tmp_path / "bank"))


def _sheet(path, blocks=BLOCKS):
    book = Workbook()
    main = book.active
    for title, header, rows in blocks:
        for row in ([title], header, *rows, []):
            main.append(list(row))
    chart = BarChart()
    chart.add_data(Reference(main, min_col=4, min_row=3, max_row=6))
    book.create_chartsheet("Gráfico", 0).add_chart(chart)
    book.save(path)
    return path


def _open(path, router=None):
    router = router or GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    result = router.dispatch({"name": "import_product_catalog", "path": str(path)})
    assert result.ok, result.message
    return router


def _apply(router, **extra):
    result = router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original", **extra})
    assert result.ok, result.message
    return result


def test_each_block_is_read_with_its_own_header_and_the_chart_tab_is_ignored(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "limpeza.xlsx"))
    products = router.session.document.metadata["products"]
    assert len(products) == 20
    beer = next(p for p in products if "CERVEJA MARCA0" in (p.get("name") or p.get("display_name")).upper())
    assert float(beer["price"]) == pytest.approx(3.19)
    assert "6" in str(beer["cpf_limit"])


def test_preview_lists_sections_with_their_own_background(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "limpeza.xlsx"))
    sections = router.dispatch({"name": "preview_reference_promotion"}).payload["sections"]
    assert [(s["label"], s["count"]) for s in sections] == [("Limpeza", 7), ("Economia", 9), ("Cervejas", 4)]
    campaigns = [s["campaign_id"] for s in sections]
    assert "limpeza" in campaigns[0] and campaigns[1:] == ["ofertas-economia", "ofertas-bebidas"]


def test_single_title_keeps_the_previous_flow(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "uma.xlsx", BLOCKS[:1]))
    assert len(router.dispatch({"name": "preview_reference_promotion"}).payload.get("sections") or []) <= 1


def test_assembly_keeps_products_in_their_section_and_undoes_at_once(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "limpeza.xlsx"))
    before = [page.id for page in router.session.document.pages]
    _apply(router)
    words = {"Limpeza": "DETERGENTE", "Economia": "ARROZ", "Cervejas": "CERVEJA"}
    placed = []
    for page in router.session.document.pages:
        word = words[page.name.split(" · ")[0]]
        for slot in page.slots.values():
            product = slot.metadata["product_snapshot"]
            assert word in (product.get("name") or product.get("display_name")).upper()
            placed.append(slot.product_id)
    assert len(placed) == len(set(placed)) == 20
    assert router.dispatch({"name": "undo"}).ok
    assert [page.id for page in router.session.document.pages] == before


def test_chosen_background_is_remembered_for_the_next_sheet(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "a.xlsx"))
    rows = router.dispatch({"name": "preview_reference_promotion"}).payload["sections"]
    _apply(router, sections=[{"key": r["key"], "campaign_id": "ofertas-churrasco" if r["label"] == "Cervejas"
                              else r["campaign_id"], "remember": r["label"] == "Cervejas"} for r in rows])
    rows = _open(_sheet(tmp_path / "b.xlsx")).dispatch({"name": "preview_reference_promotion"}).payload["sections"]
    assert [r["campaign_id"] for r in rows][1:] == ["ofertas-economia", "ofertas-churrasco"]


def test_blank_promotion_column_warns(tmp_path) -> None:
    rows = [(i, "KG", f"CARNE TIPO{i}", 30 + i, None, None) for i in range(1, 6)]
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    result = router.dispatch({"name": "import_product_catalog",
                              "path": str(_sheet(tmp_path / "q.xlsx", (("OFERTA QUINTA FILÉ 17/12/2026", HEADER, rows),)))})
    assert result.ok and "PROMOÇÃO em branco" in result.message


def test_section_label() -> None:
    assert section_label("OFERTAS DA LIMPEZA SANJU 14 A 15/12/2026") == "Limpeza"
    assert section_label("OFERTA QUINTA FILÉ SANJU 17/12/2026") == "Quinta Filé"


def test_stars_belong_to_the_sheet_where_they_were_marked(tmp_path) -> None:
    first, second = _sheet(tmp_path / "a.xlsx"), _sheet(tmp_path / "b.xlsx")
    router = _open(first)
    HighlightStore().set("100", True)
    _open(first, router)
    assert HighlightStore().codes() == {"100"}  # preço corrigido na mesma planilha não perde a estrela
    _open(second, router)
    assert HighlightStore().codes() == set()
    HighlightStore().set("201", True)
    _open(second)
    assert HighlightStore().codes() == {"201"}


def test_old_stars_without_owner_are_cleared(tmp_path) -> None:
    store = HighlightStore()
    store.set("100", True)
    os.utime(store.path, (1_700_000_000, 1_700_000_000))
    _open(_sheet(tmp_path / "nova.xlsx"))
    assert HighlightStore().codes() == set()


def _placed(session):
    return {slot.product_id: (page, slot) for page in session.document.pages for slot in page.slots.values() if slot.product_id}


def _drop(router, product_id, slot):
    frame = router.session.page.node(slot.metadata["root_node_id"]) if slot.metadata.get("root_node_id") else None
    frame = frame or router.session.page.node(slot.node_by_role["image"])
    return router.dispatch({"name": "drop_product", "product_id": product_id, "magnet_distance": 12,
                            "x": frame.transform.x + frame.transform.width / 2,
                            "y": frame.transform.y + frame.transform.height / 2})


@pytest.mark.parametrize("router_type", (GraphicsCommandRouter, ItemSlotCommandRouter))
@pytest.mark.parametrize("model", ("original", "grade"))
def test_dropping_on_a_filled_slot_moves_the_product_and_frees_the_other(router_type, model) -> None:
    session = _flyer(11, model)
    router = router_type(session)
    placed = _placed(session)
    here = [s.product_id for s in session.page.slots.values() if s.product_id]
    moving, leaving = here[-1], here[0]
    origin, target = placed[moving][1].id, placed[leaving][1].id
    result = _drop(router, moving, placed[leaving][1])
    assert result.ok, result.message
    assert result.payload["drop_target"]["slot_id"] == target
    assert session.page.slots[target].product_id == moving
    assert not session.page.slots[origin].product_id
    assert leaving not in _placed(session)
    assert result.payload["displaced_id"] == leaving and "saiu do encarte" in result.message
    # O que saiu continua na lista e volta para o slot que ficou livre.
    assert any(str(p["id"]) == leaving for p in session.document.metadata["products"])
    assert _drop(router, leaving, session.page.slots[origin]).ok
    assert len(_placed(session)) == 11
    assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
    assert _placed(session)[moving][1].id == origin and _placed(session)[leaving][1].id == target


def test_moving_crosses_pages_of_the_same_flyer(tmp_path) -> None:
    router = _open(_sheet(tmp_path / "a.xlsx"))
    _apply(router)
    session = router.session
    first, last = session.document.pages[0], session.document.pages[-1]
    other = next(s for s in last.slots.values() if s.product_id)
    moving, origin = other.product_id, other.id
    session.document.active_page_id = first.id
    slot = next(s for s in first.slots.values() if s.product_id)
    assert _drop(router, moving, slot).ok
    assert session.document.pages[0].slots[slot.id].product_id == moving
    assert not session.document.pages[-1].slots[origin].product_id


def test_price_edited_on_the_page_updates_the_product() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    assert router.dispatch({"name": "update_product_data", "product_id": "0", "cascade": True,
                            "changes": {"price": "9,50", "app_price": "", "cpf_limit": "3", "unit": "UN"}}).ok
    page, slot = _placed(session)["0"]
    assert "9" in page.node(slot.node_by_role["price_reais"]).text
    assert "50" in page.node(slot.node_by_role["price_cents"]).text


def test_library_slots_also_give_the_product_away() -> None:
    session = _flyer(11)
    router = ItemSlotCommandRouter(session)
    assert router.dispatch({"name": "add_page"}).ok
    for x in (300, 700):
        assert router.dispatch({"name": "add_library_slot", "library_id": "sr:card", "x": x, "y": 300}).ok
    first, second = list(session.page.slots.values())
    assert router.dispatch({"name": "move_product", "slot_id": first.id, "product_id": "3"}).ok
    assert router.dispatch({"name": "move_product", "slot_id": second.id, "product_id": "3"}).ok
    assert [s.product_id for s in session.page.slots.values()] == ["", "3"]
