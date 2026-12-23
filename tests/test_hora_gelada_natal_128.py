"""Beta 1.28: Hora da Gelada · Natal, tirada do PPTX, com uma página para cada quantidade de produtos."""
from __future__ import annotations

import json
import math

import pytest
from test_personagem_118 import _codes, _flyer

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.layout_swap import layout_options
from srstudio.graphics2.model import GraphicsDocument, GraphicsPage, NodeKind, Rect
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.photo_clearance import text_ink
from srstudio.graphics2.photo_parts import follow_photo

NATAL = "hora-da-gelada-natal"
CAP = "integer"
LAYOUTS = {item["count"]: item for item in memory._memory()[NATAL]["layouts"]}
NAME = "CERVEJA ANTÁRCTICA BOA PILSEN 18X1 LT 350ML"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.fixture
def photo(tmp_path):
    def make(width: int, height: int) -> str:
        from PIL import Image
        path = tmp_path / f"{width}x{height}.png"
        Image.new("RGBA", (width, height), "#C81E1E").save(path)
        return str(path)
    return make


def _page(count: int, image: str = "", **values):
    document = GraphicsDocument()
    document.add_page(GraphicsPage())
    session = GraphicsSession(document)
    slots = memory.build_learned_page(session, NATAL, LAYOUTS[count]["id"], city="nova-ponte", date="23 A 24/12/2026")
    for index, slot in enumerate(slots):
        assert ref.bind_reference_product(session, slot.id, {
            "id": str(index), "name": NAME, "price": 3.29, "unit": "UN", **({"image_path": image} if image else {}), **values})
    return session, session.page, slots


def _shown(page, slot) -> list:
    return [node for node_id in page.descendants(str(slot.metadata["root_node_id"]))
            if (node := page.node(node_id)) is not None and node.visible and node.kind is not NodeKind.GROUP]


def _box(node) -> Rect:
    """O que se vê: letras sem a folga da fonte; texto em pé com os lados trocados."""
    ink = text_ink(node) if node.kind is NodeKind.TEXT else node.rect
    if abs(node.transform.rotation) == 90:
        x, y = ink.x + ink.width / 2, ink.y + ink.height / 2
        return Rect(x - ink.height / 2, y - ink.width / 2, ink.height, ink.width)
    return ink


def _letters(node) -> Rect:
    """Contorno exato das letras de uma linha."""
    ink = text_ink(node)
    wide = memory._width(node.text, node.style["font_family"], 0.0) * node.style["font_size"]
    return Rect(ink.x + (ink.width - wide) / 2, ink.y, wide, ink.height)


def _cap(slot) -> Rect:
    """Tampinha: a peça da arte que fica atrás dos reais."""
    spec = slot.metadata["reference_geometry"]["spec"]
    return Rect(*spec["price_plate"][:4])


def _part(page, slot, role: str):
    return page.node(str(slot.node_by_role[role]))


# ---- Os três originais e as quantidades que faltavam -----------------------------
def test_original_pages_keep_the_measures_of_the_pptx():
    assert memory._memory()[NATAL]["label"] == "Hora da Gelada · Natal"
    assert [item["count"] for item in memory._memory()[NATAL]["layouts"]][:3] == [5, 4, 1]
    assert sorted(LAYOUTS) == list(range(1, 11))
    caps = {5: [(265.5, 700.5, 129.5), (522.5, 699.5, 129.5), (791.0, 702.5, 129.5), (402.0, 1134.0, 162.0), (737.0, 1137.0, 162.0)],
            4: [(272.0, 729.0, 129.5), (528.5, 728.5, 129.5), (797.0, 731.0, 129.5), (545.5, 1127.5, 162.0)], 1: [(562.5, 934.0, 356.5)]}
    for count, wanted in caps.items():
        for spec, (x, y, width) in zip(LAYOUTS[count]["slots"], wanted, strict=True):
            left, top, wide, _tall = max((plate["rect"] for plate in spec["plates"] if "art" in plate
                                          and plate["rect"][0] < spec[CAP]["cx"] < plate["rect"][0] + plate["rect"][2]
                                          and plate["rect"][1] < spec[CAP]["cy"] < plate["rect"][1] + plate["rect"][3]), key=lambda box: box[1])
            assert abs(left - x) < 1 and abs(top - y) < 1 and abs(wide - width) < 1


