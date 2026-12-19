"""Níveis de acesso, entrada no PC, preço protegido e registro."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_photo_clearance import _flyer, _photos
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio import access
from srstudio.access import Door, Person
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.price_guard import price_change, watch_prices
from srstudio.mobile import cloud
from srstudio.mobile.cloud import RelayConnection, RelayOffline

ROOT = Path(__file__).parents[1]
MIGRATION = ROOT / "supabase" / "migrations" / "20261218010000_sr_relay_access.sql"


@pytest.fixture(autouse=True)
def nobody(monkeypatch):
    monkeypatch.delenv(access.PERSON_ENV, raising=False)


def _person(role: str, **grants) -> Person:
    return Person("ana", "Ana", role, access.permissions_of(role, grants))


def _notes(folder=None) -> list[dict]:
    folder = folder or access.notes_folder()
    return [json.loads(file.read_text(encoding="utf-8")) for file in sorted(folder.glob("*.json"))] if folder.is_dir() else []


# ---- Regras ---------------------------------------------------------------------------
def test_pc_and_server_agree_on_what_each_level_can_do() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    rules = dict(re.findall(r"\('(\w+)', array\[([^\]]+)\]\)", sql))
    assert set(rules) == set(access.PERMISSIONS)
    for role in access.LEVELS:
        assert access.permissions_of(role) == {key: f"'{role}'" in rules[key] for key in access.PERMISSIONS}
    function = (ROOT / "supabase" / "functions" / "sr-relay" / "index.ts").read_text(encoding="utf-8")
    assert json.loads(re.search(r"const ROLES = (\[.+?\]);", function)[1]) == list(access.LEVELS)
    assert json.loads(re.search(r"const GRANTS = (\[.+?\]);", function)[1]) == list(access.PERMISSIONS)


def test_levels_only_grow_and_exceptions_win() -> None:
    counts = [sum(access.permissions_of(role).values()) for role in access.LEVELS]
    assert counts == sorted(counts) and counts[0] == 1 and counts[-1] == len(access.PERMISSIONS)
    made = access.permissions_of("designer", {"prices": True, "posters": False, "foguete": True, "log": "sim"})
    assert made["prices"] and not made["posters"] and not made["log"] and "foguete" not in made
    assert not any(access.permissions_of("inventado").values())


def test_without_sign_in_everything_is_open_and_the_studio_gets_the_person() -> None:
    assert access.current() is None and all(access.can(key) for key in access.PERMISSIONS)
    access.use(_person("publisher"))
    assert access.current() == _person("publisher") and access.can("flyers_view") and not access.can("flyers_make")
    assert "Ana (Divulgação)" in access.refusal("prices")
    access.use(None)
    assert access.can("prices")


# ---- Entrar no PC ------------------------------------------------------------------------
def test_sign_in_works_offline_only_after_entering_once(tmp_path) -> None:
    door = Door(tmp_path / "acesso.json")
    assert not door.asks

    def online(data):
        assert data == {"username": "ana", "password": "1234"}
        return {"username": "ana", "display_name": "Ana", "role": "manager", "permissions": access.permissions_of("manager", {"users": True})}

    def offline(_data):
        raise RelayOffline("Sem internet")
    with pytest.raises(ValueError, match="já usou"):
        door.enter("ana", "1234", offline)
    person = door.enter(" Ana ", "1234", online)
    assert person.permissions["users"] and person.level == "Gestor"
    door.set_asks(True)
    again = Door(tmp_path / "acesso.json")
    assert again.asks and again.last == "ana" and again.enter("ana", "1234", offline) == person
    with pytest.raises(ValueError, match="inválidos"):
        again.enter("ana", "9999", offline)
    raw = (tmp_path / "acesso.json").read_text(encoding="utf-8")
    assert "1234" not in re.sub(r'"(salt|seal)": "\w+"', "", raw)


def test_refused_by_the_server_stops_the_offline_copy(tmp_path) -> None:
    door = Door(tmp_path / "acesso.json")
    door.remember(_person("owner"), "1234")

    def refused(_data):
        raise ValueError("Usuário ou senha inválidos.")

    def offline(_data):
        raise RelayOffline("Sem internet")
    with pytest.raises(ValueError, match="inválidos"):
        door.enter("ana", "1234", refused)
    with pytest.raises(ValueError, match="já usou"):
        door.enter("ana", "1234", offline)


def test_damaged_file_does_not_lock_anyone_out(tmp_path) -> None:
    (tmp_path / "acesso.json").write_text("[1, 2", encoding="utf-8")
    assert not Door(tmp_path / "acesso.json").asks


# ---- Conversa com a loja ------------------------------------------------------------------
def test_server_words_reach_the_person_and_offline_is_different(monkeypatch) -> None:
    import io
    from urllib.error import HTTPError, URLError
    relay = RelayConnection.parse("https://loja.test/functions/v1/sr-relay/" + "0" * 24 + "/" + "a" * 43)
    answers = {}

    class Opener:
        def open(self, request, timeout):
            raise answers["error"]
    monkeypatch.setattr(cloud, "build_opener", lambda *_: Opener())

    def fail(code, body):
        answers["error"] = HTTPError("x", code, "x", {}, io.BytesIO(body))
    fail(409, '{"error": "Deixe pelo menos um Dono."}'.encode())
    with pytest.raises(ValueError, match="pelo menos um Dono"):
        relay.call("POST", "users", {}, "pc", explain=True)
    fail(409, b"{}")
    with pytest.raises(ValueError, match="outro PC"):
        relay.call("POST", "users", {}, "pc")
    for error in (URLError("x"), HTTPError("x", 503, "x", {}, io.BytesIO(b""))):
        answers["error"] = error
        with pytest.raises(RelayOffline):
            relay.call("POST", "login", {}, "pc", explain=True)


# ---- Registro --------------------------------------------------------------------------------
def test_notes_wait_for_the_internet_and_go_once(tmp_path) -> None:
    access.use(_person("manager"))
    for number in range(3):
        access.note("price_changed", f"Item {number}\n  com  espaço", folder=tmp_path)
    with pytest.raises(ValueError, match="sem nome"):
        access.note("foguete", folder=tmp_path)
    sent = []

    def broken(_rows):
        raise RelayOffline("x")
    with pytest.raises(RelayOffline):
        access.send_notes(broken, folder=tmp_path)
    (tmp_path / "0-quebrado.json").write_text("{", encoding="utf-8")
    assert access.send_notes(sent.extend, folder=tmp_path) == 3
    assert [row["detail"] for row in sent] == [f"Item {n} com espaço" for n in range(3)] and sent[0]["username"] == "ana"
    assert access.send_notes(sent.extend, folder=tmp_path) == 0 and len(sent) == 3


def test_notes_never_pile_up_forever(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(access, "_KEPT_NOTES", 5)
    for number in range(9):
        access.note("login", str(number), folder=tmp_path)
    sent = []
    access.send_notes(sent.extend, folder=tmp_path)
    assert [row["detail"] for row in sent] == ["4", "5", "6", "7", "8"]


# ---- Preço -------------------------------------------------------------------------------------
@pytest.fixture
def router():
    made = GraphicsCommandRouter(_flyer(9))
    watch_prices(made)
    return made


def _offer(router):
    _page, slot, _image = next(iter(_photos(router.session)))
    return slot


def test_only_who_can_changes_a_price_by_any_path(router) -> None:
    slot = _offer(router)
    name = slot.metadata["product_snapshot"]["name"]
    paths = ({"name": "update_product_data", "product_id": slot.product_id, "changes": {"price": "3,21"}, "cascade": True},
             {"name": "set_offer_price", "page_id": router.session.page.id, "slot_id": slot.id, "price": "3.21"},
             {"name": "talk", "text": f"preço do {name} para 3,21"},
             {"name": "edit_text", "node_id": slot.node_by_role["price_reais"], "text": "998"})
    access.use(_person("designer"))
    for command in paths:
        result = router.dispatch(command)
        assert not result.changed and "mudar preço" in (result.message + str(result.payload)), command
    assert not _notes()
    # Nome e foto continuam livres para quem monta encarte, mesmo com o preço igual no formulário.
    same = slot.metadata["product_snapshot"]
    assert router.dispatch({"name": "update_product_data", "product_id": slot.product_id,
                            "changes": {"display_name": "NOME NOVO", "price": str(same["price"]).replace(".", ",")}, "cascade": True}).ok
    assert not _notes()
    access.use(_person("designer", prices=True))
    assert router.dispatch(paths[0]).ok
    rows = _notes()
    assert len(rows) == 1 and rows[0]["action"] == "price_changed" and rows[0]["detail"].startswith("NOME NOVO: ") and rows[0]["detail"].endswith("para 3,21")


def test_price_notes_say_before_and_after_once(router) -> None:
    slot = _offer(router)
    name = slot.metadata["product_snapshot"]["name"]
    assert router.dispatch({"name": "talk", "text": f"preço do {name} para 7,77"}).ok
    rows = _notes()
    assert len(rows) == 1 and rows[0]["detail"].endswith("para 7,77") and rows[0]["display_name"] == "Este PC"
    assert price_change(router.session, {"name": "update_product_data", "product_id": slot.product_id, "changes": {"price": "R$ 7,77"}}) == ""
    assert price_change(router.session, {"name": "move", "dx": 1}) == "" and price_change(router.session, {"name": "update_product_data", "changes": 3}) == ""


# ---- Telas ----------------------------------------------------------------------------------------
def test_shell_checks_every_protected_door() -> None:
    source = (ROOT / "src" / "srstudio" / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert '"Encartes Studio": "flyers_make"' in source and 'self._allowed("users")' in source and 'self._allowed("log")' in source
    assert 'access.can("prices")' in (ROOT / "src" / "srstudio" / "app" / "advanced_posters.py").read_text(encoding="utf-8")


def test_accounts_window(tmp_path, monkeypatch) -> None:
    tk = pytest.importorskip("tkinter")
    from srstudio.app import access_view as view
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    root.withdraw()
    sent = []
    users = [{"username": "lucas", "display_name": "Lucas", "role": "owner", "active": True, "grants": {}, "last_login": "2026-12-17T20:00:00+00:00"},
             {"username": "ana", "display_name": "Ana", "role": "designer", "active": False, "grants": {"prices": True}, "last_login": None}]

    class Relay:
        def call(self, method, path, data, instance, explain=False):
            sent.append((path, data))
            if path == "login":
                return {"username": "lucas", "display_name": "Lucas", "role": "owner", "permissions": access.permissions_of("owner")}
            return {"users": users, "require_account": False} if path == "users" and method == "GET" else {"log": [
                {"id": 2, "at": "2026-12-17T20:00:00+00:00", "display_name": "Ana", "action": "price_changed", "detail": "Acém", "source": "pc"}]} if path == "log/list" else {"status": "ok"}
    monkeypatch.setattr(view, "_relay", lambda _cloud: (Relay(), "pc"))
    monkeypatch.setattr(view, "run_background", lambda _w, work, done, failed=None, name="": done(work()))
    door = Door(tmp_path / "acesso.json")
    try:
        window = view.UsersWindow(root, None, door)
        assert window.tree.item("ana", "values")[2] == "Encartes *" and window.tree.item("ana", "values")[4] == "Nunca entrou"
        window.tree.selection_set("ana")
        window.update()
        assert window.checks["prices"].get() and not window.checks["approve"].get() and "Reativar" in window.save.cget("text")
        window.checks["posters"].set(False)
        window._save_user()
        path, data = next(item for item in reversed(sent) if item[0] == "users" and item[1])
        assert data["grants"] == {"posters": False, "prices": True} and "password" not in data and data["role"] == "designer"
        window._new()
        window.display_name.set("Beto")
        window.username.set("beto")
        window.pin.set("12")
        before = len(sent)
        window._save_user()
        assert len(sent) == before and "4 números" in window.status.get()
        # Beta 1.11: o PC sempre pede login, então a janela não tem mais a chave "pedir usuário neste PC".
        assert not hasattr(window, "ask_here")
        texts = []

        def collect(widget):
            try:
                texts.append(str(widget.cget("text")))
            except tk.TclError:
                pass
            for child in widget.winfo_children():
                collect(child)
        collect(window)
        assert any("toda vez que abre" in text for text in texts)
        entered = []
        dialog = view.SignIn(window, None, door, entered.append)
        dialog.username.set("lucas")
        dialog.pin.set("4321")
        dialog._enter()
        assert entered[0].username == "lucas" and door.last == "lucas"
        log = view.LogWindow(window, None)
        assert log.tree.item("2", "values")[2] == "Mudou preço"
        log.filter.set("Entrou")
        log._paint()
        assert not log.tree.get_children()
    finally:
        root.destroy()
