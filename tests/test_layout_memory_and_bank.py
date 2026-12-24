import json
import re
from pathlib import Path

import pytest

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import product_bank as bank
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.flyer_gallery import gallery_items, insert_gallery_art
from srstudio.graphics2.model import BindingRole, GraphicsDocument, GraphicsPage
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.reference_flyers import bind_reference_product, missing_price_products, suggest_campaign


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", str(tmp_path / "bank"))


def _session(products=()):
    document = GraphicsDocument()
    if not document.pages:
        document.add_page(GraphicsPage())
    document.metadata["products"] = list(products)
    return GraphicsSession(document)


def _products(count, **extra):
    return [{"id": str(i + 1), "code": str(i + 1), "name": f"PRODUTO NUMERO {i + 1} 500G", "price": 5.99 + i,
             "unit": "UN", **extra} for i in range(count)]


# -- banco de fotos -------------------------------------------------------
def test_bank_files_are_complete():
    items = json.loads((bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]
    assert len(items) >= 400
    for item in items:
        assert (bank.bank_root() / "images" / item["image"]).is_file(), item["name"]


@pytest.mark.parametrize("name, expected", [
    ("cerveja skol lt 350 ml", "SKOL"), ("Tomate Pera KG", "TOMATE PERA"), ("ARROZ PATOSUL 5KG", "PATOSUL"),
    ("LEITE CONDENSADO ITAMBE 395G", "ITAMB"), ("PAPEL HIG FOFINHO NATURAL FOLHA DUPLA NEUTRO 12X1", "FOFINHO"),
])
def test_same_product_written_differently_matches(name, expected):
    assert expected in bank.find_bank_photo(name)["name"]


@pytest.mark.parametrize("name", [
    "CERVEJA SKOL 269ML", "ARROZ PATOSUL 1KG", "ARROZ 5KG", "REFRIGERANTE COCA COLA ZERO 2L", "TOMATE",
    "CERVEJA HEINEKEN LONG NECK 350ML", "PAPEL HIG FOFINHO NATURAL FOLHA DUPLA NEUTRO 4X1", "",
])
def test_other_size_brand_or_package_never_matches(name):
    assert bank.find_bank_photo(name) is None


def test_spreadsheet_import_links_bank_photo_but_user_photo_wins(tmp_path):
    from srstudio.graphics2.legacy_image_bank_bridge import complete_product_image
    linked = complete_product_image({"id": "1", "name": "BANANA PRATA"}, manual_links={})
    assert Path(linked["image_path"]).is_file() and linked["image_linked_by"] == "sr_bank_name"
    assert "site-packages" not in linked["image_path"] and str(tmp_path) in linked["image_path"]
    mine = tmp_path / "minha.png"
    mine.write_bytes(b"x")
    kept = complete_product_image({"id": "1", "name": "BANANA PRATA", "image_path": str(mine)}, manual_links={})
    assert kept["image_path"] == str(mine)
    manual = complete_product_image({"id": "1", "name": "BANANA PRATA"}, manual_links={
        "1": {"name": "BANANA PRATA", "image_path": str(mine)}})
    assert manual["image_path"] == str(mine)


# -- memória de layouts ---------------------------------------------------
def test_memory_art_is_complete():
    raw = json.loads((memory.memory_root() / "memory.json").read_text(encoding="utf-8"))
    expected = {layout["id"] for campaign in raw["campaigns"] for layout in campaign["layouts"]}
    loaded = {layout["id"] for campaign in memory._memory().values() for layout in campaign["layouts"]}
    assert loaded == expected and len(loaded) >= 80
    assert all((memory.memory_root() / "thumbs" / f"{name}.webp").is_file() for name in loaded)


@pytest.mark.parametrize("total", [1, 2, 3, 5, 8, 17, 23, 41, 64])
def test_plan_places_every_product_once(total):
    codes = [str(i) for i in range(total)]
    for campaign in memory.learned_campaigns():
        plan = memory.plan_learned_pages(campaign, codes[1:], codes[:1])
        assert sorted(code for page in plan for code in page["product_ids"]) == sorted(codes), campaign
        capacity = {layout["id"]: layout["count"] for layout in memory._memory()[campaign]["layouts"]}
        assert all(1 <= page["count"] <= capacity[page["layout"]] for page in plan), campaign


def test_every_learned_layout_binds_and_keeps_texts_inside_page():
    product = {"name": "REQUEIJÃO CREMOSO NOME BEM COMPRIDO TRADICIONAL COPO 200G", "unit": "KG", "price": 134.59,
               "club_price": 129.90, "cpf_limit": 6}
    for campaign, data in memory._memory().items():
        for layout in data["layouts"]:
            session = _session()
            slots = memory.build_learned_page(session, campaign, layout["id"], city="santa-juliana", date="16 A 18/12/2026")
            assert len(slots) == layout["count"]
            for index, slot in enumerate(slots):
                assert bind_reference_product(session, slot.id, {**product, "id": str(index)})
                page = session.page
                assert page.node(slot.node_by_role[BindingRole.PRICE_REAIS.value]).text == "129"
                assert page.node(slot.node_by_role[BindingRole.PRICE_CENTS.value]).text == ",90"
                shown = " ".join(n.text for n in page.nodes.values() if n.parent_id == slot.metadata["root_node_id"]
                                 and n.kind.value == "text" and n.visible)
                assert "134" in shown and "LIMITE 6 KG POR CPF" in shown.replace("\n", " "), layout["id"]
            texts = " ".join(node.text for node in session.page.nodes.values())
            assert "NOVA PONTE" not in texts and not re.search(r"/(05|06)/2026", texts), layout["id"]


def test_automatic_flow_applies_learned_campaign_with_single_undo():
    session = _session(_products(14))
    router = GraphicsCommandRouter(session)
    preview = router.dispatch({"name": "preview_reference_promotion"})
    ids = {item["id"] for item in preview.payload["campaigns"]}
    assert {"terca-verde", "fds-ofertao", "natal-economia"} <= ids
    assert [page["count"] for page in preview.payload["learned_pages"]["fds-ofertao"]] == [14]
    before = json.dumps(session.document.to_dict(), sort_keys=True)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": "fds-ofertao", "city": "nova-ponte",
                              "date": "16/12/2026"})
    assert result.ok and len(result.payload["page_ids"]) == 1
    page = session.page
    assert len(page.slots) == 14 and page.metadata["layout_memory"] == "fds-ofertao-3"
    assert any("NOVA PONTE" in node.text for node in page.nodes.values())
    assert router.dispatch({"name": "set_reference_city", "city": "santa-juliana"}).ok
    assert any("SANTA JULIANA" in node.text for node in session.page.nodes.values())
    session.undo()
    session.undo()
    assert json.dumps(session.document.to_dict(), sort_keys=True) == before


