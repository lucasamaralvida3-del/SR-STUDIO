"""Beta 1.25: o celular vê o que virou cada pedido, cópia de segurança e o Estúdio mais rápido."""
from __future__ import annotations

import json
import sqlite3
import zipfile
from datetime import date
from uuid import uuid4

import pytest

import srstudio.mobile.cloud as cloud
from srstudio.diagnostics import backup
from srstudio.mobile.cloud import CloudSync, RelayOffline
from srstudio.mobile.requests import RequestStore


def order(request_id: str, name: str = "SABÃO") -> dict:
    from datetime import datetime
    return {"id": request_id, "created_at": datetime.now().astimezone().isoformat(),
            "form": {"kind": "promotion", "name": name, "requester": "Mariana", "unit": "UN", "price": "10"}}


# ---- Situação do pedido no celular ------------------------------------------------
@pytest.fixture
def shop(tmp_path, monkeypatch):
    store = RequestStore(tmp_path / "pedidos.sqlite3")
    sync = CloudSync(tmp_path / "cloud.json", store, None)
    calls, answers = [], {"error": None}

    class Connection:
        def call(self, method, path, data, _instance, *, explain=False):
            calls.append((method, path, data))
            if answers["error"]:
                raise answers["error"]
            return {}
    return store, sync, Connection(), calls, answers


def test_phone_is_told_only_what_changed(shop) -> None:
    store, sync, connection, calls, _answers = shop
    first, second = (store.receive_synced(order(str(uuid4()))) for _ in range(2))
    told: dict = {}
    sync._tell_outcomes(connection, "pc", told)
    assert calls == []  # os dois só esperam: o servidor já sabe
    store.approve(first)
    store.reject(second, "  Preço   errado ")
    sync._tell_outcomes(connection, "pc", told)
    (method, path, data), = calls
    assert (method, path) == ("POST", "orders")
    assert {row["id"]: (row["status"], row["note"]) for row in data["orders"]} == {first: ("approved", ""), second: ("rejected", "Preço errado")}
    sync._tell_outcomes(connection, "pc", told)
    assert len(calls) == 1
    store.reserve_print(first)
    store.finish_print(first, sent=False, note="Falha ao abrir C:/Users/loja/arquivo.pdf")
    assert store.outcomes()[first] == ("approved", "")  # recado interno do PC não vai para o celular
    store.reserve_print(first)
    store.finish_print(first, sent=True)
    sync._tell_outcomes(connection, "pc", told)
    assert calls[-1][2]["orders"] == [{"id": first, "status": "sent", "note": ""}]


def test_cleared_request_tells_the_phone_why(shop) -> None:
    store, sync, connection, calls, _answers = shop
    request_id = store.receive_synced(order(str(uuid4())))
    store.clear(everything=True)
    sync._tell_outcomes(connection, "pc", {})
    assert calls[0][2]["orders"] == [{"id": request_id, "status": "rejected", "note": "Retirado da fila no computador."}]


def test_old_server_does_not_stop_the_queue(shop) -> None:
    store, sync, connection, calls, answers = shop
    store.approve(store.receive_synced(order(str(uuid4()))))
    answers["error"] = ValueError("A fila recusou os dados ou usa uma versão incompatível.")
    told: dict = {}
    sync._tell_outcomes(connection, "pc", told)
    sync._tell_outcomes(connection, "pc", told)
    assert len(calls) == 1 and not told  # espera meia hora em vez de insistir a cada volta
    sync._tell_again, answers["error"] = 0.0, None
    sync._tell_outcomes(connection, "pc", told)
    assert len(told) == 1
    store.reject(store.receive_synced(order(str(uuid4()))))
    answers["error"] = RelayOffline("sem internet")
    with pytest.raises(cloud.RelayOffline):
        sync._tell_outcomes(connection, "pc", told)


def test_many_changes_go_in_parts(shop) -> None:
    store, sync, connection, calls, _answers = shop
    for _ in range(130):
        store.approve(store.receive_synced(order(str(uuid4()))))
    sync._tell_outcomes(connection, "pc", {})
    assert [len(data["orders"]) for _method, _path, data in calls] == [100, 30]


