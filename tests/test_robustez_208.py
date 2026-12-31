"""Beta 2.08: o que quebrava ou travava quando se tentou quebrar o programa de propósito."""
from __future__ import annotations

import json
import os
import sys

import pytest

needs_screen = pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="precisa de tela")


@pytest.fixture
def tk_root():
    import tkinter as tk

    made = tk.Tk()
    made.geometry("1000x700")
    yield made
    made.destroy()


def _outcome(**changed):
    return {"code": "1", "name": "ARROZ", "start": "2026-12-01", "end": "2026-12-03", "price": "9.90", "sold": "3", "usual": "1", "gain": "2.00", **changed}


@pytest.mark.parametrize("wrong", [{"price": "lixo"}, {"sold": "NaN"}, {"usual": "Infinity"}, {"gain": "x"}, {"start": "ontem"}, {"price": None}])
def test_um_resultado_estragado_nao_derruba_os_outros(tmp_path, wrong):
    from srstudio.products.results import ResultBook

    path = tmp_path / "resultados.json"
    path.write_text(json.dumps({"seen": {"1": "2026-12-05"}, "found": [_outcome(code="2", **wrong), _outcome()]}), encoding="utf-8")
    book = ResultBook(path)
    assert [item.code for item in book.rows()] == ["1"]


@pytest.mark.parametrize("raw", [b"\xff\xfe\x00lixo", b'{"version": "abc"}', b'{"version": [1]}', b"[]", b'{"version": 7}'])
def test_estado_do_banco_de_fotos_estragado_recomeca_do_zero(tmp_path, raw):
    from srstudio.images.cloud_sync import ImageBankCloudSync

    bank = ImageBankCloudSync.__new__(ImageBankCloudSync)
    bank.state_path = tmp_path / "cloud-state.json"
    bank.state_path.write_bytes(raw)
    assert bank.local_version() == (7 if b"7" in raw else 0)


def test_colunas_aprendidas_estragadas_nao_impedem_importar(tmp_path, monkeypatch):
    from srstudio.importers import columns

    path = tmp_path / "colunas.json"
    path.write_text(json.dumps({"PRECO": ["price"], "NOME": {"a": 1}}), encoding="utf-8")
    monkeypatch.setattr(columns, "_path", lambda: path)
    assert columns.learned() == {}


def _saved_list(tmp_path, change):
    from srstudio.posters.promo_list import Line, ListShelf, PromoList, Variant

    shelf = ListShelf(tmp_path)
    made = PromoList("fds", "2026-12-31", "2027-01-01", lines=[Line("arroz", name="ARROZ", variants=[Variant("86", "789", "ARROZ", "10", "8")]), Line("feijao", name="FEIJAO")])
    shelf.save(made)
    path = tmp_path / f"{made.id}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    change(raw)
    path.write_text(json.dumps(raw), encoding="utf-8")
    shelf.save(PromoList("terca"))
    return shelf, made


@pytest.mark.parametrize("change", [
    lambda raw: raw.update(changed=None), lambda raw: raw.update(changed=5, created=None), lambda raw: raw.update(start=None, end=7), lambda raw: raw.update(campaign=["fds"]), lambda raw: raw.update(title={"a": 1}),
    lambda raw: raw["lines"][0].update(promo=9.9, name=None), lambda raw: raw["lines"].__setitem__(0, "lixo"), lambda raw: raw["lines"][0].pop("text"), lambda raw: raw["lines"][0].update(variants="lixo"),
    lambda raw: raw["lines"][0]["variants"][0].update(cost="lixo", retail=None), lambda raw: raw["lines"][0]["variants"][0].update(cost="NaN"), lambda raw: raw.update(lines={"a": 1}), lambda raw: raw.update(phone=[1], approved=3)])
def test_lista_estragada_continua_abrindo(tmp_path, change):
    from srstudio.posters.promo_list import check, problems, sections

    shelf, saved = _saved_list(tmp_path, change)
    found = {item.id: item for item in shelf.all()}
    assert len(found) == 2
    made = found[saved.id]
    assert made.label and made.mark and isinstance(made.changed, str)
    _ = made.days, made.approval, made.average_margin, sections(made), [(line.cost, line.retail, line.margin) for line in made.lines]
    _ = problems(made), [check(line) for line in made.lines]


def test_lista_boa_volta_igual(tmp_path):
    shelf, saved = _saved_list(tmp_path, lambda raw: None)
    assert next(item for item in shelf.all() if item.id == saved.id).to_json() == saved.to_json()


