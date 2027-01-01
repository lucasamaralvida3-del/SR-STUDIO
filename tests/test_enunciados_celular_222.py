"""Beta 2.22: no celular, um encarte para cada enunciado da planilha."""
from __future__ import annotations

from openpyxl import Workbook
from test_real_sheet_and_grid import isolated_home  # noqa: F401

from srstudio.graphics2 import mobile_job
from srstudio.graphics2.phone_choices import PhoneChoices, name_mark, style_mark
from srstudio.graphics2.reference_flyers import slot_product

HEAD = ["CODIGO", "UN", "PRODUTO", "VENDA", "PROMOÇÃO"]
CLEAN = ["DETERGENTE YPE 500ML", "SABAO EM PO OMO 1KG", "DESINFETANTE PINHO 1L", "AGUA SANITARIA 1L"]
BEER = ["CERVEJA SKOL 350ML", "CERVEJA BRAHMA 350ML", "CERVEJA AMSTEL 350ML", "CERVEJA HEINEKEN 350ML"]


def _sheet(path, first_blank=False):
    book = Workbook()
    page = book.active
    page.append(["OFERTAS DA LIMPEZA SANJU 04/01/2027"])
    page.append(HEAD)
    for number, name in enumerate(CLEAN):
        page.append([number + 1, "UN", name, 9, 7])
    page.append([])
    page.append(["OFERTA DAS CERVEJAS SANJU 04/01/2027"])
    page.append(HEAD)
    for number, name in enumerate(BEER):
        page.append([number + 11, "UN", name, 9, None if first_blank and not number else 7])
    book.save(path)
    return path


def _style(row: int, name: str, campaign: str) -> str:
    return f"{row}{name_mark(name)}{style_mark(campaign)}"


def _styles(document) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for page in document.pages:
        for slot in page.slots.values():
            if slot.product_id:
                found.setdefault(slot_product(slot)["original_name"], set()).add(page.metadata.get("campaign_id"))
    return found


def test_cada_enunciado_sai_no_encarte_escolhido(tmp_path):
    note = f"v1;e={_style(3, CLEAN[0], 'ofertas-economia')},{_style(10, BEER[0], 'terca-verde')}"
    document, said = mobile_job.build_flyer(_sheet(tmp_path / "a.xlsx"), {"campaign_id": "auto", "note": note})
    found = _styles(document)
    assert all(found[name] == {"ofertas-economia"} for name in CLEAN) and all(found[name] == {"terca-verde"} for name in BEER), said


def test_so_um_enunciado_escolhido_e_o_outro_fica_com_o_pc(tmp_path):
    automatic, _said = mobile_job.build_flyer(_sheet(tmp_path / "a.xlsx"), {"campaign_id": "auto", "note": "v1"})
    document, said = mobile_job.build_flyer(_sheet(tmp_path / "b.xlsx", first_blank=True), {"campaign_id": "auto", "note": f"v1;e={_style(10, BEER[0], 'terca-verde')}"})
    assert _styles(document)[CLEAN[0]] == _styles(automatic)[CLEAN[0]] and _styles(document)[BEER[1]] == {"terca-verde"}
    assert BEER[0] not in _styles(document) and "Fora do encarte" in said  # o produto que apontava o enunciado estava sem preço


def test_destaque_nao_troca_de_enunciado(tmp_path):
    note = f"v1;d=3{name_mark(CLEAN[0])},4{name_mark(CLEAN[1])};e={_style(3, CLEAN[0], 'terca-verde')},{_style(10, BEER[0], 'terca-verde')}"
    document, _said = mobile_job.build_flyer(_sheet(tmp_path / "a.xlsx"), {"campaign_id": "auto", "note": note})
    for page in document.pages:
        names = {slot_product(slot)["original_name"] for slot in page.slots.values() if slot.product_id}
        assert not (names & set(CLEAN) and names & set(BEER))


def test_escolha_que_o_pc_nao_conhece_e_avisada(tmp_path):
    document, said = mobile_job.build_flyer(_sheet(tmp_path / "a.xlsx"), {"campaign_id": "auto", "note": f"v1;e=3{name_mark(CLEAN[0])}zzzz,999aaaaa"})
    assert document.pages and "2 enunciado(s) foram com o encarte que o PC escolheu" in said


def test_as_letras_de_cada_encarte_nao_se_repetem_e_sao_as_do_celular():
    campaigns = mobile_job._campaign_ids()
    assert len({style_mark(key) for key in campaigns}) == len(campaigns) > 60
    assert [style_mark(key) for key in ("terca-verde", "ofertas-limpeza")] == MARKS  # os mesmos estão em StudioJobTest.java
    made = PhoneChoices.read("v1;e=3a" + style_mark("terca-verde") + ",lixo,4")
    assert made.styles == [(3, "a", style_mark("terca-verde"))]


def test_os_sem_foto_voltam_para_o_celular_e_a_foto_mandada_entra_no_proximo(tmp_path, monkeypatch):
    from PIL import Image

    from srstudio.graphics2 import phone_choices
    from srstudio.graphics2.reference_flyers import has_photo
    from srstudio.mobile import flyer_share
    monkeypatch.setattr(mobile_job, "cut_out", lambda photo, _folder: (photo, "Foto recortada."))
    odd = "PRODUTO QUE NINGUEM TEM FOTO XYZ"
    monkeypatch.setitem(globals(), "CLEAN", [odd, *CLEAN[1:]])
    sheet = _sheet(tmp_path / "a.xlsx")
    sent = []
    monkeypatch.setattr(flyer_share, "share_document", lambda document, **_more: sent.append(document) or ("t", len(document.pages), "id"))
    job = {"title": "Limpeza", "params": {"campaign_id": "auto", "note": "v1;f"}}
    message = mobile_job.make_flyer(job, sheet)["message"]
    words, _mark, rows = message.partition(" |f=")
    assert f"3{name_mark(odd)}" in rows.split(",") and odd in words and len(message) <= 300
    assert " |f=" not in mobile_job.make_flyer({**job, "params": {"campaign_id": "auto", "note": "v1"}}, sheet)["message"]  # aplicativo antigo
    photo = tmp_path / "foto.jpg"
    Image.new("RGB", (600, 600), "red").save(photo)
    assert mobile_job.keep_photo({"params": {"name": odd, "code": ""}}, photo)["ok"]
    again = mobile_job.make_flyer(job, sheet)["message"]
    assert f"3{name_mark(odd)}" not in again.partition(" |f=")[2].split(",")
    shown = [page.node(str(slot.node_by_role["image"])) for page in sent[-1].pages for slot in page.slots.values() if slot.product_id and slot_product(slot)["original_name"] == odd]
    assert shown and all(has_photo(node) for node in shown)
    many = [{"original_name": str(n), "metadata": {"source_row": n}} for n in range(1, 200)]
    assert len(phone_choices.missing_tail(many)) < 180


MARKS = ["mm0f", "cnq2"]
