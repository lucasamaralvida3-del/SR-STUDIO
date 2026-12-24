"""Beta 1.35: promoção de um dia sai com "Válidas somente dia"; de um dia a outro, com "Válidas de"."""
from __future__ import annotations

import json

import pytest
from test_personagem_118 import _flyer

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.date_label import NODE, _labels, show_labels, wanted
from srstudio.graphics2.layout_memory import memory_root
from srstudio.graphics2.model import GraphicsDocument

DAY, SPAN = "24/12/2026", "21 A 23/12/2026"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _shown(session, page=None):
    page = page or session.document.pages[0]
    node = page.node(str(page.metadata.get(NODE) or ""))
    return session.document.assets[node.asset_id].metadata["date_label"].rpartition("-")[2] if node else ""


@pytest.mark.parametrize("text, kind", [(DAY, "one"), ("24/12", "one"), ("24/12/2026 ATÉ 23H", "one"), ("24/12/2026 A 24/12/2026", "one"), (SPAN, "span"),
                                        ("30, 31/12 E 01/01/2027", ""), ("30 E 31/12/2026", ""), ("", ""), ("HOJE", "")])
def test_what_the_date_asks_for(text, kind):
    assert wanted(text) == kind


def test_every_piece_exists_and_every_theme_has_one():
    labels = _labels()
    for entry in labels.values():
        for kind in ("one", "span"):
            assert kind not in entry or (memory_root() / "labels" / entry[kind]["file"]).is_file()
    grounds = {item["id"]: item for item in ref.reference_campaign_assets() if item["kind"].startswith("background")}
    assert set(grounds) <= set(labels) and all(labels[key]["art"] == item["sha256"] for key, item in grounds.items())
    layouts = {layout["id"] for value in memory._memory().values() for layout in value["layouts"] if any(text["role"] == "date" for text in layout["texts"])}
    assert {key.partition("#")[0] for key in layouts - set(labels)} == {f"bateu-a-fome-{number}" for number in (2, 3, 4, 6)}  # arte sem frase


@pytest.mark.parametrize("campaign, day, span", [("quinta-file-natal", "one.webp", ""), ("ofertas-acougue-natal", "one.webp", ""), ("ofertas-baby", "one.webp", ""),
                                                 ("quinta-file", "", "span.webp"), ("quarta-cafe", "one.webp", "span.webp"), ("ofertas-especiais", "one.webp", "span.webp"),
                                                 ("limpeza", "one.webp", ""), ("acougue-premiado", "one.webp", ""), ("cafe-natal", "one.webp", "")])
def test_phrase_follows_the_date(campaign, day, span):
    session, router = _flyer(campaign, 6, date=DAY)
    assert _shown(session) == day
    assert router.dispatch({"name": "set_flyer_date", "value": SPAN}).ok
    assert _shown(session) == span
    assert router.dispatch({"name": "undo"}).ok and _shown(session) == day
    assert router.dispatch({"name": "redo"}).ok and _shown(session) == span
    page = session.document.pages[0]
    assert router.dispatch({"name": "edit_text", "node_id": page.metadata["campaign_date_node"], "text": DAY}).ok  # escrita na própria página
    assert _shown(session) == day
    assert sum(bool(node.metadata.get("campaign_date_label")) for node in page.nodes.values()) == bool(day)


def test_changing_the_theme_takes_the_phrase_along():
    session, router = _flyer("quinta-file-natal", 12, date=DAY)
    assert all(_shown(session, page) == "one.webp" for page in session.document.pages)
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quinta-file"}).ok
    assert not any(node.metadata.get("campaign_date_label") for page in session.document.pages for node in page.nodes.values())
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quinta-file-natal"}).ok
    assert all(_shown(session, page) == "one.webp" for page in session.document.pages)


def test_another_background_does_not_get_the_piece():
    session, _router = _flyer("quinta-file-natal", 6, date=DAY)
    page = session.document.pages[0]
    page.node(page.metadata["campaign_background_node"]).asset_id = page.node(page.metadata["campaign_seal_node"]).asset_id
    assert show_labels(session.document) and not _shown(session)


def test_an_old_flyer_gets_the_phrase_when_it_opens():
    session, _router = _flyer("quinta-file-natal", 6, date=DAY)
    page = session.document.pages[0]
    page.remove_node(page.metadata.pop(NODE))
    again = GraphicsDocument.from_dict(json.loads(json.dumps(session.document.to_dict())))
    assert show_labels(again) == 1 and again.pages[0].metadata[NODE] in again.pages[0].nodes
    assert show_labels(again) == 0


def test_the_phrase_stays_above_the_date():
    session, _router = _flyer("quinta-file-natal", 6, date=DAY)
    page = session.document.pages[0]
    label, date = page.node(page.metadata[NODE]), page.node(page.metadata["campaign_date_node"])
    plate = page.node(page.metadata["campaign_date_plate_node"])
    assert label.rect.bottom <= plate.rect.y + 3 and abs(label.rect.x + label.rect.width / 2 - 191) < 8 and label.z_index < plate.z_index < date.z_index