def test_numero_de_lista_do_celular_nao_sai_da_pasta(tmp_path):
    from srstudio.posters.promo_list import ListShelf, PromoList

    with pytest.raises(ValueError):
        ListShelf(tmp_path / "listas").save(PromoList("fds", id="../fora"))
    assert not (tmp_path / "fora.json").exists()


def _products(home):
    from srstudio.products.database import ProductDatabase, ProductRecord

    base = ProductDatabase(home / "products.sqlite3")
    base.upsert(ProductRecord(code="86", name="ASA DE FRANGO"))
    return base


def _codes(home):
    from srstudio.products.database import ProductDatabase

    with ProductDatabase(home / "products.sqlite3").connect() as con:
        return [row["code"] for row in con.execute("SELECT code FROM products")]


def _spoil(path, how):
    for tail in ("-wal", "-shm"):
        path.with_name(path.name + tail).unlink(missing_ok=True)
    if how == "pasta":
        path.unlink()
        path.mkdir()
    else:
        path.write_bytes({"zeros": b"\0" * 8192, "lixo": b"nada disso " * 900, "vazio": b"", "cortado": path.read_bytes()[:5000]}[how])


@pytest.mark.parametrize("how", ["zeros", "lixo", "vazio", "cortado", "pasta"])
def test_banco_estragado_volta_da_copia_do_dia(tmp_path, how):
    from srstudio.diagnostics import database_care

    _products(tmp_path)
    assert database_care.heal(tmp_path) == ""
    assert database_care.keep_copies(tmp_path) == 1
    assert database_care.keep_copies(tmp_path) == 0  # uma por dia
    _spoil(tmp_path / "products.sqlite3", how)
    assert "Voltei a cópia" in database_care.heal(tmp_path)
    assert _codes(tmp_path) == ["86"]
    assert database_care.heal(tmp_path) == ""


def test_banco_estragado_sem_copia_abre_vazio_e_guarda_o_antigo(tmp_path):
    from srstudio.diagnostics import database_care

    _products(tmp_path)
    _spoil(tmp_path / "products.sqlite3", "lixo")
    assert "começou vazio" in database_care.heal(tmp_path)
    assert _codes(tmp_path) == []
    assert len(list(tmp_path.glob("products.sqlite3.estragado-*"))) == 1


def test_banco_estragado_nao_troca_a_copia_boa(tmp_path):
    from srstudio.diagnostics import database_care

    _products(tmp_path)
    database_care.keep_copies(tmp_path)
    good = (tmp_path / "products.sqlite3.copia").read_bytes()
    _spoil(tmp_path / "products.sqlite3", "lixo")
    database_care.keep_copies(tmp_path, now=10**12)
    assert (tmp_path / "products.sqlite3.copia").read_bytes() == good


def test_banco_preso_por_outro_programa_nao_e_estragado(tmp_path):
    import sqlite3

    from srstudio.diagnostics import database_care

    _products(tmp_path)
    other = sqlite3.connect(tmp_path / "products.sqlite3", isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        assert database_care.heal(tmp_path) == ""
    finally:
        other.close()
    assert _codes(tmp_path) == ["86"]


@pytest.mark.parametrize("change", [lambda raw: raw.update(at="ontem"), lambda raw: raw.update(store=None), lambda raw: raw["offers"][0].update(many=0), lambda raw: raw["offers"][0].update(start="x"), lambda raw: raw["offers"].append(None), lambda raw: raw.update(stores=[1])])
def test_consulta_da_scanntech_estragada_recomeca(tmp_path, change):
    from srstudio.products.scanntech import ScanLink

    raw = {"user": "u", "store": 1, "at": "2026-12-30T10:00:00", "stores": {"1": "SANTA JULIANA"}, "offers": [{"id": "9", "title": "T", "author": "A", "start": "2026-12-01", "end": "2026-12-31", "codes": ["789"], "names": ["ARROZ"], "total": "9.90"}]}
    path = tmp_path / "scanntech.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert [str(offer.price) for offer in ScanLink(path).offers] == ["9.90"]
    change(raw)
    path.write_text(json.dumps(raw), encoding="utf-8")
    link = ScanLink(path)
    assert (link.at, link.offers) == ("", [])


def _studio():
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession

    return GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))


