"""Beta 83: preços, desfazer leve, leitura dos nomes e nomes no produto certo."""
from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Decimal

import pytest

from srstudio.core.models import to_decimal
from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import BindingRole, GraphicsDocument, GraphicsPage
from srstudio.graphics2.operations import GraphicsSession, _price_parts
from srstudio.graphics2.reference_flyers import bind_reference_product


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _products(count):
    return [{"id": str(i), "code": str(i), "name": f"PRODUTO {i} 500G", "price": i + 2.99, "unit": "UN"}
            for i in range(count)]


@pytest.mark.parametrize("value, parts", [
    ("1.299,90", ("1299", ",90")), ("1,299.90", ("1299", ",90")), ("R$ 7,49", ("7", ",49")), (7.5, ("7", ",50")),
    ("2,99 UN", ("2", ",99")), ("7.49/kg", ("7", ",49")), ("R$2,99 cada", ("2", ",99")), ("9,99 o litro", ("9", ",99")),
    ("3 por 10", ("", "")), ("grátis", ("", "")), (float("nan"), ("", "")), (float("inf"), ("", "")), (None, ("", "")),
])
def test_price_formats(value, parts):
    assert _price_parts(value) == parts


def test_decimal_reader_keeps_old_results_and_rejects_nan():
    assert to_decimal("12,90") == Decimal("12.90") and to_decimal("1.299,90") == Decimal("1299.90")
    assert to_decimal(Decimal("nan")) is None and to_decimal("nan") is None
    assert to_decimal("3 UN") is None  # quantidade com texto continua sem virar número


def test_one_bad_price_does_not_stop_the_whole_flyer():
    products = _products(12)
    products[3]["price"] = float("nan")
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = products
    result = GraphicsCommandRouter(session).dispatch(
        {"name": "apply_reference_promotion", "campaign_id": "pescados"})
    assert result.ok and result.payload["missing_price"] == ["PRODUTO 3 500G"]


def test_serialization_matches_the_dataclasses_and_is_independent():
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(8)
    GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion"})
    data = session.document.to_dict()
    for node_id, node in session.page.nodes.items():
        assert data["pages"][0]["nodes"][node_id] == asdict(node)
        data["pages"][0]["nodes"][node_id]["style"]["x"] = 1
        assert "x" not in node.style


def test_undo_history_shares_what_did_not_change():
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(30)
    router = GraphicsCommandRouter(session)
    router.dispatch({"name": "apply_reference_promotion", "model": "grade"})
    node_id = next(key for key, node in session.page.nodes.items() if not node.locked and node.kind.value == "text")
    session.select(node_id)
    states = [session.document.to_dict()]
    for _ in range(6):
        session.move_selected(5, 3)
        states.append(session.document.to_dict())
    last, previous = session.history._undo[-1], session.history._undo[-2]
    assert last.before["pages"][1]["nodes"] == last.after["pages"][1]["nodes"]
    other = next(key for key in last.after["pages"][0]["nodes"] if key != node_id)
    assert last.after["pages"][0]["nodes"][other] is previous.after["pages"][0]["nodes"][other]
    for expected in reversed(states[:-1]):
        assert session.undo() and session.document.to_dict() == expected
        session.page.nodes[node_id].style["sujeira"] = 1  # mexer fora do histórico não pode contaminá-lo
    for expected in states[1:]:
        assert session.redo() and session.document.to_dict() == expected


def test_redo_also_restores_the_remembered_model():
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(5)
    router = GraphicsCommandRouter(session)
    router.dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "model": "grade"})
    done = session.document.to_dict()
    assert session.undo() and "reference_model" not in session.document.metadata
    assert session.redo() and session.document.to_dict() == done


def test_weekend_layout_puts_each_name_with_its_own_product():
    layout = next(item for item in memory._memory()["fds-ofertao"]["layouts"] if item["id"] == "fds-ofertao-4")
    for slot in layout["slots"]:
        photo, name = slot["image_original"], slot["name"]
        assert abs(name["cy"] - photo[1]) < 75 or photo[1] < name["cy"] < photo[1] + photo[3], name["text"]


def test_almost_every_name_is_readable():
    sizes = []
    name = "LEITE EM PÓ CAMPONESA INTEGRAL 400G"
    for campaign, data in memory._memory().items():
        for layout in data["layouts"]:
            document = GraphicsDocument()
            document.add_page(GraphicsPage())
            session = GraphicsSession(document)
            for index, slot in enumerate(memory.build_learned_page(session, campaign, layout["id"], city="", date="")):
                bind_reference_product(session, slot.id, {"id": str(index), "name": name, "price": 9.9})
                sizes.append(session.page.node(slot.node_by_role[BindingRole.NAME.value]).style["font_size"])
    assert sum(size < 12 for size in sizes) <= len(sizes) * .06
    assert json.dumps(sizes)
