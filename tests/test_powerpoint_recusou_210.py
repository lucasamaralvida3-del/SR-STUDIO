"""Beta 2.10: o PowerPoint abriu o modelo e não deixou escrever ("Não foi possível alterar o texto do campo 'SR_PRODUTO'").

Todos os cartazes ficavam em ERRO e nada podia ser impresso. Agora o SR Studio desenha no lugar, com o mesmo modelo e os mesmos dados.
"""
from __future__ import annotations

import pytest

from srstudio.core.models import Product
from srstudio.core.office import PdfReader
from srstudio.posters import drawn, live_preview
from srstudio.posters.core import PosterKind
from srstudio.posters.legacy_batch import LegacyBatchRenderResult
from srstudio.posters.staging import PosterStagingService

WHY = "Não foi possível alterar o texto do campo 'SR_PRODUTO'."


def offer(number: int = 1, **more) -> Product:
    return Product(**{"code": str(number), "original_name": f"ARROZ PRATO FINO {number} 5KG", "price": "24,90", "validity": "31/12/2026 A 02/01/2027", "campaign": "Fim de semana", "unit": "UN", **more})


def wholesale() -> Product:
    return Product(code="9", original_name="LEITE CEMIL 1L", retail_price="5,99", wholesale_price="5,49", quantity="12", unit="UN")


@pytest.fixture
def refused(tmp_path, monkeypatch):
    """O serviço com um PowerPoint que recusa tudo, contando quantas vezes foi aberto."""
    monkeypatch.setattr(PosterStagingService, "_drawn_now", set())
    monkeypatch.setattr(PosterStagingService, "_checked", {})
    service, opened = PosterStagingService(tmp_path / "staging"), []

    def batch(products, *_args, **_kwargs):
        opened.append("lote")
        return LegacyBatchRenderResult(errors={index: WHY for index in range(1, len(products) + 1)})

    def alone(*_args, **_kwargs):
        opened.append("um")
        raise RuntimeError(WHY)
    service.batch_renderer.render_pdfs = batch
    service.renderer.render = alone
    return service, opened


def test_todos_ficam_prontos_e_o_powerpoint_nao_e_aberto_para_cada_um(refused, tmp_path):
    service, opened = refused
    products = [offer(number) for number in range(1, 6)]
    seen = []
    result = service.stage_many_turbo(products, PosterKind.PROMOTION, on_progress=lambda event, _i, _t, product, valid, _e: seen.append((event, product.id, valid)))
    assert (result.failed, result.generated, result.drawn) == (0, 5, 5) and WHY in result.reason
    assert all(item.valid and item.drawn for item in result.artifacts)
    assert opened == ["lote", "um"]
    assert [valid for event, _id, valid in seen if event == "done"] == [True] * 5
    output = service.promote_pdf([*products, products[0]], PosterKind.PROMOTION, tmp_path / "todos.pdf")
    pages = PdfReader(str(output)).pages
    assert len(pages) == 6 and opened == ["lote", "um"]
    model, _texts = drawn.sheet(products[0], PosterKind.PROMOTION)
    slide = live_preview.read_slide(model)
    assert float(pages[0].mediabox.width) == pytest.approx(slide.width / 12700, abs=1)
    assert float(pages[0].mediabox.height) == pytest.approx(slide.height / 12700, abs=1)