@pytest.mark.parametrize("wrong", ["1e999", "nan", "-inf", 1e9])
def test_medida_impossivel_nao_entra_no_encarte(wrong):
    router = _studio()
    before = len(router.session.page.nodes)
    answer = json.loads(router.dispatch_json(json.dumps({"name": "add_text", "text": "OI", "x": 10, "y": 10, "width": wrong, "height": 80}), include_scene_payload=False))
    assert not answer["ok"] and "número" in answer["message"]
    assert len(router.session.page.nodes) == before
    assert json.loads(router.dispatch_json(json.dumps({"name": "add_text", "text": "nan", "x": 10, "y": 10, "width": 300, "height": 80}), include_scene_payload=False))["ok"]


def test_numero_infinito_guardado_nao_apaga_a_tela():
    from srstudio.graphics2.scene_update import SceneUpdates

    scene = {"active_page_id": "p", "editor": {"zoom": float("nan")}, "pages": [{"id": "p", "nodes": {"a": {"x": float("inf"), "text": "ok"}}}]}

    def strange(name):
        raise AssertionError(name)
    found = json.loads(SceneUpdates().pack(scene), parse_constant=strange)["full"]
    assert found["pages"][0]["nodes"]["a"] == {"x": 0.0, "text": "ok"}


def test_data_da_copia_estragada_nao_derruba_as_configuracoes(tmp_path):
    from srstudio.settings.store import SettingsStore

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"backup_last": "2026-13-45", "theme": "dark"}), encoding="utf-8")
    found = SettingsStore(path).load()
    assert (found.backup_last, found.theme) == ("", "dark")


def _opened(tmp_path, monkeypatch):
    """Um projeto com encarte salvo, mais uma gravação automática mais nova com uma peça a mais."""
    import time

    from srstudio.core.models import Product, StudioProject
    from srstudio.graphics2.autosave import AutosaveManager, source_autosave_root
    from srstudio.graphics2.model import GraphicsNode, NodeKind
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project

    monkeypatch.setenv("SR_STUDIO_G2_AUTOSAVE_ROOT", str(tmp_path / "auto"))
    monkeypatch.setenv("HOME", str(tmp_path))
    project = StudioProject(name="Teste")
    project.products = [Product(code="86", display_name="ASA DE FRANGO")]
    package = prepare_studio_project(project, tmp_path / "dados").package_path
    document = load_package(package)
    manager = AutosaveManager(source_autosave_root(package))
    points = []
    for number in range(2):
        document.pages[0].nodes[f"peca{number}"] = GraphicsNode(id=f"peca{number}", kind=NodeKind.TEXT, name="t", text="OI")
        points.append(manager.save(document))
        later = time.time() + 10 * (number + 1)
        os.utime(points[-1], (later, later))
    return project, package, points


def _reopen(project, tmp_path):
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project

    return load_package(prepare_studio_project(project, tmp_path / "dados").package_path)


def test_encarte_estragado_volta_a_ultima_gravacao_boa(tmp_path, monkeypatch):
    project, package, points = _opened(tmp_path, monkeypatch)
    package.write_bytes(package.read_bytes()[:900])
    points[1].write_bytes(b"\0" * 500)  # a mais nova também estragou
    found = _reopen(project, tmp_path)
    assert {"peca0"} <= set(found.pages[0].nodes) and "peca1" not in found.pages[0].nodes
    assert found.metadata["rescued_flyer"] == "copia"
    assert package.with_name(package.name + ".estragado").is_file()


def test_gravacao_automatica_estragada_nao_esconde_a_anterior(tmp_path, monkeypatch):
    project, _package, points = _opened(tmp_path, monkeypatch)
    points[1].write_bytes(b"\0" * 500)
    assert "peca0" in _reopen(project, tmp_path).pages[0].nodes


def test_encarte_estragado_sem_copia_avisa_que_comecou_outro(tmp_path, monkeypatch):
    project, package, points = _opened(tmp_path, monkeypatch)
    for path in (package, *points):
        path.write_bytes(b"lixo")
    assert _reopen(project, tmp_path).metadata["rescued_flyer"] == "novo"


def test_encarte_preso_por_outro_programa_nao_e_trocado(tmp_path, monkeypatch):
    from srstudio.graphics2 import studio_bridge

    project, package, _points = _opened(tmp_path, monkeypatch)
    before = package.read_bytes()

    def stuck(*_args, **_kwargs):
        raise PermissionError(13, "em uso")
    monkeypatch.setattr(studio_bridge, "load_package", stuck)
    with pytest.raises(PermissionError):
        studio_bridge.prepare_studio_project(project, tmp_path / "dados")
    assert package.read_bytes() == before


