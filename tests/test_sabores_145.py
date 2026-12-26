"""Beta 1.45: "Bateu a Fome Aí?" novo e os sabores do banner individual."""
from __future__ import annotations

import pytest
from test_personagem_118 import _flyer
from test_photo_direct_editing import _center, _errors, _item, _wait, editor  # noqa: F401

from srstudio.graphics2 import flavors, flyer_themes, layout_memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.campaign_change import change_campaign

NEW = "bateu-a-fome-novo"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _nodes(session):
    page = session.page
    slot = next(iter(page.slots.values()))
    return slot, {key: page.node(node_id) for key, node_id in slot.metadata["flavor_nodes"].items()}


def _write(router, slot, text, **more):
    return router.dispatch({"name": "update_product_data", "product_id": slot.product_id, "cascade": True, "changes": {"flavors": text, **more}})


def test_written_flavors_are_read():
    assert flavors.flavor_list("Chocolate, morango; Chocolate") == ["CHOCOLATE", "MORANGO"]
    assert flavors.flavor_list("chocolate e morango") == ["CHOCOLATE", "MORANGO"]
    assert flavors.flavor_list(" , ") == flavors.flavor_list(None) == []
    assert len(flavors.flavor_list([f"Sabor {i}" for i in range(40)])) == flavors.MOST


def test_only_the_single_banner_of_this_flyer_has_the_place():
    places = {(campaign, layout["count"]) for campaign, value in layout_memory._memory().items() for layout in value["layouts"]
              for slot in layout["slots"] if "flavors" in slot}
    assert places == {(NEW, 1)}
    session, _router = _flyer(NEW, 4, model="original")
    assert not any(flavors.has_place(slot) for slot in session.page.slots.values())
    session, _router = _flyer("bateu-a-fome", 1, model="original")
    assert not any(flavors.has_place(slot) for slot in session.page.slots.values())


def test_block_appears_with_flavors_and_vanishes_without_them():
    session, router = _flyer(NEW, 1, model="original")
    slot, nodes = _nodes(session)
    assert not any(node.visible for node in nodes.values())
    assert _write(router, slot, "Chocolate, Morango").ok
    slot, nodes = _nodes(session)
    assert nodes["title"].visible and nodes["line"].visible and nodes["title"].text == "SABORES"
    assert [row.strip("• ") for row in nodes["first"].text.split("\n")] == ["CHOCOLATE", "MORANGO"] and not nodes["second"].visible
    assert router.dispatch({"name": "undo"}).ok
    assert not any(node.visible for node in _nodes(session)[1].values())
    assert router.dispatch({"name": "redo"}).ok
    assert _nodes(session)[1]["title"].visible
    assert _write(router, _nodes(session)[0], "").ok
    assert not any(node.visible for node in _nodes(session)[1].values())


@pytest.mark.parametrize("count", [1, 2, 3, 4, 6, 8, 12])
@pytest.mark.parametrize("club", [False, True])
def test_many_flavors_fit_away_from_the_price_the_photo_and_the_drawing(count, club):
    names = ["Chocolate", "Morango", "Ovomaltine", "Doce de leite", "Baunilha", "Creme", "Flocos", "Napolitano", "Leite Ninho", "Coco", "Uva", "Açaí com banana"]
    session, router = _flyer(NEW, 1, model="original")
    slot = _nodes(session)[0]
    assert _write(router, slot, ", ".join(names[:count]), **({"app_price": 9.9, "cpf_limit": "3"} if club else {})).ok
    slot, nodes = _nodes(session)
    page = session.page
    shown = [node for key, node in nodes.items() if node.visible and key in ("first", "second")]
    assert sum(len(node.text.split("\n")) for node in shown) == count
    floor = 0.0
    pill = page.node(slot.metadata["reference_extra"]["pill"])
    if club:
        assert pill.visible
        floor = pill.rect.bottom
    title = nodes["title"].style["font_size"]
    middle = nodes["title"].rect.y + nodes["title"].rect.height / 2
    assert middle - title * .45 >= max(floor, 950)
    for node in shown:
        assert node.style["font_size"] >= flavors.SMALLEST - .01
        assert node.rect.x >= 100 and node.rect.right <= 462, (node.text, node.rect)
        assert node.rect.bottom <= 1155
    if len(shown) == 2:
        assert shown[0].rect.right <= shown[1].rect.x + 1


def test_flavors_stay_when_the_flyer_changes_and_comes_back():
    session, router = _flyer(NEW, 1, model="original")
    _write(router, _nodes(session)[0], "Chocolate, Morango")
    change_campaign(session, "show-de-ofertas")
    slot = next(iter(session.page.slots.values()))
    assert session.page.metadata["campaign_id"] == "show-de-ofertas" and not flavors.has_place(slot)
    change_campaign(session, NEW)
    _slot, nodes = _nodes(session)
    assert nodes["title"].visible and "MORANGO" in nodes["first"].text


def test_price_change_keeps_the_flavors():
    session, router = _flyer(NEW, 1, model="original")
    _write(router, _nodes(session)[0], "Chocolate, Morango")
    slot = _nodes(session)[0]
    assert router.dispatch({"name": "update_product_data", "product_id": slot.product_id, "cascade": True, "changes": {"price": "12,99"}}).ok
    assert _nodes(session)[1]["first"].visible


def test_new_one_comes_first_and_the_old_one_is_marked():
    rows = [row for group in flyer_themes.THEMES.values() for row in group]
    fome = [row for row in rows if row[0].startswith("bateu-a-fome")]
    assert [(row[0], row[2]) for row in fome] == [(NEW, "Novo"), ("bateu-a-fome", "Antigo")]
    assert ref.hinted_campaign("QUARTA CAFÉ LANCHONETE.xlsx") == NEW


def test_window_shows_the_field_only_where_there_is_a_place(editor):  # noqa: F811
    from PySide6.QtCore import QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, problems, _engine = editor
    dialog, field = window.findChild(QObject, "productEditor"), window.findChild(QObject, "editFlavors")

    def open_window():
        QMetaObject.invokeMethod(window, "fitPage")
        _wait(app, 150)
        slot = next(s for s in bridge.router.session.page.slots.values() if s.product_id)
        point = _center(_item(window, f"sceneNode-{slot.node_by_role['price_reais']}"))
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
        QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
        _wait(app, 250)
        assert dialog.property("visible") and dialog.property("slotId") == slot.id

    open_window()
    assert not field.property("visible")
    QMetaObject.invokeMethod(dialog, "close")
    session = bridge.router.session
    session.document.metadata["products"] = [{"id": "s1", "code": "1", "name": "MILK SHAKE SR 400ML", "price": 11.85, "unit": "UN"}]
    assert bridge.router.dispatch({"name": "apply_reference_promotion", "campaign_id": NEW, "city": "nova-ponte", "date": "15/03/2027"}).ok
    session.document.active_page_id = next(page.id for page in session.document.pages if page.metadata.get("campaign_id") == NEW)
    bridge.sceneChanged.emit()
    _wait(app, 300)
    open_window()
    assert field.property("visible") and field.property("text") == ""
    field.setProperty("text", "Chocolate, Morango")
    QMetaObject.invokeMethod(window, "saveProductEditor")
    _wait(app, 250)
    assert _nodes(session)[1]["title"].visible
    open_window()
    assert field.property("text") == "Chocolate, Morango"
    assert not _errors(problems)
