"""O que a pessoa muda em uma oferta continua com ela, seja qual for a ação seguinte na página."""
from __future__ import annotations

import copy
import random

import pytest

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.graphics2 import flyer_check, layout_swap
from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession


def _flyer(campaign: str, count: int = 6, extra: int = 0):
    session = GraphicsSession(GraphicsDocument())
    router = ItemSlotCommandRouter(session)
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": round(3.9 + n * 2, 2), "unit": "UN"}
                                             for n in range(count + extra)]
    session.document.metadata["inactive_product_codes"] = [f"T{n}" for n in range(count, count + extra)]
    made = router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "24/12/2026", "model": "original"})
    assert made.ok, made.message
    return session, router


def _find(session, product: str):
    return next((page, slot) for page in session.document.pages for slot in page.slots.values() if slot.product_id == product)


def _words(session, product: str) -> str:
    page, slot = _find(session, product)
    shown = [page.nodes[key] for key in page.descendants(str(slot.metadata["root_node_id"]))]
    return " ".join(" ".join(str(node.text) for node in shown if node.text and node.visible).split())


@pytest.mark.parametrize("campaign", ["quinta-file", "limpeza"])
def test_club_price_limit_and_unit_survive_a_new_arrangement(campaign) -> None:
    """Depois de mudar o preço no Estúdio, tirar outro produto da página deixava só o preço do Clube, como se valesse para todo mundo."""
    session, router = _flyer(campaign)
    changes = {"price": "9,99", "app_price": "8,88", "cpf_limit": "3", "unit": "KG"}
    assert router.dispatch({"name": "update_product_data", "product_id": "1", "changes": changes, "cascade": True}).changed

    def right() -> bool:
        page, slot = _find(session, "1")
        return flyer_check._printed(page, slot) == ("8,88", "9,99") and "LIMITE 3 KG POR CPF" in _words(session, "1") and "CLUBE" in _words(session, "1")
    assert right()
    router.dispatch({"name": "remove_from_page", "slot_id": _find(session, "4")[1].id})
    assert right()
    router.dispatch({"name": "change_campaign", "campaign_id": "terca-verde"})
    assert right()
    kept = layout_swap._remembered(*_find(session, "1"))["product"]  # é daqui que a TV lê
    assert (reais(to_decimal(kept["price"])), reais(to_decimal(kept["app_price"]))) == ("9,99", "8,88")


def test_flyer_saved_by_an_older_version_uses_the_price_of_today() -> None:
    session, router = _flyer("quinta-file")
    old = copy.deepcopy(_find(session, "1")[1].metadata["original_product_snapshot"])
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "9,99", "app_price": "8,88"}, "cascade": True})
    _find(session, "1")[1].metadata["original_product_snapshot"] = old  # as versões anteriores deixavam o antigo aqui
    router.dispatch({"name": "remove_from_page", "slot_id": _find(session, "4")[1].id})
    assert flyer_check._printed(*_find(session, "1")) == ("8,88", "9,99")


def test_name_written_on_the_page_stays_when_only_the_price_changes() -> None:
    session, router = _flyer("quinta-file")
    page, slot = _find(session, "1")
    router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["name"], "text": "FILÉ MIGNON\nPEÇA INTEIRA"})
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "9,99"}, "cascade": True})
    page, slot = _find(session, "1")
    assert page.nodes[slot.node_by_role["name"]].text == "FILÉ MIGNON\nPEÇA INTEIRA"
    router.dispatch({"name": "remove_from_page", "slot_id": _find(session, "4")[1].id})
    page, slot = _find(session, "1")
    assert page.nodes[slot.node_by_role["name"]].text == "FILÉ MIGNON\nPEÇA INTEIRA"
    # Mudar o nome na janela do produto vale mais do que o que estava escrito na página.
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"display_name": "PICANHA"}, "cascade": True})
    page, slot = _find(session, "1")
    assert page.nodes[slot.node_by_role["name"]].text == "PICANHA"


def _picture(path, color):
    from PIL import Image
    Image.new("RGBA", (300, 300), color).save(path)
    return str(path)


def _photo(session, product: str) -> str:
    page, slot = _find(session, product)
    node = page.nodes[slot.node_by_role["image"]]
    asset = session.document.assets.get(node.asset_id)
    return asset.source.replace("\\", "/").rsplit("/", 1)[-1] if asset is not None and node.visible else ""