def test_celular_com_sinal_ruim_nao_segura_os_outros(tmp_path):
    import socket
    import threading
    import time
    from urllib.request import Request, urlopen

    from srstudio.mobile.catalog import PosterCatalog
    from srstudio.mobile.receiver import CAPABILITIES_PATH, RequestServer
    from srstudio.mobile.requests import RequestStore

    server = RequestServer(("127.0.0.1", 0), RequestStore(tmp_path / "requests.sqlite3"), "codigo", PosterCatalog())
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
    slow = [socket.create_connection(server.server_address) for _ in range(5)]
    try:
        began = time.monotonic()
        with urlopen(Request(f"http://127.0.0.1:{server.server_address[1]}{CAPABILITIES_PATH}", headers={"Authorization": "Bearer codigo"}), timeout=8) as answer:
            assert answer.status == 200
        assert time.monotonic() - began < 1.5
    finally:
        for client in slow:
            client.close()
        server.shutdown()
        server.server_close()


def test_conexao_do_celular_estragada_nao_impede_de_abrir(tmp_path):
    from srstudio.mobile.cloud import CloudSync

    path = tmp_path / "cloud.json"
    path.write_text('{"connection": 5}', encoding="utf-8")
    assert CloudSync(path, None, None).settings == {}


def test_texto_colado_com_quebra_de_linha_no_cartaz_manual():
    from srstudio.posters import manual

    poster = manual.ManualPoster.from_dict({"model": "one", "name": "ASA DE\nFRANGO\r\n", "price": "9,99\n", "campaign": "OFERTA\tESPECIAL", "validity": "31/12\n"})
    assert not any(ord(letter) < 32 for letter in poster.name + poster.price + poster.campaign + poster.validity)
    assert poster.name.split() == ["ASA", "DE", "FRANGO"]
    assert manual.preview(poster, 180).width == 180
    assert manual.preview(manual.ManualPoster("one", name="A\nB", campaign="X\nY"), 180).width == 180


@pytest.fixture
def steady(monkeypatch):
    from srstudio.core import steady_files

    synced, real = [], os.replace
    monkeypatch.setattr(os, "fsync", lambda number: synced.append(number))
    monkeypatch.setattr(steady_files, "WAIT", 0)
    monkeypatch.setattr(os, "replace", getattr(real, "_sr_real", real))
    return steady_files, synced, monkeypatch


def test_salvar_vai_para_o_disco_e_insiste_quando_o_arquivo_esta_preso(tmp_path, steady):
    steady_files, synced, monkeypatch = steady
    real, refused = os.replace, []

    def busy(src, dst):
        if len(refused) < 3:
            refused.append(dst)
            raise PermissionError(13, "em uso")
        return real(src, dst)
    monkeypatch.setattr(os, "replace", busy)
    assert steady_files.install() and steady_files.install()
    source, target = tmp_path / "a.tmp", tmp_path / "lista.json"
    source.write_text("{}", encoding="utf-8")
    source.replace(target)
    assert target.read_text(encoding="utf-8") == "{}" and len(refused) == 3 and len(synced) == 1


def test_sininho_nao_espera_o_disco(tmp_path, steady):
    steady_files, synced, _monkeypatch = steady
    steady_files.install()
    folder = tmp_path / "notificacoes"
    folder.mkdir()
    (folder / "a.tmp").write_text("{}", encoding="utf-8")
    (folder / "a.tmp").replace(folder / "avisos.json")
    assert not synced


def test_arquivo_preso_de_vez_avisa(tmp_path, steady):
    steady_files, _synced, monkeypatch = steady

    def busy(_src, _dst):
        raise PermissionError(13, "em uso")
    monkeypatch.setattr(os, "replace", busy)
    steady_files.install()
    (tmp_path / "a.tmp").write_text("{}", encoding="utf-8")
    with pytest.raises(PermissionError):
        (tmp_path / "a.tmp").replace(tmp_path / "lista.json")


@needs_screen
def test_tela_fechada_sai_da_memoria_mesmo_com_campo_vigiado(tk_root):
    import gc
    import tkinter as tk
    import weakref

    from srstudio.app import tk_safe

    tk_safe.install()

    class View(tk.Frame):
        def __init__(self, master) -> None:
            super().__init__(master)
            self.first, self.second, self.told = tk.StringVar(master=self), tk.StringVar(master=self), []
            self.first.trace_add("write", self._changed)
            self.second.trace_add("write", lambda *_: self.told.append("segundo"))

        def _changed(self, *_args) -> None:
            self.told.append("primeiro")
    view = View(tk_root)
    view.first.set("a")
    view.second.set("b")
    assert view.told == ["primeiro", "segundo"]
    gone = weakref.ref(view)
    view.destroy()
    del view
    gc.collect()
    assert gone() is None