@pytest.mark.parametrize("total", range(1, 41))
def test_no_empty_place_and_up_to_eight_offers_a_page(total):
    plan = memory.plan_learned_pages(NATAL, [str(i) for i in range(total)])
    capacity = {item["id"]: item["count"] for item in LAYOUTS.values()}
    assert all(page["count"] == capacity[page["layout"]] <= 8 for page in plan)
    assert len(plan) == math.ceil(total / 8)
    assert [code for page in plan for code in page["product_ids"]] == [str(i) for i in range(total)]


def test_the_original_deck_comes_out_the_same():
    """5 e 4 nas primeiras páginas e o produto marcado com estrela sozinho."""
    session, _router = _flyer(NATAL, 10, stars=(9,), model="original")
    assert sorted(len(page.slots) for page in session.document.pages) == [1, 4, 5]
    assert _codes(session) == [str(i) for i in range(10)]


# ---- Nada encosta em nada ---------------------------------------------------------
@pytest.mark.parametrize("shape", [(140, 270), (80, 300), (420, 260)])
@pytest.mark.parametrize("count", range(1, 11))
def test_offers_stay_apart_and_below_the_sign(photo, count, shape):
    _session, page, slots = _page(count, photo(*shape), club_price=2.99, cpf_limit=6)
    boxes = []
    for slot in slots:
        shown = [node for node in _shown(page, slot) if "photo_shadow" not in node.metadata]
        assert {"CLUBE SR", "PROMOÇÃO"} <= {node.text for node in shown if node.kind is NodeKind.TEXT}
        assert any("LIMITE 6 UN POR CPF" == node.text for node in shown if node.kind is NodeKind.TEXT)
        boxes.append([_box(node) for node in shown])
    for box in (box for rows in boxes for box in rows):
        assert box.x >= 8 and box.right <= 1072 and box.y >= 540 and box.bottom <= 1304, (count, shape, box)
    for index, rows in enumerate(boxes):
        for other in (box for later in boxes[index + 1:] for box in later):
            for box in rows:
                across = min(box.right, other.right) - max(box.x, other.x)
                down = min(box.bottom, other.bottom) - max(box.y, other.y)
                assert across <= 1 or down <= 1, (count, shape, box, other)


@pytest.mark.parametrize("count", (1, 2, 5, 8, 10))
def test_date_grows_above_the_validity_tag(count):
    _session, page, _slots = _page(count)
    date = page.node(page.metadata["campaign_date_node"])
    ink = text_ink(date)
    assert date.text == "23 A 24/12/2026" and date.style["font_size"] >= 26 and ink.bottom <= 502 and ink.x > 610


# ---- Preço na tampinha ------------------------------------------------------------
@pytest.mark.parametrize("price, whole", [(2.99, "2"), (12.99, "12"), (129.90, "129"), (1299.90, "1299")])
@pytest.mark.parametrize("count", (1, 2, 5, 8, 10))
def test_any_price_fits_the_bottle_cap_as_one_block(count, price, whole):
    _session, page, slots = _page(count, price=price * 1.1, club_price=price, unit="PCT")
    for slot in slots:
        cap = _cap(slot)
        middle, radius = (cap.x + cap.width / 2, cap.y + cap.height / 2), cap.width * .43  # a parte lisa
        reais, cents, unit = (_part(page, slot, role) for role in ("price_reais", "price_cents", "unit"))
        assert reais.text == whole
        for node in (reais, cents, unit):
            ink = _letters(node)
            corners = [(x, y) for x in (ink.x, ink.right) for y in (ink.y, ink.bottom)]
            assert max(math.dist(middle, corner) for corner in corners) <= radius, (count, price, node.text)
        # Os centavos encolhem junto: nunca ficam do tamanho dos reais.
        assert 2.0 < reais.style["font_size"] / cents.style["font_size"] < 3.0
        assert _letters(reais).right <= _letters(cents).x and _letters(cents).bottom <= _letters(unit).y