def test_photo_changed_on_the_page_stays_when_the_price_changes(tmp_path) -> None:
    """Trocar a foto na página e depois mudar o preço trazia de volta a foto da planilha."""
    session, router = _flyer("quinta-file")
    first, other = _picture(tmp_path / "a.png", "red"), _picture(tmp_path / "b.png", "blue")
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"image_path": first, "image": first}, "cascade": True})
    assert _photo(session, "1") == "a.png"
    router.dispatch({"name": "replace_image", "node_id": _find(session, "1")[1].node_by_role["image"], "source": other})
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "3,33"}, "cascade": True})
    assert _photo(session, "1") == "b.png"
    router.dispatch({"name": "remove_from_page", "slot_id": _find(session, "4")[1].id})
    assert _photo(session, "1") == "b.png"


@pytest.mark.parametrize("campaign", ["quinta-file", "limpeza"])
def test_photo_found_later_enters_the_offer_already_on_the_page(campaign, tmp_path) -> None:
    from srstudio.graphics2.offer_photos import bring, follow, paths
    from srstudio.graphics2.product_image_library import attach_image_to_document
    session, router = _flyer(campaign)
    found, chosen = _picture(tmp_path / "a.png", "red"), _picture(tmp_path / "b.png", "blue")
    router.dispatch({"name": "replace_image", "node_id": _find(session, "2")[1].node_by_role["image"], "source": chosen})
    for product in ("1", "2"):
        attach_image_to_document(session.document, product, {"image_path": found})
    assert bring(session, {"1", "2"}) == 1  # a que a pessoa pôs na página não é trocada
    assert (_photo(session, "1"), _photo(session, "2"), _photo(session, "3")) == ("a.png", "b.png", "")
    router.dispatch({"name": "undo"})
    assert _photo(session, "1") == "" and bring(session) == 1 and bring(session) == 0
    # A foto que já estava no lugar e foi trocada na lista também acompanha.
    attach_image_to_document(session.document, "1", {"image_path": chosen})
    assert bring(session) == 0 and bring(session, {"1"}) == 1 and _photo(session, "1") == "b.png"
    known = paths(session.document)
    attach_image_to_document(session.document, "1", {"image_path": found})  # trocada na Biblioteca, com o Estúdio aberto
    assert follow(session, known) == 1 and _photo(session, "1") == "a.png" and follow(session, paths(session.document)) == 0


def test_price_typed_over_the_card_is_the_price_of_the_offer() -> None:
    session, router = _flyer("quinta-file")
    slot = _find(session, "1")[1]
    router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["price_reais"], "text": "33"})
    assert slot.metadata["product_snapshot"]["price"] == "33.90"  # é o que a janela do produto mostra
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"cpf_limit": "2"}, "cascade": True})
    router.dispatch({"name": "remove_from_page", "slot_id": _find(session, "4")[1].id})
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"cpf_limit": "4"}, "cascade": True})
    assert flyer_check._printed(*_find(session, "1")) == ("33,90", "") and "LIMITE 4" in _words(session, "1")
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "5,55"}, "cascade": True})
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"cpf_limit": "3"}, "cascade": True})
    assert flyer_check._printed(*_find(session, "1")) == ("5,55", "")


@pytest.mark.parametrize("campaign", ["quinta-file", "limpeza"])
def test_text_moved_by_hand_stays_when_the_price_changes(campaign) -> None:
    session, router = _flyer(campaign)
    page, slot = _find(session, "1")
    session.document.active_page_id = page.id

    def center(role: str) -> tuple[int, int]:
        place = _find(session, "1")[0].nodes[slot.node_by_role[role]].transform
        return round(place.x + place.width / 2), round(place.y + place.height / 2)
    for role in ("name", "unit"):
        router.dispatch({"name": "select", "node_id": slot.node_by_role[role]})
        router.dispatch({"name": "move", "node_ids": [slot.node_by_role[role]], "dx": 25, "dy": -18})
    before = center("name"), center("unit")
    router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "8,88"}, "cascade": True})
    assert all(abs(a - b) <= 2 for one, two in zip(before, (center("name"), center("unit")), strict=True) for a, b in zip(one, two, strict=True))


