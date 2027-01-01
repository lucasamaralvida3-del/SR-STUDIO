"""Beta 2.16: o SR Studio e o Estúdio de Encartes percebem o que o outro mudou."""
from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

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


# --- a janela do Estúdio, sem abrir a tela ------------------------------------
_BRIDGES: list = []  # no programa a ponte é uma só e vive até fechar; solta aqui, a memória a descartava na thread que guarda a planilha e o Qt derrubava o Python


@pytest.fixture(autouse=True)
def _bridges_rest():
    yield
    for made in _BRIDGES:
        for timer in made.children():
            if hasattr(timer, "stop"):
                timer.stop()


def _bridge(document, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_cutout, qt_host
    from srstudio.graphics2.host_common import GraphicsLaunchContext, HostParts
    from srstudio.graphics2.legacy_image_bank_bridge import ProductPhotoSync
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.quality import inspect_production_gate
    from srstudio.graphics2.scene_update import SceneUpdates
    monkeypatch.setattr(product_cutout, "wanted", lambda: False)
    app = QGuiApplication.instance() or QGuiApplication([])
    session = GraphicsSession(document)
    host = HostParts(session, GraphicsCommandRouter(session), GraphicsLaunchContext(document=document), inspect_production_gate(document, require_visual_fidelity=False),
                     "auto", qt_host.create_live_scene_image_provider(), ProductPhotoSync(), SceneUpdates(), player=SimpleNamespace(rest=lambda _on: None))
    layer = QObject
    for add in (qt_host.bridge_core, qt_host.file_slots, qt_host.photo_slots, qt_host.export_slots, qt_host.tv_slots, qt_host.edit_slots):
        layer = add(layer, host)
    made = layer()
    _BRIDGES.append(made)
    return app, made


def _until(app, ready, seconds: float = 12) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if ready():
            return True
        time.sleep(.02)
    return False


def test_estudio_parado_percebe_a_foto_trocada_no_sr_studio(home, monkeypatch):
    from srstudio.graphics2.studio_gallery import choose_photo
    old, new = _photo(home / "a.png", "red"), _photo(home / "b.png", "blue")
    app, bridge = _bridge(_from_studio(Product(code="1", original_name="ARROZ TIO JOAO 5KG", image_path=old)), monkeypatch)
    bridge.sceneJson  # a tela já leu o encarte uma vez
    told = []
    bridge.sceneChanged.connect(lambda: told.append(json.loads(bridge.sceneJson)))
    assert not _until(app, lambda: told, 2)  # nada mudou: a tela não se refaz à toa
    choose_photo("ARROZ TIO JOAO 5KG", new, product_id="1")
    assert _until(app, lambda: told, 6)
    assert _until(app, lambda: bridge._recovery_point is not None)  # a mudança também é guardada sozinha
    count = len(told)
    assert not _until(app, lambda: len(told) > count, 3.5)  # avisa uma vez só


def test_foto_escolhida_no_estudio_vale_para_o_produto_nas_proximas_semanas(home, monkeypatch):
    from srstudio.graphics2.product_image_library import apply_stored_product_links
    photos = [_photo(home / f"{color}.png", color) for color in ("red", "blue")]
    for photo in photos:  # duas semanas: o projeto do SR Studio dá outro número ao mesmo produto
        document = _from_studio(Product(code="1", original_name="ARROZ TIO JOAO 5KG"))
        app, bridge = _bridge(document, monkeypatch)
        row = document.metadata["products"][0]
        bridge.attachProductImage(row["id"], "ARROZ TIO JOAO 5KG", photo)
        assert _until(app, lambda: _same(str(row.get("image_path") or ""), photo))
    third = _from_studio(Product(code="1", original_name="ARROZ TIO JOAO 5KG"))
    apply_stored_product_links(third)
    assert _same(str(third.metadata["products"][0].get("image_path") or ""), photos[-1])


# --- planilha aberta no Estúdio -> histórico de preço do SR Studio -------------
def test_planilha_importada_no_estudio_entra_no_historico_de_preco(home, monkeypatch):
    from openpyxl import Workbook

    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.products.database import ProductDatabase
    from srstudio.products.offers import past_offers
    book = Workbook()
    for line in (["CÓDIGO", "PRODUTO", "PREÇO"], ["123", "ARROZ TIO JOAO 5KG", 19.9], ["124", "FEIJAO CARIOCA 1KG", 7.5]):
        book.active.append(line)
    book.save(home / "oferta.xlsx")
    app, bridge = _bridge(GraphicsDocument(), monkeypatch)
    bridge.importSource(str(home / "oferta.xlsx"))
    base = home / ".srstudio5" / "products.sqlite3"

    def offers():
        return past_offers(ProductDatabase(base), Product(code="123", original_name="ARROZ TIO JOAO 5KG"), before_current=False) if base.is_file() else []
    assert _until(app, offers, 8)
    assert str(offers()[0].price) in ("19.9", "19.90")


def test_planilha_corrigida_no_estudio_vai_para_a_estante_e_o_historico(home, monkeypatch):
    from test_flyer_check_beta91 import _built, _changed
    from test_sheet_sections_beta88 import BLOCKS, _sheet

    from srstudio.importers.shelf import SheetShelf
    from srstudio.products.database import ProductDatabase
    document = _built(_sheet(home / "a.xlsx")).session.document
    app, bridge = _bridge(document, monkeypatch)
    fixed = _sheet(home / "b.xlsx", _changed(BLOCKS, 201, 4, 19.9))
    answer = json.loads(bridge.dispatch(json.dumps({"name": "apply_sheet_update", "path": str(fixed)})))
    assert answer["ok"] and answer["changed"]
    base = home / ".srstudio5" / "products.sqlite3"

    def rows() -> int:
        if not base.is_file():
            return 0
        with ProductDatabase(base).connect() as con:
            return con.execute("SELECT COUNT(*) FROM price_history").fetchone()[0]
    assert _until(app, lambda: rows() >= 20, 10)
    assert [sheet.name for sheet in SheetShelf(home / ".srstudio5" / "planilhas").list()] == ["b.xlsx"]


# --- trocar de usuário e janelas abertas ---------------------------------------
def test_estudio_de_dois_projetos_e_lembrado_depois_de_reabrir(tmp_path):
    from srstudio.graphics2.full_studio_bridge import remember_window, remembered_window
    (tmp_path / "graphics2-bridge").mkdir()
    remember_window(tmp_path, "p1", 321, "um")
    remember_window(tmp_path, "p2", 322, "dois")
    assert remembered_window(tmp_path, "p1") == (321, "um") and remembered_window(tmp_path, "p2") == (322, "dois")
    remember_window(tmp_path, "p1", 400, "outra")
    assert remembered_window(tmp_path, "p1") == (400, "outra") and remembered_window(tmp_path, "p2") == (322, "dois")


@pytest.mark.parametrize("how", ["arquivo", "reaberto"])
def test_trocar_de_usuario_espera_qualquer_janela_do_estudio(tmp_path, monkeypatch, how):
    from srstudio import access
    from srstudio.app import turbo_posters
    from srstudio.graphics2.full_studio_bridge import remember_window
    (tmp_path / "graphics2-bridge").mkdir()
    asked, told = [], []
    app = SimpleNamespace(_g2_open={}, data_dir=tmp_path, bell=SimpleNamespace(close=lambda: None), toast=SimpleNamespace(book=SimpleNamespace(leave=lambda: None)), _ask_who=lambda: asked.append(1), _show_graphics2_launch_result=lambda *_a, **_k: None)
    app._remember_source_window = lambda result: turbo_posters.SRStudioTurboPosters._remember_source_window(app, result)
    app._open_graphics2 = lambda launch, retry=None, then=None: then and then(launch())
    monkeypatch.setattr(turbo_posters.messagebox, "showinfo", lambda *a, **_k: told.append(a))
    if how == "arquivo":  # PPTX aberto direto no Estúdio
        monkeypatch.setattr(turbo_posters, "launch_graphics_source", lambda *_a: SimpleNamespace(launched=True, pid=77))
        monkeypatch.setattr(turbo_posters, "is_host_running", lambda pid: pid == 77)
        turbo_posters.SRStudioTurboPosters._launch_graphics2_source(app, Path("arte.pptx"))
    else:  # o SR Studio fechou e abriu com o Estúdio ainda na tela
        remember_window(tmp_path, "p1", 78, "marca")
        monkeypatch.setattr("srstudio.graphics2.full_studio_bridge.studio_window_open", lambda pid: pid == 78)
    monkeypatch.setenv(access.PERSON_ENV, json.dumps({"username": "ana", "role": "manager"}))
    turbo_posters.SRStudioTurboPosters._switch_person(app)
    assert told and not asked and access.current() is not None
    monkeypatch.setattr(turbo_posters, "is_host_running", lambda _pid: False)
    monkeypatch.setattr("srstudio.graphics2.full_studio_bridge.studio_window_open", lambda _pid: False)
    turbo_posters.SRStudioTurboPosters._switch_person(app)
    assert asked and access.current() is None
