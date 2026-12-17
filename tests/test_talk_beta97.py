"""Pedidos escritos como a pessoa fala."""
from __future__ import annotations

import pytest
from test_flyer_check_beta91 import _built, _kinds, _price, _slot
from test_sheet_sections_beta88 import HEADER, _sheet, isolated_home  # noqa: F401

from srstudio.graphics2.page_lead import lead_slots
from srstudio.graphics2.talk import split_requests, talk, understand

BEEF = [(1, "KG", "ACÉM BOVINO", 45.0, 37.86), (2, "KG", "PONTA DE PICANHA NELORE", 69.0, 49.84), (3, "KG", "FÍGADO BOVINO", 22.0, 18.79),
        (4, "KG", "COSTELA GAÚCHA", 35.0, 28.64), (5, "KG", "COSTELA RIPA", 33.0, 27.86), (6, "KG", "LINGUIÇA TOSCANA", 29.0, 23.89),
        (7, "KG", "BACON EM CUBOS", 40.0, 31.5), (8, "KG", "MAMINHA BOVINA", 60.0, 48.69)]


def _flyer(tmp_path, left_out=(8,)):
    router = _built(_sheet(tmp_path / "a.xlsx", (("OFERTA QUINTA FILÉ SANJU 17/12/2026", HEADER, [(*row, None) for row in BEEF]),)),
                    campaign_id="quinta-file", by_section=False)
    for code in left_out:
        _page, slot = _slot(router.session, code)
        assert router.dispatch({"name": "remove_from_page", "slot_id": slot.id}).ok
    return router


def _say(router, text, **picked):
    return talk(router, text, picked)


def _codes(session):
    return {s.metadata["original_product_snapshot"]["code"] for p in session.document.pages for s in p.slots.values() if s.product_id}


def test_one_sentence_becomes_separate_requests() -> None:
    assert split_requests("Destaca a picanha, tira o fígado e muda o fundo para churrasco") == [
        "destaca a picanha", "tira o figado", "muda o fundo para churrasco"]
    assert split_requests("picanha a 49,90") == ["picanha a 49,90"]
    assert split_requests("muda o fundo para churrasco, acém a 19,90 e destaca o bacon") == ["muda o fundo para churrasco", "acem a 19,90", "destaca o bacon"]
    assert split_requests("troca a costela ripa pelo café com leite") == ["troca a costela ripa pelo cafe com leite"]


def test_the_whole_conversation(tmp_path) -> None:
    router = _flyer(tmp_path)
    session = router.session
    found = _say(router, "Destaca a picanha, tira o fígado e muda o fundo para churrasco")
    assert [line["ok"] for line in found["lines"]] == [True] * 3, found
    assert {s.metadata["original_product_snapshot"]["code"] for s in lead_slots(session.page)} == {"2"}
    assert "3" not in _codes(session) and session.page.metadata["campaign_id"] == "ofertas-churrasco"
    assert found["changed"] == 3
    for _ in range(3):
        assert router.dispatch({"name": "undo"}).ok
    assert "3" in _codes(session) and session.page.metadata["campaign_id"] == "quinta-file"


@pytest.mark.parametrize("text, price", [("picanha a 47,90", "47,90"), ("muda o preço da picanha para 46", "46,00"), ("preço da picanha para R$ 45,5", "45,50"),
                                        ("coloca a picanha por 44 reais e 90", "44,90")])
def test_price_is_understood_in_many_ways(tmp_path, text: str, price: str) -> None:
    router = _flyer(tmp_path)
    found = _say(router, text)
    assert found["lines"][0]["ok"], found
    assert _price(*_slot(router.session, 2)) == price
    assert _kinds(router.session).count("price") == 1  # a conferência continua avisando que a planilha diz outro valor


