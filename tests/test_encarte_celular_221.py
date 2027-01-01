"""Beta 2.21: o encarte pedido pelo celular já sai com os individuais, os destaques e as categorias que a pessoa escolheu."""
from __future__ import annotations

import json

import pytest
from test_real_sheet_and_grid import ROWS, _sheet, isolated_home  # noqa: F401

from srstudio.graphics2 import mobile_job
from srstudio.graphics2.auto_promotion import HighlightStore
from srstudio.graphics2.page_lead import lead_slots
from srstudio.graphics2.phone_choices import PhoneChoices, chosen_products, name_mark
from srstudio.graphics2.reference_flyers import slot_product

NAMES = {number: row[2] for number, row in enumerate(ROWS, 3)}


def _pick(*rows: int) -> str:
    return ",".join(f"{row}{name_mark(NAMES[row])}" for row in rows)


def _build(tmp_path, note: str, campaign="terca-verde", model="original", rows=ROWS):
    return mobile_job.build_flyer(_sheet(tmp_path / "t.xlsx", rows), {"campaign_id": campaign, "model": model, "note": note})


def _names(page) -> list[str]:
    return [slot_product(slot)["original_name"] for slot in page.slots.values() if slot.product_id]


def _leads(page) -> set[str]:
    return {slot_product(slot)["original_name"] for slot in lead_slots(page)}


@pytest.mark.parametrize("model", ["original", "grade"])
def test_individuais_e_destaques_saem_como_escolhidos(tmp_path, model):
    document, said = _build(tmp_path, f"v1;i={_pick(5, 9)};d={_pick(4, 6)}", model=model)
    alone = [name for page in document.pages if len(_names(page)) == 1 for name in _names(page)]
    assert alone == [NAMES[5], NAMES[9]]
    big = set().union(*(_leads(page) for page in document.pages if len(_names(page)) > 1))
    assert {NAMES[4], NAMES[6]} <= big and "Não coube" not in said  # os dois estavam na mesma página: um trocou com a outra
    assert sorted(name for page in document.pages for name in _names(page)) == sorted(NAMES.values())


def test_nada_escolhido_nao_cria_individual_nem_usa_as_estrelas_do_pc(tmp_path):
    HighlightStore().set(str(ROWS[0][0]), True)
    document, _said = _build(tmp_path, "v1", model="grade")
    assert all(len(_names(page)) > 1 for page in document.pages)
    assert HighlightStore().codes() == {str(ROWS[0][0])}  # e as estrelas guardadas ficam como estavam


def test_divide_por_categoria(tmp_path):
    food = ["ARROZ TIO JOAO 5KG", "FEIJAO CARIOCA 1KG", "OLEO DE SOJA 900ML", "ACUCAR CRISTAL 5KG", "MACARRAO SANTA AMALIA 500G", "CAFE 3 CORACOES 500G", "FARINHA DE TRIGO 1KG", "SAL REFINADO 1KG"]
    clean = ["DETERGENTE YPE 500ML", "SABAO EM PO OMO 1KG", "DESINFETANTE PINHO 1L", "AGUA SANITARIA 1L", "AMACIANTE DOWNY 1L", "ALVEJANTE VANISH 450G", "ESPONJA DE ACO", "LIMPADOR VEJA 500ML"]
    mixed = [name for pair in zip(food, clean, strict=True) for name in pair]
    rows = [(number, "UN", name, 9, 7) for number, name in enumerate(mixed, 1)]
    food, clean = set(food), set(clean)
    together, _said = _build(tmp_path, "v1", "ofertas-economia", rows=rows)
    apart, _said = _build(tmp_path, "v1;c1", "ofertas-economia", rows=rows)
    assert any(food & set(_names(page)) and clean & set(_names(page)) for page in together.pages)
    assert not any(food & set(_names(page)) and clean & set(_names(page)) for page in apart.pages)


def test_promocao_em_branco_fica_de_fora_e_e_avisada(tmp_path):
    rows = [list(row) for row in ROWS]
    rows[2][4] = None
    document, said = _build(tmp_path, "v1", rows=rows)
    assert rows[2][2] not in [name for page in document.pages for name in _names(page)] and f"Fora do encarte, sem preço de promoção: {rows[2][2]}" in said
    with pytest.raises(ValueError, match="Espere a planilha com os preços"):
        _build(tmp_path, "v1", rows=[[*row[:4], None] for row in ROWS])


def test_so_preco_do_clube_tambem_e_preco():
    from types import SimpleNamespace
    club = {"name": "A", "app_price": "5", "metadata": {"promo_missing": True}}
    none = {"name": "B", "app_price": "", "metadata": {"promo_missing": True}}
    sheet = SimpleNamespace(metadata={"products": [club, none]})
    assert "B" in mobile_job._leave_unpriced_out(sheet) and sheet.metadata["products"] == [club]


def test_lugar_grande_automatico_prefere_quem_tem_foto(tmp_path, monkeypatch):
    from srstudio.graphics2 import reference_flyers
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.phone_choices import photo_in_front
    document, _said = _build(tmp_path, "v1", model="original")
    page = next(page for page in document.pages if len(_names(page)) > 1 and lead_slots(page))
    small = next(slot for slot in page.slots.values() if slot.product_id and slot not in lead_slots(page))
    name = slot_product(small)["original_name"]
    image = page.node(str(small.node_by_role["image"]))
    image.visible = True
    image.metadata["bound_image_source"] = "foto-do-teste.png"
    monkeypatch.setattr(reference_flyers, "has_photo", lambda node: node.metadata.get("bound_image_source") == "foto-do-teste.png")
    photo_in_front(GraphicsSession(document), set())
    assert name in _leads(page)


def test_linha_lida_de_outro_jeito_nao_troca_o_produto(tmp_path):
    wrong = next(mark for mark in "ab" if mark != name_mark(NAMES[5]))
    document, said = _build(tmp_path, f"v1;i=5{wrong},999a")
    assert all(len(_names(page)) > 1 for page in document.pages) and "2 escolhido(s) não achei" in said


def test_encarte_sem_esses_lugares_explica(tmp_path):
    _document, said = _build(tmp_path, f"v1;i={_pick(5)};d={_pick(4)}", "ano-novo")
    assert "não tem página individual" in said and "não tem lugar de destaque" in said


def test_recado_estranho_ou_do_aplicativo_antigo_nao_atrapalha(tmp_path):
    assert not PhoneChoices.read("").given and not PhoneChoices.read("a1b2c3d4e5f6").given and not PhoneChoices.read(None).given
    made = PhoneChoices.read("v1;c1;i=auto;d=4x,lixo,;z=9")
    assert made.by_category and made.auto_singles and made.leads == [(4, "x")]
    assert chosen_products([{"id": "1", "original_name": "Á"}], [(4, "b")]) == ([], 1)
    document, _said = _build(tmp_path, "")
    assert document.pages


def test_a_conta_do_nome_e_a_mesma_do_celular():
    """Os mesmos pares estão em ``SheetRowsTest.java``: se um lado mudar, o teste do outro cai."""
    assert [name_mark(name) for name in ("ABÓBORA CABOTIÁ", "Café  3 Corações 500g", "")] == ["t", "h", "0"]


def test_o_celular_sabe_o_que_este_pc_entende():
    made = mobile_job.options()
    row = next(item for item in made["campaigns"] if item["id"] == "reveillon-ofertas-ano-novo")
    assert made["flyer_choices"] == 1 and row["group"] == "Datas e festas" and row["tag"] == "Dourado" and len(json.dumps(made)) < 40 * 1024
