"""Beta 2.17: cores das ofertas, da barra da cidade e da barra da data, logo trocada no lugar e o encarte Ano Novo de Ofertas."""
from __future__ import annotations

import copy
import json

import pytest
from PIL import Image
from test_escolher_encarte_137 import _click
from test_personagem_118 import _boxes, _codes, _flyer
from test_photo_direct_editing import _wait, editor  # noqa: F401

from srstudio.graphics2 import flyer_colors, flyer_themes
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.contrast import contrast
from srstudio.graphics2.model import GraphicsDocument

NEW, OLD = "reveillon-ofertas-ano-novo", "reveillon-ofertas"
WINE = "#7A0019"
ALL = ["slots", "city", "date"]


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _look(session) -> list:
    return [[(node.name, copy.deepcopy(node.style), node.visible, repr(node.transform), node.text) for node in page.nodes.values()] for page in session.document.pages]


def _pixel(session, x: int, y: int, page: int = 0) -> tuple[int, int, int]:
    from srstudio.graphics2.export_output import draw_page
    return draw_page(session.document, page, 1080).convert("RGB").getpixel((x, y))


def _near(one, two: str) -> bool:
    return max(abs(a - int(two[i:i + 2], 16)) for a, i in zip(one, (1, 3, 5), strict=True)) <= 4


def _plate(page):
    return next(node for node in page.nodes.values() if node.metadata.get("campaign_date_plate"))


@pytest.mark.parametrize(("campaign", "count", "model"), [(NEW, 8, "original"), ("terca-verde", 12, "grade"), ("quinta-file", 5, "original"), ("ofertas-bebidas", 1, "original"),
                                                          ("fim-de-semana-natal", 9, "original"), ("ano-novo", 12, "original")])
def test_tudo_muda_de_cor_e_volta_igual(campaign, count, model):
    session, router = _flyer(campaign, count, model=model, date="28 A 31/12/2026")
    before = _look(session)
    assert router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": WINE}).ok
    for page in session.document.pages:
        assert _plate(page).style["fill"] == WINE
        bars = [node for node in page.nodes.values() if node.metadata.get("campaign_city_bar")]
        assert len(bars) == 2 and {node.style["fill"] for node in bars} == {WINE}
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": "#ffeb3b"})
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": ""})
    assert _look(session) == before
    assert not any(flyer_colors.KEY in page.metadata for page in session.document.pages)
    for _ in range(3):
        assert router.dispatch({"name": "undo"}).ok
    assert _look(session) == before


@pytest.mark.parametrize("campaign", ["terca-verde", "quinta-file", NEW])
def test_a_barra_da_cidade_fica_toda_na_cor_nova(campaign):
    session, router = _flyer(campaign, 3, date="31/12/2026")
    router.dispatch({"name": "set_flyer_colors", "parts": ["city"], "color": "#D81B60"})
    for x, y in ((40, 1300), (540, 1299), (1040, 1300), (3, 1346), (1076, 1346), (30, 1323)):
        assert _near(_pixel(session, x, y), "#D81B60"), (x, y)
    page = session.document.pages[0]
    assert _plate(page).style["fill"] != "#D81B60"  # só a parte pedida
    assert not any(node.style.get("fill") == "#D81B60" for slot in page.slots.values() for node in flyer_colors._pieces(page, slot))


def test_a_letra_continua_legivel_em_cor_clara():
    session, router = _flyer("terca-verde", 9, model="original", date="31/12/2026")
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": "#FFEB3B"})
    page = session.document.pages[0]
    city, date = page.node(page.metadata["campaign_city_node"]), page.node(page.metadata["campaign_date_node"])
    assert contrast(city.style["color"], "#FFEB3B") >= 3 and contrast(date.style["color"], "#FFEB3B") >= 3
    for slot in page.slots.values():
        price = page.node(slot.node_by_role["integer"]) if "integer" in slot.node_by_role else page.node(slot.metadata["price_block"]["integer_node"])
        assert contrast(price.style["color"], "#FFEB3B") >= 3


