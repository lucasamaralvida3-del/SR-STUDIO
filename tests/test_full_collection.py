"""Beta 82: campanhas novas e banco ampliado a partir de todos os PPTX originais."""
from __future__ import annotations

import json

import pytest

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import product_bank as bank
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.reference_flyers import CAMPAIGN_STYLE, reference_campaign_assets, suggest_campaign

NEW = ("ofertas-economia", "ofertas-limpeza", "ofertas-fim-de-semana", "ofertas-churrasco", "ofertas-acougue",
       "ofertas-bebidas", "hora-gelada-nova", "ofertas-baby", "aniversario", "rodeio", "selecao-ofertas",
       "relampago-nova")


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def test_campaign_ids_and_labels_never_collide():
    learned = memory.learned_campaigns()
    assert not set(learned) & set(CAMPAIGN_STYLE)
    labels = [item["label"] for item in (*CAMPAIGN_STYLE.values(), *learned.values())]
    assert len(labels) == len(set(labels))


@pytest.mark.parametrize("campaign", NEW)
@pytest.mark.parametrize("model", ["original", "grade"])
def test_new_campaign_builds_with_its_own_art_and_undo(campaign, model):
    kinds = {a["kind"] for a in reference_campaign_assets() if a["campaign_id"] == campaign}
    assert {"background", "seal"} <= kinds
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": str(i), "name": f"PRODUTO {i}", "price": i + 2.99, "unit": "UN"} for i in range(12)]
    before = session.document.to_dict()
    router = GraphicsCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "model": model})
    assert result.ok, result.message
    assert sorted(s.product_id for p in session.document.pages for s in p.slots.values()) == sorted(
        str(i) for i in range(12))
    for page in session.document.pages:
        footer = page.node(page.metadata["campaign_city_node"])
        assert footer.style["color"] == CAMPAIGN_STYLE[campaign].get("footer", "#EAC14A")
    assert router.dispatch({"name": "undo"}).ok
    assert session.document.to_dict() == before


@pytest.mark.parametrize("source, campaign", [
    ("OFERTAS DA ECONOMIA 20-12.xlsx", "ofertas-economia"), ("Ofertas Baby.xlsx", "ofertas-baby"),
    ("OFERTA PESCADOS.xlsx", "pescados"), ("Páscoa 2027.xlsx", "pascoa"), ("ANO NOVO.xlsx", "ano-novo"),
    ("OFERTAS CERVEJAS E BEBIDAS.xlsx", "ofertas-bebidas"), ("Natal Economia.xlsx", "natal-economia"),
    ("QUINTA FILÉ NOVO.xlsx", "quinta-file"),
])
def test_file_name_suggests_new_campaigns(source, campaign):
    assert suggest_campaign([], source) == campaign


def test_bank_doubled_without_ambiguous_names():
    items = json.loads((bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]
    assert len(items) >= 1000
    for item in items:
        assert bank.find_bank_photo(item["name"]) is not None, item["name"]


def test_new_photos_are_found_and_other_size_is_not():
    for name in ("SABÃO EM PÓ BRILHANTE SACO 4KG", "TAPIOCA DE SAL SR"):
        assert bank.find_bank_photo(name)["name"] == name
    assert bank.find_bank_photo("SABÃO EM PÓ BRILHANTE SACO 5KG") is None


def test_one_photo_file_never_serves_unrelated_products():
    """Protege contra colisão no número da foto: nomes que dividem o arquivo têm palavra em comum."""
    items = json.loads((bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]
    shared: dict[str, set[str]] = {}
    for item in items:
        words = {word for word in item["name"].split() if len(word) > 3}
        shared[item["image"]] = shared.get(item["image"], words) & words
    used = [item["image"] for item in items]
    assert [image for image, words in shared.items() if used.count(image) > 1 and not words] == []


def test_catalog_gets_bank_photo_but_saved_slot_is_not_changed_on_reopen():
    from srstudio.graphics2.item_slots import bind_product_to_item_slot, create_item_slot, refresh_all_item_slots
    from srstudio.graphics2.legacy_image_bank_bridge import hydrate_legacy_bank
    from srstudio.graphics2.model import GraphicsPage
    product = {"id": "OMO", "name": "SABÃO EM PÓ OMO 2,2KG", "price": "32,86", "unit": "UN"}
    document = GraphicsDocument()
    document.add_page(GraphicsPage(width=1080, height=1350))
    document.metadata["products"] = [dict(product)]
    session = GraphicsSession(document)
    slot = create_item_slot(session, "multi-cell-beta44")
    bind_product_to_item_slot(session, slot.id, dict(product))
    refresh_all_item_slots(document)
    assert "image_path" not in session.page.slots[slot.id].metadata["original_product_snapshot"]
    assert hydrate_legacy_bank(document) == 1 and document.metadata["products"][0]["image_path"]
