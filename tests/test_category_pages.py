"""Beta 84: separar por categoria na montagem automática."""
from __future__ import annotations

import json

import pytest

from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.product_categories import category_of, category_of_name, split_by_category

SHEET = {
    "cesta": ["MOLHO DE TOMATE DEZ 300G", "ARROZ PATOSUL 5KG", "FEIJÃO CARIOCA 1KG", "ÓLEO DE SOJA ABC 900ML",
              "AÇÚCAR DELTA 5KG", "CAFÉ IRAÍ 500G", "LEITE TRIANGULO 1L", "MACARRÃO SAFRA 500G", "FARINHA DE TRIGO SOL 1KG",
              "EXTRATO ELEFANTE 300G", "SARDINHA COQUEIRO 125G", "MAIONESE HEINZ 390G", "BOLACHA NIKITO 120G",
              "CHOCOLATE TALENTO 85G"],
    "higiene": ["SABONETE LUX 85G", "CREME DENTAL COLGATE 180G", "PAPEL HIGIÊNICO DUETTO 12X1", "SHAMPOO SEDA 325ML"],
    "limpeza": ["SABÃO EM PÓ OMO 2,2KG", "DETERGENTE YPÊ 500ML", "ÁGUA SANITÁRIA QBOA 2L", "AMACIANTE DOWNY 1L"],
    "bebidas": ["CERVEJA SKOL 350ML", "REFRIGERANTE GOLE 2L", "SUCO DEL VALLE 1L", "ÁGUA MINERAL 500ML"],
    "acougue": ["ACÉM BOVINO"], "hortifruti": ["BANANA PRATA", "TOMATE PERA"],
}
# Beta 92: setor com menos de 6 produtos divide a página com o mais parecido.
ORDER = ["cesta", "limpos", "resto"]
TOGETHER = {"higiene": "limpos", "limpeza": "limpos", "bebidas": "resto", "acougue": "resto", "hortifruti": "resto"}


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _products():
    # Embaralhado como nas planilhas: a ordem dos setores não vem pronta.
    rows = [(category, name) for category, names in SHEET.items() for name in names]
    rows = rows[::3] + rows[1::3] + rows[2::3]
    return [{"id": str(i), "code": str(i), "name": name, "price": i + 2.99, "unit": "UN"}
            for i, (_, name) in enumerate(rows)]


def _expected(name):
    category = next(key for key, names in SHEET.items() if name in names)
    return TOGETHER.get(category, category)


@pytest.mark.parametrize("category, names", SHEET.items())
def test_names_go_to_their_sector(category, names):
    assert {category_of_name(name) for name in names} == {category}


@pytest.mark.parametrize("name, category", [
    ("MILHO VERDE BANDEJA", "hortifruti"), ("MILHO VERDE QUERO 170G", "cesta"), ("MAÇÃ DO PEITO NOVILHA", "acougue"),
    ("MAÇÃ NACIONAL", "hortifruti"), ("LEITE CONDENSADO ITAMBÉ 395G", "cesta"), ("BEBIDA LÁCTEA PULSI 480G", "frios"),
    ("BEBIDA WHISKY RED LABEL 1L", "bebidas"), ("PAPEL TOALHA SORELLA 2X1", "limpeza"), ("TOALHA UMEDECIDA PANDA", "higiene"),
    ("ÁGUA DE COCO SOCOCO 1L", "bebidas"), ("PÃO DE QUEIJO CONGELADO 1KG", "frios"), ("PÃO FRANCÊS", "padaria"),
    ("PÊSSEGO", "hortifruti"), ("PÊSSEGO CALDA GB 450G", "cesta"), ("PIMENTÃO VERDE", "hortifruti"),
    ("CREME DE LEITE ITAMBÉ 200G", "cesta"), ("CREME PENTEAR PANTENE 240G", "higiene"), ("RAÇÃO TITAN 15KG", "casa"),
    ("PRODUTO DESCONHECIDO XYZ", "cesta"),
])
def test_tricky_names(name, category):
    assert category_of_name(name) == category


def test_sheet_section_wins_unless_ambiguous():
    assert category_of({"name": "PRODUTO X", "category": "Bebidas"}) == "bebidas"
    assert category_of({"name": "DETERGENTE YPÊ", "department": "HIGIENE E LIMPEZA"}) == "limpeza"
    assert category_of({"name": "SABONETE LUX", "department": "HIGIENE E LIMPEZA"}) == "higiene"


def test_groups_follow_the_requested_order_and_small_ones_share_a_page():
    products = _products()
    groups = split_by_category(products, [p["id"] for p in products])
    assert [group["label"] for group in groups] == ["Cesta básica", "Higiene e limpeza", "Bebidas, hortifruti e açougue"]
    names = {p["id"]: p["name"] for p in products}
    assert [names[code] for code in groups[0]["ids"][:5]] == [
        "ARROZ PATOSUL 5KG", "FEIJÃO CARIOCA 1KG", "AÇÚCAR DELTA 5KG", "ÓLEO DE SOJA ABC 900ML", "CAFÉ IRAÍ 500G"]


@pytest.mark.parametrize("campaign, model", [
    ("ofertas-economia", "original"), ("ofertas-economia", "grade"), ("muito-economia", ""), ("fim-de-ano", "")])
def test_pages_only_mix_grouped_sectors_and_preview_matches_the_result(campaign, model):
    session = GraphicsSession(GraphicsDocument())
    products = session.document.metadata["products"] = _products()
    names = {p["id"]: p["name"] for p in products}
    before = session.document.to_dict()
    router = GraphicsCommandRouter(session)
    command = {"campaign_id": campaign, "model": model, "by_category": True}
    preview = router.dispatch({"name": "preview_reference_promotion", **command}).payload["categories"]
    planned = preview["learned_pages"].get(campaign) or (
        preview["grid_pages"]["plain"] if model == "grade" else preview["pages"])
    result = router.dispatch({"name": "apply_reference_promotion", **command})
    assert result.ok, result.message
    pages = session.document.pages
    built = [[slot.product_id for slot in page.slots.values() if slot.product_id] for page in pages]
    assert [sorted(ids) for ids in built] == [sorted(page["product_ids"]) for page in planned]
    assert sorted(code for ids in built for code in ids) == sorted(names)
    sectors = [{_expected(names[code]) for code in ids} for ids in built]
    assert all(len(sector) == 1 for sector in sectors)
    sequence = [ORDER.index(next(iter(sector))) for sector in sectors]
    assert sequence == sorted(sequence)
    assert pages[0].name == "1 · Cesta básica"
    assert ("continuação" in pages[1].name) == (sequence[1] == 0)
    assert session.document.metadata["reference_by_category"] is True
    done = json.loads(json.dumps(session.document.to_dict()))
    assert session.undo() and session.document.to_dict() == before
    assert session.redo() and session.document.to_dict() == done


def test_option_is_off_by_default_and_starred_products_stay_in_their_sector():
    from srstudio.graphics2.auto_promotion import HighlightStore
    session = GraphicsSession(GraphicsDocument())
    products = session.document.metadata["products"] = _products()
    router = GraphicsCommandRouter(session)
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-economia"}).ok
    assert session.document.pages[0].name == "Encarte 1"
    assert "reference_by_category" not in session.document.metadata
    session.undo()
    star = next(p for p in products if p["name"].startswith("AMACIANTE"))
    HighlightStore().set(star["code"], True)
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-economia",
                            "by_category": True}).ok
    page = next(p for p in session.document.pages if [s.product_id for s in p.slots.values()] == [star["id"]])
    assert "Limpeza" in page.name
