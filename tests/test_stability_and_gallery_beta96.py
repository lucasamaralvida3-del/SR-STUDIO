"""Beta 96: banco que não se perde, tarefas fora da janela e fotos do estúdio no SR Studio."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from srstudio.core.models import Product
from srstudio.graphics2 import product_bank, product_image_library, studio_gallery
from srstudio.images.cloud_sync import ImageBankCloudSync
from srstudio.images.library import ImageLibrary


def _photo(path: Path, color: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (40, 40), color).save(path)
    return path


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    for name in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.delenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", raising=False)
    return tmp_path


# --- banco de imagens --------------------------------------------------------
def test_damaged_index_is_recovered_instead_of_erasing_the_bank(tmp_path) -> None:
    library = ImageLibrary(tmp_path / "images")
    library.import_image(_photo(tmp_path / "a.png", "red"), product_name="ARROZ", review_status="accepted")
    library.import_image(_photo(tmp_path / "b.png", "blue"), product_name="FEIJAO", review_status="accepted")
    index = tmp_path / "images" / "index.json"
    text = index.read_text(encoding="utf-8")
    index.write_text(text[: len(text) // 2], encoding="utf-8")

    again = ImageLibrary(tmp_path / "images")
    assert {asset.product_name for asset in again.all()} >= {"ARROZ"}
    again.import_image(_photo(tmp_path / "c.png", "green"), product_name="CAFE", review_status="accepted")
    assert {asset.product_name for asset in ImageLibrary(tmp_path / "images").all()} >= {"ARROZ", "CAFE"}
    assert list((tmp_path / "images").glob("index.danificado-*.json"))


def test_two_screens_using_the_bank_do_not_lose_photos(tmp_path) -> None:
    photos = [_photo(tmp_path / f"{i}.png", f"#{i:02x}{(i * 7) % 256:02x}40") for i in range(24)]
    errors: list[Exception] = []

    def add(part: list[Path]) -> None:
        library = ImageLibrary(tmp_path / "images")
        try:
            for photo in part:
                library.import_image(photo, product_name=photo.stem)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=add, args=(photos[i::3],)) for i in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert len(ImageLibrary(tmp_path / "images").all()) == 24


def test_batch_writes_the_bank_once(tmp_path, monkeypatch) -> None:
    library = ImageLibrary(tmp_path / "images")
    ids = [library.import_image(_photo(tmp_path / f"{i}.png", f"#0000{i:02x}"), product_name=f"P{i}").id for i in range(10)]
    writes = []
    original = library._write
    monkeypatch.setattr(library, "_write", lambda index: (writes.append(1), original(index))[1])
    with library.batch():
        for asset_id in ids:
            library.set_review_status(asset_id, "accepted")
    assert len(writes) == 1
    assert all(asset.review_status == "accepted" for asset in ImageLibrary(tmp_path / "images").all())
    library.remove(ids[:4])
    assert len(ImageLibrary(tmp_path / "images").all()) == 6


def test_damaged_product_links_do_not_block_the_studio(tmp_path) -> None:
    root = tmp_path / "ProductImages"
    product_image_library.store_product_image("10", "ARROZ 5KG", str(_photo(tmp_path / "a.png", "red")), root=root)
    product_image_library.store_product_image("11", "FEIJAO 1KG", str(_photo(tmp_path / "b.png", "blue")), root=root)
    (root / "products.json").write_text('{"10": {"prod', encoding="utf-8")
    assert set(product_image_library.read_product_links(root=root)) == {"10", "11"}
    assert list(root.glob("products.danificado-*.json"))


# --- sincronização -----------------------------------------------------------
def test_cloud_sync_never_leaves_the_screen_waiting(tmp_path, monkeypatch) -> None:
    sync = ImageBankCloudSync(ImageLibrary(tmp_path / "images"), tmp_path / "cloud")
    monkeypatch.setattr(sync, "_sync", lambda *_args: (_ for _ in ()).throw(RuntimeError("queda no meio")))
    result = sync.sync()
    assert result.state == "offline"
    assert "queda no meio" in result.error


def test_verified_files_are_not_read_again(tmp_path, monkeypatch) -> None:
    import hashlib
    sync = ImageBankCloudSync(ImageLibrary(tmp_path / "images"), tmp_path / "cloud")
    photo = _photo(tmp_path / "x.png", "red")
    digest = hashlib.sha256(photo.read_bytes()).hexdigest()
    assert sync._is_intact(photo, digest)
    monkeypatch.setattr(sync, "_sha256", lambda _path: pytest.fail("leu a foto de novo"))
    assert sync._is_intact(photo, digest)
    monkeypatch.undo()
    time.sleep(.01)
    _photo(photo, "blue")
    assert not sync._is_intact(photo, digest)


# --- fotos do estúdio --------------------------------------------------------
def test_gallery_shows_the_same_photos_the_studio_uses(home) -> None:
    gallery = studio_gallery.load_gallery([Product(code="7", original_name="ABACATE KG"), Product(code="8", original_name="PRODUTO QUE NAO EXISTE 3KG")])
    assert gallery.count("studio") > 1000
    assert [item.name for item in gallery.find(group="missing")] == ["PRODUTO QUE NAO EXISTE 3KG"]
    assert gallery.find("picanha ponta") == gallery.find("PONTA PICANHA")
    assert all(item.group != "missing" for item in gallery.find())


def test_chosen_photo_wins_in_the_studio_and_can_be_undone(home) -> None:
    product = Product(code="7", original_name="ABACATE KG")
    before = studio_gallery.photo_for(product)
    mine = _photo(home / "minha.png", "green")
    studio_gallery.choose_photo("ABACATE", mine)
    chosen = studio_gallery.photo_for(product)
    assert chosen != before and Path(chosen).read_bytes() == mine.read_bytes()
    # A escolha feita no estúdio, pelo código, também é trocada: não sobram duas fotos brigando.
    other = _photo(home / "outra.png", "blue")
    studio_gallery.choose_photo("ABACATE KG", other, product_id="7")
    assert Path(studio_gallery.photo_for(product)).read_bytes() == other.read_bytes()
    assert Path(studio_gallery.photo_for(Product(code="99", original_name="ABACATE"))).read_bytes() == other.read_bytes()
    item = next(item for item in studio_gallery.load_gallery().find("abacate", "chosen"))
    studio_gallery.forget_photo(item)
    assert studio_gallery.photo_for(product) == before


def test_installed_shell_reads_the_bank_that_came_with_the_studio(tmp_path, monkeypatch) -> None:
    host = tmp_path / "Graphics2Host" / "SRGraphicsEngine2Host.exe"
    bank = host.parent / "_internal" / "srstudio" / "assets" / "product_bank"
    bank.mkdir(parents=True)
    host.write_bytes(b"x")
    (bank / "index.json").write_text(json.dumps({"items": []}), encoding="utf-8")
    from srstudio.graphics2 import studio_bridge
    monkeypatch.setattr(studio_bridge, "discover_packaged_host", lambda: host)
    product_bank._studio_bank_root.cache_clear()
    try:
        assert product_bank._studio_bank_root() == bank
    finally:
        product_bank._studio_bank_root.cache_clear()


# --- erros ------------------------------------------------------------------
def test_errors_in_clicks_are_recorded(tmp_path) -> None:
    from srstudio.diagnostics.error_log import NAME, log_error
    try:
        raise ValueError("preço inválido")
    except ValueError as exc:
        log_error(tmp_path, "janela", type(exc), exc, exc.__traceback__)
    text = (tmp_path / NAME).read_text(encoding="utf-8")
    assert "preço inválido" in text and "test_stability" in text