@pytest.mark.parametrize(("product", "kind", "name", "expected"), [
    (offer(), PosterKind.PROMOTION, "1_PRECO.pptx", {"SR_PRECO_PROMO": ("24,90",), "SR_CAMPANHA": ("FIM DE SEMANA",), "SR_UNIDADE": ("CADA",), "SR_VALIDADE": ("VÁLIDO DE", "31/12/2026 A 02/01/2027")}),
    (offer(cpf_limit="6 un"), PosterKind.PROMOTION, "1_PRECO_COM_LIMITE.pptx", {"SR_LIMITE": ("LIMITE DE 6 UN POR CPF",)}),
    (offer(app_price="22,90"), PosterKind.PROMOTION, "2_PRECOS.pptx", {"SR_PRECO_PROMO": ("24,90",), "SR_PRECO_CLUBE": ("22,90",)}),
    (offer(unit="KG"), PosterKind.PROMOTION, "1_PRECO.pptx", {"SR_UNIDADE": ("KG",)}),
    (wholesale(), PosterKind.WHOLESALE, ".pptx", {"SR_ATACADO_VAREJO": ("5,99",), "SR_ATACADO_PRECO": ("5,49",), "SR_ATACADO_TOTAL": ("R$ 65,88",)}),
])
def test_o_desenho_usa_o_mesmo_modelo_e_os_mesmos_dados(product, kind, name, expected):
    model, texts = drawn.sheet(product, kind)
    assert model.name.endswith(name)
    assert {key: texts[key] for key in expected} == expected
    boxes = {piece.name for piece in live_preview.read_slide(model).pieces}
    assert set(key for key, rows in texts.items() if any(rows)) <= boxes


def test_atacado_tambem_sai(refused):
    service, _opened = refused
    made = service.stage_one(wholesale(), PosterKind.WHOLESALE)
    assert made.valid and made.drawn


def test_sem_preco_nao_sai_cartaz(refused):
    service, _opened = refused
    made = service.stage_one(offer(price=None), PosterKind.PROMOTION)
    assert not made.valid and "preço" in made.error and WHY in made.error
    assert service.ready_pdf_artifact(offer(price=None), PosterKind.PROMOTION) is None


def test_no_outro_dia_o_powerpoint_e_tentado_de_novo(refused, monkeypatch):
    service, opened = refused
    product = offer()
    assert service.stage_one(product, PosterKind.PROMOTION).drawn
    assert service.stage_one(product, PosterKind.PROMOTION).drawn and opened == ["um"]  # no mesmo dia vale o desenho
    monkeypatch.setattr(PosterStagingService, "_drawn_now", set())  # o programa foi fechado e aberto
    service.stage_many_turbo([product], PosterKind.PROMOTION)
    assert opened == ["um", "lote", "um"]


def test_cartaz_manual_continua_avisando(refused, tmp_path, monkeypatch):
    from srstudio.posters import manual

    service, _opened = refused
    monkeypatch.setattr(manual.LegacyPosterBridge, "windows_available", staticmethod(lambda: True))
    told = manual.make_pdf([manual.ManualPoster("one", "ARROZ", "OFERTA", "9,99", validity="31/12")], tmp_path / "manual.pdf", staging=service)
    assert told and "desenhou no lugar" in told[0] and WHY[:30] in told[0]


def test_pedido_do_celular_sai_no_mesmo_modelo(tmp_path, monkeypatch):
    from srstudio.posters.legacy import SRPrintPosterService
    from srstudio.posters.legacy_bridge import LegacyPosterBridge, legacy_template

    def refuse(*_args, **_kwargs):
        raise RuntimeError(WHY)
    monkeypatch.setattr(LegacyPosterBridge, "generate_pdf", refuse)
    template = legacy_template(PosterKind.PROMOTION)
    result = SRPrintPosterService().generate_pdf([offer(1), offer(2)], template, tmp_path / "celular.pdf")
    assert result.generated == 2 and "desenhou no lugar" in result.warnings[0]
    assert len(PdfReader(str(tmp_path / "celular.pdf")).pages) == 2


def test_o_recado_diz_o_que_olhar():
    from srstudio.app.turbo_posters import powerpoint_refused

    told = powerpoint_refused(3, WHY)
    assert told.startswith("3 cartazes desenhados pelo SR Studio") and "licença" in told
    assert powerpoint_refused(1, "x").startswith("1 cartaz desenhado pelo SR Studio e pronto para")