def test_two_digits_keep_the_size_of_the_original():
    sizes = {}
    for price in (2.99, 12.99):
        _session, page, slots = _page(8, price=price)
        sizes[price] = _part(page, slots[0], "price_reais").style["font_size"]
    assert sizes[12.99] > sizes[2.99] * .9


# ---- O que acompanha a foto -------------------------------------------------------
def test_promotion_tag_comes_forward_only_when_the_photo_reaches_its_letters(photo):
    for shape, forward in (((140, 270), False), ((80, 300), False), ((420, 260), True)):
        _session, page, slots = _page(8, photo(*shape), club_price=2.99)
        for slot in slots:
            tags = [page.node(node_id) for node_id in slot.metadata["reference_geometry"]["promo_nodes"]]
            image = _part(page, slot, "image")
            assert [tag.z_index > image.z_index for tag in tags] == [forward] * 2, shape
            cap = next(node for node in _shown(page, slot) if node.metadata.get("art") and node.rect.width == _cap(slot).width)
            assert max(tag.z_index for tag in tags) < cap.z_index
            assert tags[0].z_index < tags[1].z_index


def test_the_older_theme_also_keeps_the_tag_in_front_of_wide_photos(photo):
    for layout in memory._memory()["hora-da-gelada"]["layouts"]:
        document = GraphicsDocument(pages=[GraphicsPage()])
        session = GraphicsSession(document)
        for index, slot in enumerate(memory.build_learned_page(session, "hora-da-gelada", layout["id"], city="", date="")):
            assert ref.bind_reference_product(session, slot.id, {"id": str(index), "name": NAME, "price": 3.29, "club_price": 2.99,
                                                                 "unit": "UN", "image_path": photo(420, 260)})
            page, image = session.page, _part(session.page, slot, "image")
            tags = [page.node(node_id) for node_id in slot.metadata["reference_geometry"]["promo_nodes"]]
            words = [_box(page.node(node_id)) for key, node_id in slot.metadata["reference_extra"].items() if key.startswith("promo_")]
            reached = any(min(word.right, image.rect.right) > max(word.x, image.rect.x) and min(word.bottom, image.rect.bottom) > max(word.y, image.rect.y)
                          for word in words)
            assert all((tag.z_index > image.z_index) == reached for tag in tags), layout["id"]
            caps = [node.z_index for node in _shown(page, slot) if node.metadata.get("art") and node not in tags]
            assert not tags or max(tag.z_index for tag in tags) < min(caps), layout["id"]


def test_limit_and_shadow_follow_the_photo(photo):
    gaps = []
    for shape in ((140, 270), (80, 300), (420, 260)):
        _session, page, slots = _page(5, photo(*shape), cpf_limit=6)
        for slot in slots:
            image = _part(page, slot, "image").rect
            limit = _box(page.node(slot.metadata["reference_extra"]["limit"]))
            gaps.append(image.x - limit.right)
            assert limit.y >= image.y - 40 and limit.bottom <= image.bottom + 40
            shadow = next(node for node in _shown(page, slot) if "photo_shadow" in node.metadata).rect
            assert shadow.y < image.bottom < shadow.bottom
    assert all(1 <= gap <= 9 for gap in gaps)


