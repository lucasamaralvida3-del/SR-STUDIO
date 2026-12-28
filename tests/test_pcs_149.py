"""Beta 1.49: mais de um PC na loja, e o código certo para ligar cada um."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from uuid import uuid4

import pytest

from srstudio import access
from srstudio.mobile import cloud
from srstudio.mobile.cloud import CloudSync, OtherPc, RelayConnection, WrongStoreCode

ROOT = Path(__file__).resolve().parents[1]
CODE = "https://loja.example/functions/v1/sr-relay/" + "a" * 24 + "/" + "D" * 43
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


class _Store:
    def outcomes(self):
        return {}


class _Catalog:
    def export_relay(self):
        return []


def _sync(tmp_path) -> CloudSync:
    sync = CloudSync(tmp_path / "cloud.json", _Store(), _Catalog())
    sync.configure(CODE)
    return sync


def _refuse(monkeypatch, code: int, body: bytes) -> None:
    class Opener:
        def open(self, request, timeout):
            raise HTTPError("x", code, "x", {}, io.BytesIO(body))
    monkeypatch.setattr(cloud, "build_opener", lambda *_: Opener())


def test_the_wrong_code_and_the_other_pc_are_told_apart(monkeypatch):
    relay = RelayConnection.parse(CODE)
    _refuse(monkeypatch, 401, json.dumps({"error": "Este é o código do celular.", "reason": "store_code"}).encode())
    with pytest.raises(WrongStoreCode, match="celular"):
        relay.call("POST", "login", {}, "pc", explain=True)
    _refuse(monkeypatch, 403, json.dumps({"error": "Este PC ainda não foi autorizado."}).encode())
    with pytest.raises(ValueError, match="autorizado") as found:
        relay.call("POST", "login", {}, "pc", explain=True)
    assert not isinstance(found.value, WrongStoreCode)
    _refuse(monkeypatch, 409, b"{}")
    with pytest.raises(OtherPc):
        relay.call("POST", "sync", {}, "pc")


def _run_with(sync: CloudSync, monkeypatch, answers) -> list[tuple[str, dict]]:
    """Roda a sincronização de verdade contra ``answers(volta, caminho, dados)``; a volta avança a cada espera."""
    calls: list[tuple[str, dict]] = []
    turn = {"n": 0}
    real = RelayConnection.parse(CODE)

    class Relay:
        def call(self, _method, path, data, _instance, **_options):
            calls.append((path, data))
            return answers(turn["n"], path, data)
    monkeypatch.setattr(RelayConnection, "parse", classmethod(lambda _cls, _value: Relay()))
    monkeypatch.setattr(Relay, "code", lambda self, token=None: real.code(token), raising=False)

    def wait(_seconds):
        turn["n"] += 1
        if turn["n"] >= 2:
            sync._stop.set()
    monkeypatch.setattr(sync._wake, "wait", wait)
    monkeypatch.setattr(sync, "_send_notes", lambda *_a: calls.append(("notas", {})))
    sync._run()
    return calls


def test_an_extra_pc_never_asks_for_the_phone_orders(tmp_path, monkeypatch):
    sync = _sync(tmp_path)
    states = []

    def answers(_turn, path, _data):
        states.append(sync.state)
        raise OtherPc("outro")
    calls = _run_with(sync, monkeypatch, answers)
    assert {path for path, _data in calls} == {"pairing", "notas"}  # tenta se apresentar e manda só o registro
    assert sync.extra and sync.pairing == "" and "PC principal" in states[-1]
    assert states[-1].startswith("Conectado")  # não é um problema para a Central avisar


def test_a_pc_that_becomes_the_main_keeps_the_phones_connected(tmp_path, monkeypatch):
    sync = _sync(tmp_path)

    def answers(turn, path, data):
        if turn == 0:
            raise OtherPc("outro")
        return {"kept": True} if path == "pairing" and "renew" not in data else {"requests": []}
    calls = _run_with(sync, monkeypatch, answers)
    assert not sync.extra and [path for path, _data in calls].count("sync") == 1
    assert sync.pairing == ""  # o código daqui não é o dos celulares: não mostra um que não funciona


def test_changing_the_phone_code_is_only_by_request_and_only_in_the_main_pc(tmp_path, monkeypatch):
    sync = _sync(tmp_path)
    monkeypatch.setattr(CloudSync, "running", property(lambda _self: True))
    sync.extra = True
    with pytest.raises(ValueError, match="PC principal"):
        sync.renew()
    sync.extra = False
    sync.renew()
    asked = []

    def answers(_turn, path, data):
        if path == "pairing":
            asked.append(data)
        return {"requests": []}
    _run_with(sync, monkeypatch, answers)
    assert asked == [{"android": sync.settings["android"], "renew": True}] and "renew" not in sync.settings


def test_a_wrong_code_can_be_replaced_while_it_is_still_trying(tmp_path, monkeypatch):
    sync = _sync(tmp_path)
    before = dict(sync.settings)

    def never(*_args, **_options):
        raise cloud.RelayOffline("sem internet")
    monkeypatch.setattr(RelayConnection, "call", never)
    sync.start()
    right = CODE[:-43] + "E" * 43
    try:
        with pytest.raises(ValueError, match="Cole a conexão"):
            sync.relink("qualquer coisa")
        assert sync.running
        sync.relink(right)
        assert sync.running and sync.settings["connection"] == right
        assert sync.settings["instance"] == before["instance"] and sync.settings["android"] == before["android"]
    finally:
        sync.stop(persist=False)
        sync._thread.join(5)


def test_the_server_change_only_adds_and_asks_for_an_owner():
    sql = next((ROOT / "supabase" / "migrations").glob("*_sr_relay_more_pcs.sql")).read_text(encoding="utf-8")
    assert "drop table" not in sql.lower() and "drop column" not in sql.lower()
    assert "enable row level security" in sql and "revoke all on table public.sr_relay_pcs from public, anon, authenticated" in sql
    edge = (ROOT / "supabase" / "functions" / "sr-relay" / "index.ts").read_text(encoding="utf-8")
    for op in ("desktop_pc_remove", "desktop_pc_main"):
        assert op in sql and edge.count(f'"{op}"') >= 3
    for action in ("pc_added", "pc_removed", "pc_main"):
        assert action in access.ACTIONS and action in sql


def test_the_backup_takes_the_produce_corrections_to_the_new_pc_but_never_the_store_code():
    from srstudio.diagnostics import backup
    assert "verduras.json" in backup.sources()["programa"].items and "cloud.json" in backup.SECRET


@needs_screen
def test_login_shows_how_to_fix_the_code(tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import login_view as login

    def run(_widget, work, done, failed=None, name=""):
        try:
            result = work()
        except Exception as error:  # noqa: BLE001
            failed(error)
        else:
            done(result)
    monkeypatch.setattr(login, "run_background", run)
    asked = []

    def ask(_data):
        raise WrongStoreCode("Este é o código do celular.")
    root = tk.Tk()
    root.withdraw()
    try:
        screen = login.LoginScreen(root, access.Door(tmp_path / "acesso.json"), ask, lambda _p: None, connected=lambda: True, connect=asked.append)
        screen.update()
        assert not screen.link_box.winfo_ismapped()
        screen.username.set("lucas")
        screen.pin.set("1234")
        screen._enter()
        screen.update()
        assert screen.link_box.winfo_ismapped() and "Copiar código" in screen.link_text.cget("text") and "celular" in screen.status.get()
        bottom = screen.footer.winfo_rooty() + screen.footer.winfo_height()
        assert bottom <= screen.winfo_rooty() + screen.winfo_height()
        monkeypatch.setattr("tkinter.simpledialog.askstring", lambda *a, **k: CODE)
        screen._link_store()
        screen.update()
        assert asked == [CODE] and not screen.link_box.winfo_ismapped()
    finally:
        root.destroy()


@needs_screen
def test_the_window_lists_copies_and_changes_the_pcs(tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import pcs_view
    main, extra = str(uuid4()), str(uuid4())
    listed = [{"instance": main, "name": "ESCRITORIO", "main": True, "mine": True, "added_by": "", "seen_at": None},
              {"instance": extra, "name": "CAIXA-02", "main": False, "mine": False, "added_by": "Lucas", "seen_at": None}]
    sent = []

    def call(_self, method, path, data, _instance, *, explain=False):
        sent.append((method, path, data))
        return {"pcs": listed, "users": []} if path == "users" else {"status": "ok"}
    monkeypatch.setattr(RelayConnection, "call", call)
    monkeypatch.setattr(pcs_view, "run_background", lambda _w, work, done, _failed=None, name="": done(work()))
    monkeypatch.setattr(pcs_view.simpledialog, "askstring", lambda *_a, **_k: "4321")
    sync = _sync(tmp_path)
    access.use(access.Person("lucas", "Lucas", "owner", access.permissions_of("owner")))
    root = tk.Tk()
    try:
        window = pcs_view.PcsWindow(root, sync, when=lambda _value: "hoje")
        root.update()
        rows = [window.tree.item(key, "values")[:3] for key in window.tree.get_children()]
        assert rows == [("ESCRITORIO (este PC)", "Principal", ""), ("CAIXA-02", "Autorizado", "Lucas")]
        window.copy_code()
        assert root.clipboard_get() == CODE and sync.settings["android"] not in CODE
        window.tree.selection_set(main)
        root.update()
        assert str(window.remove.cget("state")) == "disabled" and str(window.main.cget("state")) == "disabled"
        window.tree.selection_set(extra)
        root.update()
        window.take_out()
        root.update()
        assert ("POST", "pcs/remove", {"instance": extra, "username": "lucas", "password": "4321"}) in sent
        window.tree.selection_set(extra)
        window.make_main()
        root.update()
        assert ("POST", "pcs/main", {"instance": extra, "username": "lucas", "password": "4321"}) in sent
        assert window.status.get() == "CAIXA-02 agora é o PC principal."
        assert window.copy.winfo_rooty() + window.copy.winfo_height() <= window.winfo_rooty() + window.winfo_height()
    finally:
        access.use(None)
        root.destroy()