@pytest.mark.parametrize("seed", range(14))
def test_nothing_chosen_by_hand_is_lost_in_a_random_session(seed) -> None:
    rng = random.Random(seed)
    campaigns = ["quinta-file", "limpeza", "terca-verde", "hora-da-gelada-natal", "ofertas-acougue-natal", "cafe-natal", "ofertas-baby"]
    session, router = _flyer(rng.choice(campaigns[:4]), rng.randrange(5, 11), 3)
    chosen: dict[str, dict] = {}

    def verify(done: list) -> None:
        for page in session.document.pages:
            for slot in page.slots.values():
                want = chosen.get(slot.product_id) or {}
                node = {role: page.nodes.get(str(key or "")) for role, key in slot.node_by_role.items()}
                for role, color in want.get("color", {}).items():
                    assert node[role].style["color"] == color, done
                if "name" in want:
                    assert " ".join(node["name"].text.split()) == want["name"], done
                if "unit" in want:
                    assert node["unit"].text == want["unit"], done
                if "club" in want or "price" in want:
                    plain = next(item["price"] for item in session.document.metadata["products"] if item["id"] == slot.product_id)
                    price = want.get("price") or reais(to_decimal(plain))
                    assert flyer_check._printed(page, slot) == ((want["club"], price) if "club" in want else (price, "")), done
    done: list = []
    for _ in range(22):
        placed = [(page, slot) for page in session.document.pages for slot in page.slots.values() if slot.product_id]
        page, slot = rng.choice(placed)
        session.document.active_page_id, key = page.id, slot.product_id
        mine, action = chosen.setdefault(key, {}), rng.choice(["color", "price", "club", "name", "unit", "out", "in", "layout", "lead", "campaign", "other page"])
        done.append((action, key))
        if action == "color":
            role, color = rng.choice(["name", "price_reais"]), f"#{rng.randrange(1 << 24):06X}"
            router.dispatch({"name": "select", "node_id": slot.node_by_role[role]})
            assert router.dispatch({"name": "text_style", "color": color}).ok
            mine.setdefault("color", {})[role] = color
        elif action in ("price", "club"):
            value = f"{rng.randrange(11, 99) if action == 'price' else rng.randrange(1, 3)},{rng.randrange(10, 99)}"
            assert router.dispatch({"name": "update_product_data", "product_id": key, "changes": {"price" if action == "price" else "app_price": value}, "cascade": True}).ok
            mine[action] = value
        elif action in ("name", "unit"):
            mine[action] = rng.choice(["NOME CURTO", "UM NOME BEM COMPRIDO PARA CABER 500G"]) if action == "name" else "CX"
            router.dispatch({"name": "edit_text", "node_id": slot.node_by_role[action], "text": mine[action]})
        elif action == "out":
            if len(placed) > 3 and router.dispatch({"name": "remove_from_page", "slot_id": slot.id}).changed:
                chosen.pop(key)
        elif action == "in":
            away = {item["id"] for item in session.document.metadata["products"]} - {other.product_id for _page, other in placed}
            if away:
                router.dispatch({"name": "send_to_page", "page_id": page.id, "product_id": rng.choice(sorted(away))})
        elif action == "layout":
            router.dispatch({"name": "swap_page_layout", "page_id": page.id, "layout_id": rng.choice(layout_swap.layout_options(page)["layouts"])["id"]})
        elif action == "lead":
            router.dispatch({"name": "set_page_lead", "page_id": page.id, "product_id": key})
        elif action == "campaign":
            if router.dispatch({"name": "change_campaign", "campaign_id": rng.choice(campaigns)}).changed:
                for want in chosen.values():
                    want.pop("color", None)  # era para a arte antiga
        elif len(session.document.pages) > 1:
            target = rng.choice([other for other in session.document.pages if other is not page])
            router.dispatch({"name": "send_to_page", "page_id": target.id, "slot_id": slot.id})
        verify(done)


def test_price_changed_in_a_loose_slot_keeps_its_way_of_showing_it() -> None:
    """No espaço avulso, mudar o preço trocava o do Clube pelo da promoção, escrevia "/UN" e acendia uma segunda etiqueta."""
    session = GraphicsSession(GraphicsDocument())
    router = ItemSlotCommandRouter(session)
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": "12.90", "app_price": "10.90" if n else "", "unit": "UN"} for n in range(2)]
    router.dispatch({"name": "add_multi_item_slot", "x": 60, "y": 600})
    slots = [slot.id for slot in session.page.slots.values()][:2]
    for number, key in enumerate(slots):
        router.dispatch({"name": "bind_product", "slot_id": key, "product_id": str(number)})

    def shown(key: str) -> dict:
        slot = session.page.slots[key]
        nodes = {role: session.page.nodes.get(str(node or "")) for role, node in slot.node_by_role.items()}
        return {role: node.text for role, node in nodes.items() if node is not None and node.visible and node.text}
    before = [shown(key) for key in slots]
    for product, changes in (("0", {"price": "7,77"}), ("1", {"price": "9,99", "app_price": "8,88"})):
        router.dispatch({"name": "update_product_data", "product_id": product, "changes": changes, "cascade": True})
    assert shown(slots[0]) == {**before[0], "price_reais": "7", "price_cents": ",77"}
    assert shown(slots[1]) == {**before[1], "price_reais": "8", "price_cents": ",88"}
    router.dispatch({"name": "undo"})
    router.dispatch({"name": "undo"})
    assert [shown(key) for key in slots] == before