def test_changing_the_price_does_not_move_the_parts(photo):
    """Refazer o texto, abrir de novo ou desfazer deixa tudo no mesmo lugar."""
    session, page, slots = _page(8, photo(420, 260), club_price=2.99, cpf_limit=6)
    before = json.dumps(session.document.to_dict(), sort_keys=True)
    for slot in slots:
        ref.layout_reference_slot(page, slot)
        follow_photo(page, slot)
    assert json.dumps(session.document.to_dict(), sort_keys=True) == before
    again = GraphicsDocument.from_dict(json.loads(before))
    for slot in again.pages[0].slots.values():
        ref.layout_reference_slot(again.pages[0], slot)
    assert json.dumps(again.to_dict(), sort_keys=True) == before


def test_saved_flyers_are_left_alone(photo):
    """Página salva antes desta versão não tem as marcas: nada nela muda de camada nem de lugar."""
    _session, page, slots = _page(8, photo(420, 260), club_price=2.99)
    for slot in slots:
        slot.metadata["reference_geometry"]["spec"].pop("limit", None)
        for node in _shown(page, slot):
            for key in ("tag_layer", "photo_shadow"):
                node.metadata.pop(key, None)
        others = [node for node in _shown(page, slot) if node.id != slot.node_by_role["image"]]
        before = [repr(node) for node in others]
        _part(page, slot, "image").transform.x += 30
        follow_photo(page, slot)
        assert [repr(node) for node in others] == before


# ---- Ligação com o resto do programa ----------------------------------------------
def test_adding_and_removing_products_keeps_the_drawing():
    session, router = _flyer(NATAL, 13, model="original")  # 5 na primeira página e 8 na segunda
    for count in range(1, 11):
        rows = [row["id"] for row in layout_options(session.document.pages[0], count)["layouts"] if row["id"].startswith("pptx:")]
        assert rows == [f"pptx:{LAYOUTS[count]['id']}"]
    first, second = session.document.pages
    moved = next(iter(second.slots))
    assert router.dispatch({"name": "send_to_page", "page_id": first.id, "slot_id": moved, "product_id": second.slots[moved].product_id}).ok
    assert [page.metadata["reference_layout"]["layout"] for page in session.document.pages] == [
        f"pptx:{LAYOUTS[6]['id']}", f"pptx:{LAYOUTS[7]['id']}"]
    assert _codes(session) == [str(i) for i in range(13)]


def test_changing_the_theme_there_and_back():
    session, router = _flyer("hora-da-gelada", 7, model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert [page.metadata["layout_memory"] for page in session.document.pages] == [LAYOUTS[7]["id"]]
    assert _codes(session) == [str(i) for i in range(7)]
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quinta-file"}).ok
    assert _codes(session) == [str(i) for i in range(7)]
    for _ in range(2):
        assert router.dispatch({"name": "undo"}).ok
    assert session.document.pages[0].metadata["campaign_id"] == "hora-da-gelada"


@pytest.mark.parametrize("source, campaign", [
    ("HORA DA GELADA NATAL.xlsx", NATAL), ("Hora da Gelada de Natal 24-12.xlsx", NATAL), ("GELADA NATALINA.xlsx", NATAL),
    ("HORA DA GELADA.xlsx", "hora-da-gelada"), ("NATAL.xlsx", "natal-economia"), ("FIM DE SEMANA NATAL.xlsx", "fim-de-semana-natal")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign


def test_asking_for_the_theme_by_name():
    from srstudio.graphics2.talk import find_campaign
    assert find_campaign("hora da gelada natal") == NATAL
    assert find_campaign("hora da gelada") != NATAL


def test_tv_uses_the_christmas_scenery_and_the_page_with_the_title_free():
    from srstudio.graphics2.tv_scenery import scene_for
    from srstudio.graphics2.wall_export import ART_W, plan_walls, wall_document, wall_top
    session, _router = _flyer(NATAL, 6, model="original")
    assert scene_for(session.document.pages[0], []) == "natal"
    made = wall_document(session.document, plan_walls(session.document)[0])
    assert made.pages[0].metadata["layout_memory"] == LAYOUTS[1]["id"] and wall_top(made) * 1080 / ART_W > 556