def test_a_cor_continua_ao_trocar_layout_data_e_cidade_e_recomeca_em_outro_encarte():
    from srstudio.graphics2.layout_swap import layout_options
    session, router = _flyer("terca-verde", 6, model="original", date="31/12/2026")
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": WINE})
    page = session.document.pages[0]
    other = next(row["id"] for row in layout_options(page)["layouts"] if row["id"] != (page.metadata.get("reference_layout") or {}).get("layout"))
    assert router.dispatch({"name": "swap_page_layout", "layout_id": other}).ok
    router.dispatch({"name": "set_flyer_date", "value": "02/01/2027"})
    page = session.document.pages[0]
    assert all(slot.metadata["color_hex"] == WINE for slot in page.slots.values()) and _plate(page).style["fill"] == WINE
    usual = ref.CAMPAIGN_STYLE["terca-verde"]["color"]
    assert not any(usual in (node.style.get("fill"), node.style.get("color")) for slot in page.slots.values() for node in flyer_colors._pieces(page, slot))
    router.dispatch({"name": "set_flyer_colors", "parts": ["slots"], "color": ""})
    assert all(slot.metadata["color_hex"] == usual for slot in page.slots.values())
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": WINE})
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quinta-file"}).ok
    page = session.document.pages[0]
    assert flyer_colors.KEY not in page.metadata and not any(node.metadata.get("campaign_city_bar") or node.style.get("fill") == WINE for node in page.nodes.values())
    assert _codes(session) == [str(i) for i in range(6)]


def test_so_uma_pagina_e_guardar_e_abrir(tmp_path):
    session, router = _flyer("terca-verde", 23, model="original", date="31/12/2026")
    first, second = session.document.pages[:2]
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": WINE, "page_ids": [first.id]})
    assert first.metadata[flyer_colors.KEY] == dict.fromkeys(ALL, WINE) and flyer_colors.KEY not in second.metadata
    again = GraphicsDocument.from_dict(json.loads(json.dumps(session.document.to_dict())))
    assert again.pages[0].metadata[flyer_colors.KEY] == dict.fromkeys(ALL, WINE)


def test_cor_invalida_e_encarte_vazio_explicam():
    session, router = _flyer("terca-verde", 3)
    before = _look(session)
    for wrong in ("azul", "#12", "#GGGGGG"):
        assert not router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": wrong}).ok
    assert not router.dispatch({"name": "set_flyer_colors", "parts": [], "color": WINE}).ok
    assert _look(session) == before
    assert flyer_colors.clean("#ff7a0019") == WINE  # o Windows manda com a transparência na frente


def test_oferta_que_e_desenho_avisa_que_nao_muda():
    _session, router = _flyer("ano-novo", 12, date="31/12/2026")
    made = router.dispatch({"name": "set_flyer_colors", "parts": ["slots"], "color": WINE})
    assert made.ok and ("desenho pronto" in made.message) == made.payload["drawn"]


def test_a_logo_troca_no_mesmo_lugar(tmp_path):
    session, router = _flyer("terca-verde", 23, model="original", date="31/12/2026")
    seals = [flyer_colors._seal(page) for page in session.document.pages]
    place = seals[0].rect.normalized()
    assert router.dispatch({"name": "set_flyer_logo", "logo_id": f"ref:{NEW}:seal"}).ok
    for seal in seals:
        assert session.document.assets[seal.asset_id].sha256 == ref._campaign_asset(NEW, "seal")["sha256"]
    tiny = tmp_path / "minha logo.png"  # uma logo larga, com muita sobra transparente em volta
    picture = Image.new("RGBA", (1000, 1000))
    picture.paste((200, 0, 0, 255), (100, 400, 900, 600))
    picture.save(tiny)
    assert router.dispatch({"name": "set_flyer_logo", "path": tiny.as_uri()}).ok
    now = seals[0].rect.normalized()
    drawn = (now.x + now.width * .1, now.x + now.width * .9, now.y + now.height * .4, now.y + now.height * .6)
    assert drawn[0] >= place.x - 1 and drawn[1] <= place.right + 1 and drawn[1] - drawn[0] > place.width * .9
    assert abs((drawn[2] + drawn[3]) / 2 - (place.y + place.height / 2)) < 2
    router.dispatch({"name": "undo"})
    router.dispatch({"name": "undo"})
    assert session.document.pages[0].node(session.document.pages[0].metadata["campaign_seal_node"]).rect.normalized() == place


def test_logo_estragada_ou_sem_lugar_explica(tmp_path):
    session, router = _flyer("terca-verde", 3)
    (tmp_path / "x.png").write_text("isto não é imagem")
    before = _look(session)
    assert not router.dispatch({"name": "set_flyer_logo", "path": str(tmp_path / "x.png")}).ok
    assert not router.dispatch({"name": "set_flyer_logo", "logo_id": "não existe"}).ok
    assert _look(session) == before
    _old, router = _flyer("ano-novo", 12)
    assert "parte do desenho" in router.dispatch({"name": "set_flyer_logo", "logo_id": f"ref:{NEW}:seal"}).message