# ---- Cópia de segurança -----------------------------------------------------------
@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Um computador com dados do SR Studio nas quatro pastas."""
    return _pc(tmp_path / "pc", monkeypatch)


def _pc(root, monkeypatch, *, filled: bool = True):
    home, roaming, local = root / "maria", root / "maria" / "Roaming", root / "maria" / "Local"
    for folder in (home, roaming, local):
        folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(backup.Path, "home", staticmethod(lambda: home))
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    data = home / ".srstudio5"
    data.mkdir(exist_ok=True)
    if filled:
        with sqlite3.connect(data / "products.sqlite3") as db:
            db.execute("create table produto (nome text)")
            db.execute("insert into produto values ('CAFÉ')")
        db.close()
        photo = data / "images" / "assets" / "cafe.png"
        photo.parent.mkdir(parents=True)
        photo.write_bytes(b"foto do cafe")
        (data / "images" / "index.json").write_text(json.dumps({"assets": {"1": {"path": str(photo)}}}), encoding="utf-8")
        (data / "colunas.json").write_text('{"ARTIGO": "name"}', encoding="utf-8")
        (data / "acesso.json").write_text('{"segredo": 1}', encoding="utf-8")
        (data / "android-requests").mkdir()
        (data / "android-requests" / "cloud.json").write_text('{"connection": "chave"}', encoding="utf-8")
        (data / "cache").mkdir()
        (data / "cache" / "cartaz.png").write_bytes(b"x")
        (local / "SR Studio 5").mkdir()
        (local / "SR Studio 5" / "settings.json").write_text('{"theme": "dark"}', encoding="utf-8")
    return home


def _inside(folder) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


def test_copy_takes_the_work_and_leaves_the_keys(pc, tmp_path) -> None:
    pen = tmp_path / "pendrive"
    pen.mkdir()
    report = backup.make(pen, today=date(2026, 12, 23))
    assert report.archive.name == "2026-12-23.zip" and report.photos == 1 and not report.skipped
    with zipfile.ZipFile(report.archive) as pack:
        names = set(pack.namelist())
        assert names == {"copia.json", "programa/products.sqlite3", "programa/images/index.json", "programa/colunas.json", "ajustes/settings.json"}
        assert not any(b"chave" in pack.read(name) or b"segredo" in pack.read(name) for name in names)
    assert _inside(pen / backup.FOLDER / "fotos") == {"programa/images/assets/cafe.png"}
    assert backup.make(pen, today=date(2026, 12, 23)).photos == 0  # foto que já está lá não é copiada de novo
    assert not [name for name in _inside(pen) if name.endswith(".parte")]


def test_only_the_last_copies_stay(pc, tmp_path) -> None:
    pen = tmp_path / "pendrive"
    pen.mkdir()
    (pen / backup.FOLDER / "dados").mkdir(parents=True)
    (pen / backup.FOLDER / "dados" / "meu arquivo.zip").write_bytes(b"da pessoa")
    for day in range(1, 20):
        backup.make(pen, today=date(2026, 12, day))
    found = backup.copies(pen)
    assert len(found) == backup.KEEP and found[0].stem == "2026-12-19" and (pen / backup.FOLDER / "dados" / "meu arquivo.zip").exists()


def test_missing_folder_or_folder_inside_the_program_is_refused(pc, tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        backup.make(tmp_path / "pendrive tirado")
    with pytest.raises(ValueError, match="fora dos dados"):
        backup.make(pc / ".srstudio5")
    assert backup.due("D:/copia", "2026-12-22", today=date(2026, 12, 23)) and not backup.due("D:/copia", "2026-12-23", today=date(2026, 12, 23))
    assert not backup.due("", "")


def test_copy_comes_back_on_a_new_computer(pc, tmp_path, monkeypatch) -> None:
    pen = tmp_path / "pendrive"
    pen.mkdir()
    archive = backup.make(pen, today=date(2026, 12, 23)).archive
    new = _pc(tmp_path / "outro pc", monkeypatch, filled=False)
    data = new / ".srstudio5"
    (data / "android-requests").mkdir()
    (data / "android-requests" / "cloud.json").write_text("a conexão deste pc", encoding="utf-8")
    assert "4 arquivos de dados" in backup.describe(archive)
    backup.ask_to_restore(archive)
    assert "5 arquivos" in backup.restore_pending()
    with sqlite3.connect(data / "products.sqlite3") as db:
        assert db.execute("select nome from produto").fetchone() == ("CAFÉ",)
    db.close()
    where = json.loads((data / "images" / "index.json").read_text(encoding="utf-8"))["assets"]["1"]["path"]
    assert where == str(data / "images" / "assets" / "cafe.png") and (data / "images" / "assets" / "cafe.png").read_bytes() == b"foto do cafe"
    assert (data / "android-requests" / "cloud.json").read_text(encoding="utf-8") == "a conexão deste pc"
    assert backup.restore_pending() == ""  # só uma vez


def test_restoring_keeps_how_it_was_and_undoes_everything_when_it_fails(pc, tmp_path, monkeypatch) -> None:
    pen = tmp_path / "pendrive"
    pen.mkdir()
    archive = backup.make(pen, today=date(2026, 12, 23)).archive
    columns, settings = pc / ".srstudio5" / "colunas.json", pc / "Local" / "SR Studio 5" / "settings.json"
    columns.write_text('{"ARTIGO": "code"}', encoding="utf-8")
    settings.write_text('{"theme": "light"}', encoding="utf-8")
    real = backup.shutil.copy2
    monkeypatch.setattr(backup.shutil, "copy2", lambda a, b, **k: (_ for _ in ()).throw(PermissionError("em uso")) if str(b).endswith("settings.json.parte") else real(a, b, **k))
    backup.ask_to_restore(archive)
    assert backup.restore_pending().startswith("A cópia não voltou")
    assert columns.read_text(encoding="utf-8") == '{"ARTIGO": "code"}' and settings.read_text(encoding="utf-8") == '{"theme": "light"}'
    monkeypatch.setattr(backup.shutil, "copy2", real)
    assert backup.restore(archive) == 4
    assert columns.read_text(encoding="utf-8") == '{"ARTIGO": "name"}'
    with zipfile.ZipFile(archive.with_name("antes-de-voltar.zip")) as pack:
        assert pack.read("programa/colunas.json") == b'{"ARTIGO": "code"}'


@pytest.mark.parametrize("name", ("programa/../../fora.txt", "programa/android-requests/cloud.json", "outra/coisa.txt", "programa/cache/x", "programa\\x", "C:/x"))
def test_foreign_or_tampered_archive_is_refused(pc, tmp_path, name) -> None:
    bad = tmp_path / "2026-12-01.zip"
    with zipfile.ZipFile(bad, "w") as pack:
        pack.writestr("copia.json", json.dumps({"format": "SR_COPIA_1", "made_at": "2026-12-01T10:00:00-03:00", "roots": {}}))
        pack.writestr(name, "x")
    with pytest.raises(ValueError):
        backup.ask_to_restore(bad)
    (tmp_path / "solto.zip").write_bytes(b"nada")
    with pytest.raises(ValueError, match="não é uma cópia"):
        backup.describe(tmp_path / "solto.zip")


# ---- Estúdio mais rápido ----------------------------------------------------------


def _flyer_router(total: int = 24):
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    router.session.document.metadata["products"] = [{"id": str(i), "code": f"c{i}", "name": f"PRODUTO {i}", "price": 5.99 + i, "unit": "UN"} for i in range(total)]
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": "terca-verde", "city": "santa-juliana", "date": "23/12/2026"}).ok
    return router


COMMANDS = ({"name": "move", "dx": 7, "dy": 3, "snap": False}, {"name": "rotate", "angle": 12}, {"name": "opacity", "value": .5}, {"name": "layer", "mode": "front"},
            {"name": "resize", "width": 222, "height": 111}, {"name": "align", "mode": "left"}, {"name": "distribute", "axis": "x"})


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command["name"])
def test_light_copy_is_equal_to_the_whole_document(command) -> None:
    router = _flyer_router()
    session = router.session
    assert len(session.document.pages) > 2
    page = session.document.pages[1]
    session.document.active_page_id = page.id
    slots = [slot for slot in page.slots.values()][:3]
    for slot in slots:
        session.select(slot.metadata["root_node_id"], additive=True)
    start = session.document.to_dict()
    assert router.dispatch(command).ok
    assert session.fresh is not None, command["name"]
    assert session.history.last.after == session.document.to_dict() != start
    shown = router.payload()
    real = router.payload()  # a segunda lê tudo do documento
    assert shown == real
    shown["pages"][1]["nodes"][slots[0].metadata["root_node_id"]]["metadata"]["bound_image_source"] = "image://prévia"
    assert session.history.last.after == session.document.to_dict()  # o endereço da prévia não entra no Desfazer
    assert router.dispatch({"name": "undo"}).ok and session.document.to_dict() == start
    assert router.payload()["pages"] == real["pages"] or start != real


def test_light_copy_is_dropped_when_something_else_changed() -> None:
    router = _flyer_router(6)
    session = router.session
    session.select(next(iter(session.page.slots.values())).metadata["root_node_id"])
    router.dispatch({"name": "move", "dx": 5, "dy": 0, "snap": False})
    session.document.metadata["products"][0]["name"] = "OUTRO NOME"
    assert router.payload()["metadata"]["products"][0]["name"] == "OUTRO NOME"
    router.dispatch({"name": "move", "dx": 5, "dy": 0, "snap": False})
    session.page.nodes[next(iter(session.page.nodes))].name = "MUDADO POR FORA"
    assert router.dispatch({"name": "clear_selection"}).ok and session.fresh is None
    assert "MUDADO POR FORA" in {node["name"] for page in router.payload()["pages"] for node in page["nodes"].values()}


def test_turning_the_page_sends_no_pieces() -> None:
    from srstudio.graphics2.scene_update import SceneUpdates, apply_update
    router = _flyer_router()
    updates = SceneUpdates()
    assert updates.turn_page("x", {}) == ""
    scene = apply_update(None, updates.pack(router.payload()))
    target = router.session.document.pages[2]
    router.dispatch({"name": "select_page", "page_id": target.id})
    raw = updates.turn_page(target.id, {"selection": [], "anchor_id": "", "campaign": dict(target.metadata)})
    assert len(raw) < 6000 and all(set(page) == {"id"} for page in json.loads(raw)["pages"])
    scene = apply_update(scene, raw)
    real = router.payload()
    assert scene["active_page_id"] == target.id and scene["pages"] == real["pages"]
    assert updates.turn_page("não existe", {}) == ""


# ---- PowerPoint e Excel de fora ---------------------------------------------------
@pytest.mark.parametrize("data", (
    b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>',
    b'<!doctype a><a/>',
    '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'.encode("utf-16"),
    b"<a>" + b" " * (81 * 1024 * 1024) + b"</a>"), ids=("arquivo do computador", "doctype", "utf-16", "gigante"))
def test_dangerous_xml_is_refused_like_a_damaged_file(data) -> None:
    from xml.etree import ElementTree

    from srstudio.core import safe_xml
    for read in (safe_xml.fromstring, safe_xml.lxml_fromstring):
        with pytest.raises(ElementTree.ParseError):
            read(data)


def test_normal_office_xml_is_read_and_nothing_escapes_the_check() -> None:
    from pathlib import Path

    from srstudio.core import safe_xml
    text = '<?xml version="1.0" encoding="UTF-8"?><a><b n="1">CAFÉ &amp; PÃO &lt;DOCTYPE&gt;</b></a>'
    for read in (safe_xml.fromstring, safe_xml.lxml_fromstring):
        assert read(text.encode())[0].text == "CAFÉ & PÃO <DOCTYPE>"
    root = Path(safe_xml.__file__).parents[1]
    loose = [str(path.relative_to(root)) for path in root.rglob("*.py") if path.name != "safe_xml.py"
             and any(call in path.read_text(encoding="utf-8") for call in ("ET.fromstring(", "etree.fromstring(", "ET.parse(", "etree.parse(", "minidom"))]
    assert not loose
