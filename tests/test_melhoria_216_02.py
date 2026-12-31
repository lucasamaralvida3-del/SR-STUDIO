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