def test_pagina_nova_do_mesmo_encarte_nasce_com_as_cores():
    from srstudio.graphics2.layout_library import apply_library_layout
    session, router = _flyer("terca-verde", 6, model="original", date="31/12/2026")
    router.dispatch({"name": "set_flyer_colors", "parts": ALL, "color": WINE})
    router.dispatch({"name": "set_flyer_logo", "logo_id": f"ref:{NEW}:seal"})
    assert apply_library_layout(session, "sr:3")["pages"] == 2
    for page in session.document.pages[:2]:
        assert page.metadata[flyer_colors.KEY] == dict.fromkeys(ALL, WINE) and all(slot.metadata["color_hex"] == WINE for slot in page.slots.values())
        assert session.document.assets[flyer_colors._seal(page).asset_id].sha256 == ref._campaign_asset(NEW, "seal")["sha256"]


# ---- Encarte Ano Novo de Ofertas ---------------------------------------------------------------
def test_ano_novo_de_ofertas_e_o_reveillon_com_outra_logo():
    assert ref._campaign_asset(NEW, "background")["sha256"] == ref._campaign_asset(OLD, "background")["sha256"]
    assert ref._campaign_asset(NEW, "seal")["sha256"] != ref._campaign_asset(OLD, "seal")["sha256"]
    rows = {row["id"]: row for row in flyer_themes.flyer_themes()}
    assert rows[NEW]["group"] == "Datas e festas" and rows[NEW]["picture"] and rows[NEW]["seal"]
    for count in (1, 2, 3, 6, 9, 10, 11, 23):
        session, _router = _flyer(NEW, count, model="original", date="01/01/2027")
        usual, _other = _flyer(OLD, count, model="original", date="01/01/2027")
        assert _codes(session) == [str(i) for i in range(count)]
        for page, same in zip(session.document.pages, usual.document.pages, strict=True):
            assert [(b.x, b.y, b.right, b.bottom) for b in _boxes(page, strip=True)] == [(b.x, b.y, b.right, b.bottom) for b in _boxes(same, strip=True)]


@pytest.mark.parametrize(("name", "campaign"), [("ANO NOVO DE OFERTAS.xlsx", NEW), ("ANO NOVO.xlsx", "ano-novo"), ("RÉVEILLON DE OFERTAS.xlsx", OLD), ("TERÇA VERDE ANO NOVO.xlsx", "terca-verde-ano-novo")])
def test_o_nome_da_planilha_abre_ele(name, campaign):
    assert ref.hinted_campaign(name) == campaign


# ---- Na tela -------------------------------------------------------------------------------------
def test_o_painel_muda_a_cor_e_a_logo_com_um_clique(editor):  # noqa: F811
    app, window, bridge, problems, _engine = editor
    window.resize(1600, 950)
    session = bridge.router.session
    session.document.metadata["products"] = [{"id": str(i), "code": f"c{i}", "name": f"PRODUTO {i}", "price": i + 2.99, "unit": "UN"} for i in range(6)]
    assert json.loads(bridge.dispatch(json.dumps({"name": "apply_reference_promotion", "campaign_id": "terca-verde", "model": "original", "date": "31/12/2026"})))["ok"]
    window.setProperty("studioSection", 6)
    _wait(app, 600)
    problems.clear()
    _click(app, window, "lookPart_city")
    _click(app, window, "lookShade_D32F2F")
    page = session.page
    assert page.metadata[flyer_colors.KEY] == {"city": "#D32F2F"}
    _click(app, window, "lookPart_all")
    _click(app, window, "lookShade_7A0019")
    assert session.page.metadata[flyer_colors.KEY] == dict.fromkeys(ALL, WINE)
    _click(app, window, "lookReset")
    assert flyer_colors.KEY not in session.page.metadata
    _click(app, window, "lookLogos")
    _wait(app, 400)
    _click(app, window, f"lookLogo_{json.loads(bridge.flyerLogosJson())[0]['id']}")
    assert session.page.metadata["campaign_seal_asset"] == json.loads(bridge.flyerLogosJson())[0]["id"]
    assert not problems, problems
    import os
    if os.environ.get("FOTO"):
        window.grabWindow().save(os.environ["FOTO"])