# ---- Telas -------------------------------------------------------------------------------
def test_largura_da_coluna_mede_poucos_textos():
    from srstudio.app.cartazes_pro import _widest

    class Font:
        asked = 0

        def measure(self, text: str) -> int:
            Font.asked += 1
            return len(text) * 7
    assert _widest(Font(), [f"PRODUTO {number}" for number in range(1500)] + ["O MAIOR NOME DE TODOS NA LISTA"]) == 30 * 7
    assert Font.asked == 5
    assert _widest(Font(), []) == 0


@needs_screen
def test_o_mesmo_ajuste_pedido_varias_vezes_roda_uma(tk_root):
    from srstudio.app.tk_safe import idle_once

    done = []

    def fit() -> None:
        done.append(1)
    for _ in range(50):
        idle_once(tk_root, fit)
    tk_root.update()
    assert done == [1]
    idle_once(tk_root, fit)
    tk_root.update()
    assert done == [1, 1]


@pytest.mark.parametrize("wrong", ["1e300", "9" * 40, "1e999", "nan", "inf"])
def test_preco_absurdo_nao_vira_preco(wrong):
    from decimal import Decimal

    from srstudio.core.models import to_decimal

    assert to_decimal(wrong) is None
    assert to_decimal(Decimal("1e300")) is None
    assert to_decimal("7891000100103") == 7891000100103  # código de barras continua sendo lido
    assert str(to_decimal("9,99")) == "9.99"


def test_catalogo_de_cartazes_abre_mesmo_sem_poder_gravar(tmp_path, monkeypatch):
    from srstudio.posters import catalog as module

    names = [name for name in dir(module) if name.endswith("Catalog") and hasattr(getattr(module, name), "reindex")]
    book = getattr(module, names[0])

    def full(*_args, **_kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(book, "_write_catalog", full)
    made = book(tmp_path / "modelos")
    made.reindex()
    assert made.list()


def test_muitas_plaquinhas_desenhadas_uma_folha_por_vez(tmp_path, monkeypatch):
    """Sem o PowerPoint, todas as folhas ficavam abertas juntas: 200 folhas passavam de 5 GB."""
    import gc
    import weakref

    from srstudio.core.office import PdfReader
    from srstudio.posters import halves

    alive, most, real = [], [], halves.preview

    def counted(sheet, width):
        image = real(sheet, 300)
        gc.collect()
        most.append(sum(item() is not None for item in alive))
        alive.append(weakref.ref(image))
        return image
    monkeypatch.setattr(halves, "preview", counted)
    items = [halves.Half(f"PRODUTO {number}", "9,99", "KG") for number in range(12)]
    halves._drawn([*halves.pairs(items), *halves.pairs(items[:2])], tmp_path / "folhas.pdf")
    assert len(PdfReader(str(tmp_path / "folhas.pdf")).pages) == 7
    assert len(most) == 6  # a folha repetida é desenhada uma vez
    assert max(most) <= 1


@needs_screen
def test_busca_atrasada_nao_apaga_o_recado_mais_novo(tk_root, monkeypatch):
    """No Windows do teste, "estão em vermelho" sumia quando a busca da última promoção terminava depois."""
    import tkinter as tk
    from types import SimpleNamespace

    from srstudio.app import builder_view

    calls = {}
    monkeypatch.setattr(builder_view, "run_background", lambda _view, _work, done, _failed, *, progress, name: calls.update(done=done, progress=progress))
    status = tk.Label(tk_root)
    view = SimpleNamespace(made=object(), status=status, _say=lambda text: status.configure(text=text), _keep=lambda: None, _show=lambda: None,
                           data=SimpleNamespace(club=SimpleNamespace(ready=lambda: True)))
    ended = SimpleNamespace(ciss="", club="")

    def start() -> None:
        status.configure(text="")
        builder_view.BuilderView._lasts(view, [SimpleNamespace(ready=True, checked=False)])
        calls["progress"]("Buscando 1 de 2")
        assert status.cget("text") == "Buscando 1 de 2"
    start()
    calls["done"](ended)
    assert status.cget("text") == ""
    start()
    status.configure(text="1 produto precisa de atenção: estão em vermelho.")
    calls["progress"]("Buscando 2 de 2")
    calls["done"](ended)
    assert "vermelho" in status.cget("text")
