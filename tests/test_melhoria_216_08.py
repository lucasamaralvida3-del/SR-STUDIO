"""Beta 2.16: o SR Studio e o Estúdio de Encartes percebem o que o outro mudou."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from srstudio.core.models import Product, StudioProject


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    for name in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.delenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", raising=False)
    return tmp_path


def _photo(path: Path, color: str) -> str:
    Image.new("RGB", (60, 60), color).save(path)
    return str(path)


def _same(first: str, second: str) -> bool:
    return bool(first) and Path(first).read_bytes() == Path(second).read_bytes()


def _from_studio(*products: Product):
    from srstudio.graphics2.compat import from_studio_project
    return from_studio_project(StudioProject(name="Semana", products=list(products)))


# --- foto trocada na Biblioteca -> lista do Estúdio ---------------------------
@pytest.mark.parametrize("code", ["123", ""])
def test_foto_trocada_na_biblioteca_chega_ao_produto_que_ja_tinha_foto(home, code):
    from srstudio.graphics2.legacy_image_bank_bridge import ProductPhotoSync
    from srstudio.graphics2.studio_gallery import choose_photo
    old, new, newer = (_photo(home / f"{color}.png", color) for color in ("red", "blue", "green"))
    document, sync = _from_studio(Product(code=code, original_name="ARROZ TIO JOAO 5KG", price="10", image_path=old)), ProductPhotoSync()
    sync.run(document)
    row = document.metadata["products"][0]
    assert _same(row["image_path"], old)
    for photo in (new, newer):
        choose_photo("ARROZ TIO JOAO 5KG", photo, product_id=code)
        sync.run(document)
        assert _same(row["image_path"], photo)


def test_foto_da_biblioteca_nao_vai_para_outro_produto_nem_escolhe_entre_duas(home):
    from srstudio.graphics2.product_image_library import apply_stored_product_links, store_product_image
    old, new, other = (_photo(home / f"{color}.png", color) for color in ("red", "blue", "green"))
    document = _from_studio(Product(code="1", original_name="ARROZ TIO JOAO 5KG", image_path=old), Product(code="2", original_name="ARROZ TIO JOAO 1KG", image_path=old))
    first, second = document.metadata["products"]
    store_product_image("nome:A", "ARROZ TIO JOAO 5KG", new)
    assert apply_stored_product_links(document) == 1
    assert _same(first["image_path"], new) and second["image_path"] == old
    store_product_image("nome:B", "ARROZ TIO JOAO 5KG", other)  # duas fotos para o mesmo nome: fica a que está
    assert apply_stored_product_links(document) == 0 and _same(first["image_path"], new)
    store_product_image(second["id"], "ARROZ TIO JOAO 1KG", other)  # a escolhida para este produto vence a do nome
    assert apply_stored_product_links(document) == 1 and _same(second["image_path"], other)