def test_ambiguous_product_is_asked_and_the_answer_is_used(tmp_path) -> None:
    router = _flyer(tmp_path)
    found = _say(router, "tira a costela")
    assert not found["changed"] and {c["label"] for c in found["choices"]} == {"COSTELA GAÚCHA", "COSTELA RIPA"}
    chosen = next(c for c in found["choices"] if c["label"] == "COSTELA RIPA")
    again = talk(router, chosen["request"], {chosen["key"]: chosen["id"]})
    assert again["lines"][0]["ok"] and "5" not in _codes(router.session) and "4" in _codes(router.session)


def test_put_replace_swap_and_photo(tmp_path) -> None:
    router = _flyer(tmp_path)
    session = router.session
    assert _say(router, "coloca a maminha")["lines"][0]["ok"] and "8" in _codes(session)
    assert router.dispatch({"name": "undo"}).ok
    assert _say(router, "troca o fígado pela maminha")["lines"][0]["ok"]
    assert "3" not in _codes(session) and "8" in _codes(session) and _kinds(session) == ["outside"]
    _page, acem = _slot(session, 1)
    _page, bacon = _slot(session, 7)
    ids = acem.id, bacon.id
    assert _say(router, "troca o acem com o bacom")["lines"][0]["ok"]  # com erro de digitação
    assert (_slot(session, 7)[1].id, _slot(session, 1)[1].id) == ids
    page, slot = _slot(session, 1)
    node = page.node(slot.node_by_role["image"])
    if node.visible:
        width = node.transform.width
        assert _say(router, "aumenta a foto do acém")["lines"][0]["ok"]
        assert page.node(slot.node_by_role["image"]).transform.width == pytest.approx(width * 1.15)


def test_city_date_pages_and_actions(tmp_path) -> None:
    router = _flyer(tmp_path)
    session = router.session
    assert _say(router, "muda a cidade para nova ponte, muda a data para 18/12/2026")["changed"] == 2
    assert session.page.metadata["campaign_city"] == "nova-ponte" and session.page.metadata["campaign_date_display"] == "18/12/2026"
    assert _say(router, "duplica a página")["lines"][0]["ok"] and len(session.document.pages) == 2
    assert _say(router, "vai para a página 1")["lines"][0]["ok"] and session.document.active_page_id == session.document.pages[0].id
    assert _say(router, "exporta em vídeo")["action"] == "export:video"
    assert _say(router, "confere o encarte")["action"] == "check"
    assert not _say(router, "leva o acém para a página 9")["lines"][0]["ok"]


def test_natal_background_keeps_products_and_prices(tmp_path) -> None:
    router = _flyer(tmp_path)
    session = router.session
    before = _codes(session)
    found = _say(router, "muda o fundo para natal da economia")
    assert found["lines"][0]["ok"], found
    assert {p.metadata["campaign_id"] for p in session.document.pages} == {"natal-economia"} and _codes(session) == before
    assert not {"price", "no_price", "date", "city"} & set(_kinds(session))
    assert _say(router, "muda o fundo para limpeza")["lines"][0]["ok"] and _codes(session) == before
    assert session.page.metadata["campaign_id"] == "ofertas-limpeza"


def test_text_added_by_hand_survives_the_new_background(tmp_path) -> None:
    router = _flyer(tmp_path)
    assert router.dispatch({"name": "add_text", "text": "SÓ HOJE", "x": 100, "y": 500, "width": 300, "height": 60}).ok
    assert _say(router, "fundo de churrasco")["lines"][0]["ok"]
    assert any(node.text == "SÓ HOJE" for node in router.session.page.nodes.values())


def test_what_is_not_understood_changes_nothing(tmp_path) -> None:
    router = _flyer(tmp_path)
    before = router.session.document.to_dict()
    for text in ("qual o sentido da vida", "tira a lasanha", "destaca", "muda o fundo para unicórnio"):
        step = understand(router.session, split_requests(text)[0])
        assert step.error and not step.commands, text
    assert router.session.document.to_dict() == before
