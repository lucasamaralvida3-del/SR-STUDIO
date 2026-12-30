"""Beta 2.08: o que quebrava ou travava quando se tentou quebrar o programa de propósito."""
from __future__ import annotations

import json

import pytest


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
    import os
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
