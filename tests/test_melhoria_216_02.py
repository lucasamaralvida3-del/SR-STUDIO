"""Promoções e Atacado: o que ia para a impressora, a seleção na busca, cartaz que ficava "RENDER" para sempre, cores e menus calados."""
from __future__ import annotations

import os
import threading
import time
from decimal import Decimal
from pathlib import Path

import pytest

from srstudio.core.models import Product
from srstudio.posters import PosterKind
from srstudio.posters.importers import PosterImportResult
from srstudio.posters.staging import PosterStagingService, StagingBatchResult

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def promo(number: int, name: str = "FEIJAO") -> Product:
    return Product(code=str(7890000000000 + number), original_name=f"{name} MARCA {number}", price=Decimal("5.99"), validity="01/01/2099", metadata={"promotion_type": 1})


def whole(number: int) -> Product:
    return Product(code=str(7891000000000 + number), original_name=f"SABAO MARCA{number} 500G", price=Decimal("5.99"), retail_price=Decimal("5.99"),
                   wholesale_price=Decimal("4.99"), quantity="6", metadata={"poster_kind": "wholesale"})


def wait(app, ready, seconds: float = 8) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        if ready():
            return True
        time.sleep(.02)
    return False


@pytest.fixture
def app(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    from srstudio.app import cartazes_productivity, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    monkeypatch.setattr(professional_posters, "PromotionPosterModule", cartazes_productivity.CartazesProductivityPromotionPosterModule)
    monkeypatch.setattr(professional_posters, "WholesalePosterModule", cartazes_productivity.CartazesProductivityWholesalePosterModule)
    window = SRStudioTurboPosters()
    yield window
    window.destroy()


def opened(app, name: str, products: list[Product]):
    app.project.products.extend(products)
    app.project.settings.setdefault("poster_queues", {})["wholesale" if name == "Atacado" else "promotion"] = [product.id for product in products]
    app.navigate(name)
    app.update()
    return app._active_poster_view


@needs_screen
def test_mudou_a_quantidade_do_atacado_o_imprimir_nao_usa_o_pdf_antigo(app):
    product = whole(1)
    view = opened(app, "Atacado", [product])
    before = view._batch_key([product])
    assert view._batch_key([product]) == before
    view._product_editor.apply(product, PosterKind.WHOLESALE, "quantity", "12")
    assert view._batch_key([product]) != before


@needs_screen
def test_a_busca_nao_muda_o_que_estava_marcado_para_imprimir(app):
    products = [promo(1, "ARROZ"), *(promo(number) for number in range(2, 9))]
    view = opened(app, "Promoções", products)
    chosen = {products[1].id, products[2].id}

    def search(text: str) -> set[str]:
        view.search_var.set(text)
        view._run_filter_refresh()
        app.update()
        return set(view.tree.selection())

    view.tree.selection_set(*chosen)
    assert search("arr") == set() and view._selected_products() == []  # escondido não vai para o papel
    assert search("arroz") == set()  # antes, a segunda letra marcava o que ninguém marcou
    assert search("") == chosen
    # Quem escolhe outro produto durante a busca fica com a escolha nova.
    search("arroz")
    view.tree.selection_set(products[0].id)
    assert search("") == {products[0].id}


@needs_screen
def test_importar_o_atacado_nao_deixa_as_promocoes_paradas(app, monkeypatch):
    go = threading.Event()

    def slow(self, products, kind, campaign="", *, on_progress=None):
        products = list(products)
        for index, product in enumerate(products, start=1):
            on_progress("start", index, len(products), product, False, "")
            if kind == PosterKind.PROMOTION:
                go.wait(8)
            on_progress("done", index, len(products), product, True, "")
        return StagingBatchResult(generated=len(products))

    monkeypatch.setattr(PosterStagingService, "stage_many_turbo", slow)
    first, second = [promo(1), promo(2)], [whole(1), whole(2)]
    app.navigate("Promoções")
    app._apply_import_result(PosterKind.PROMOTION, Path("a.xlsx"), PosterImportResult(products=first))
    app.navigate("Atacado")
    app._apply_import_result(PosterKind.WHOLESALE, Path("b.pdf"), PosterImportResult(products=second))
    queue = app._active_poster_view._queue_products()
    assert wait(app, lambda: all(product.metadata["render_state"] == "PRONTO" for product in queue))
    go.set()  # as promoções só acabam depois do Atacado
    assert wait(app, lambda: all(product.metadata["render_state"] == "PRONTO" for product in first), 4)
    assert wait(app, lambda: not app._staging_active, 4)


@needs_screen
@pytest.mark.parametrize("state", ["ALTERADO", "AGUARDANDO", "RENDERIZANDO"])
def test_cartaz_interrompido_volta_para_a_fila_ao_abrir_a_tela(app, monkeypatch, state):
    asked = []

    def quick(self, products, kind, campaign="", *, on_progress=None):
        for index, product in enumerate(products, start=1):
            asked.append(product.id)
            on_progress("done", index, len(products), product, True, "")
        return StagingBatchResult(generated=len(products))

    monkeypatch.setattr(PosterStagingService, "stage_many_turbo", quick)
    stopped, ready = promo(1), promo(2)
    stopped.metadata["render_state"], ready.metadata["render_state"] = state, "PRONTO"
    view = opened(app, "Promoções", [stopped, ready])
    assert wait(app, lambda: stopped.metadata["render_state"] == "PRONTO", 4)
    assert asked == [stopped.id] and view.tree.set(stopped.id, "check") == "✓ OK"
    app.navigate("Início")
    app.navigate("Promoções")
    app.update()
    assert asked == [stopped.id]  # nada pendente: não refaz


@needs_screen
def test_linha_com_problema_continua_vermelha_depois_de_o_cartaz_ficar_pronto(app):
    from srstudio.app.cartazes_table_visual import ROW_ERROR, ROW_EVEN, ROW_ODD

    bad, good = promo(1), promo(2)
    bad.metadata["cost"] = "9.00"
    view = opened(app, "Promoções", [bad, good])
    assert view.tree.item(bad.id, "tags") == (ROW_ERROR,)
    for product in (bad, good):
        product.metadata["render_state"] = "PRONTO"
        app._refresh_live_row(product)
    assert view.tree.item(bad.id, "tags") == (ROW_ERROR,) and view.tree.set(bad.id, "name").startswith("⛔")
    assert view.tree.item(good.id, "tags")[0] in (ROW_EVEN, ROW_ODD)
    good.metadata["render_state"] = "ERRO"  # falhou ao montar: fica vermelha na hora
    app._refresh_live_row(good)
    assert view.tree.item(good.id, "tags") == (ROW_ERROR,)


@needs_screen
def test_menu_do_atacado_diz_o_que_falta(app, monkeypatch):
    from srstudio.app import professional_posters

    products = [whole(1), whole(2)]
    view = opened(app, "Atacado", products)
    said, asked = [], []
    monkeypatch.setattr(view, "_notify", lambda text, *_tone: said.append(text))
    monkeypatch.setattr(professional_posters.simpledialog, "askinteger", lambda *_args, **_more: asked.append("copias") or 3)
    monkeypatch.setattr(professional_posters.simpledialog, "askstring", lambda *_args, **_more: asked.append("setor") or answer[0])
    answer = ["Limpeza"]
    view.tree.selection_set(())
    for action in (view._set_wholesale_copies, view._set_wholesale_sector, view._remember_wholesale_name, view._manual_ungroup, view._wholesale_details):
        said.clear()
        action()
        assert len(said) == 1 and "linha" in said[0], action.__name__
    assert asked == [] and "atacado_sector" not in products[0].metadata
    view.tree.selection_set(products[1].id)
    view._set_wholesale_copies()
    assert [str(view.tree.set(product.id, "copies")) for product in products] == ["1", "3"]
    said.clear()
    answer[0] = "Frios"  # setor que não existe
    view._set_wholesale_sector()
    assert len(said) == 1 and "Frios" in said[0]
    said.clear()
    view._manual_ungroup()
    assert len(said) == 1