def test_learned_document_round_trips_and_blocks_missing_price():
    session = _session()
    slot = memory.build_learned_page(session, "limpeza", "limpeza-1", city="", date="")[0]
    assert bind_reference_product(session, slot.id, {"id": "9", "name": "SABAO X 1KG"})
    copy = GraphicsDocument.from_dict(json.loads(json.dumps(session.document.to_dict())))
    assert missing_price_products(copy) == ["SABAO X 1KG"]


@pytest.mark.parametrize("source, campaign", [
    ("SEMANA DA LIMPEZA.xlsx", "ofertas-limpeza"), ("natal 2026.xlsx", "natal-economia"),
    ("OFERTAS FIM DE SEMANA.xlsx", "ofertas-fim-de-semana"), ("TERÇA VERDE.xlsx", "terca-verde"),
])
def test_file_name_suggests_campaign(source, campaign):
    assert suggest_campaign([], source) == campaign


def test_gallery_inserts_background_and_movable_logo():
    kinds = {item["kind"] for item in gallery_items()}
    assert kinds == {"background", "logo", "figure"} and len(gallery_items()) >= 45
    session = _session()
    first, second = [item["id"] for item in gallery_items() if item["kind"] == "background"][:2]
    node_id = insert_gallery_art(session, first)
    assert insert_gallery_art(session, second) == node_id
    logo = insert_gallery_art(session, next(item["id"] for item in gallery_items() if item["kind"] == "logo"))
    assert session.page.node(logo).z_index > session.page.node(node_id).z_index
    with pytest.raises(ValueError):
        insert_gallery_art(session, "nao-existe")
