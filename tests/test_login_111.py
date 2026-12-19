"""Beta 1.11: tela de login toda vez que o SR Studio abre; só o último usuário fica salvo."""
from __future__ import annotations

import json
import sys
import tkinter as tk
from datetime import datetime

import pytest

from srstudio import access
from srstudio.access import Door, Person
from srstudio.app import login_view as login

OWNER = {"username": "lucas", "display_name": "Lucas", "role": "owner", "permissions": access.permissions_of("owner")}


def test_greeting_follows_the_clock():
    assert login.greeting(6) == "BOM DIA!" and login.greeting(11) == "BOM DIA!"
    assert login.greeting(12) == "BOA TARDE!" and login.greeting(17) == "BOA TARDE!"
    assert login.greeting(18) == "BOA NOITE!" and login.greeting(2) == "BOA NOITE!"


def test_the_navy_side_keeps_moving_within_its_limits():
    words = set()
    for ms in range(0, 20000, 137):
        frame = login.login_frame(ms)
        assert all(-16.001 <= lift <= 0.001 for lift in frame["tiles"])
        assert all(0 <= shape["dx"] <= 70.001 and -90.001 <= shape["dy"] <= 0.001 and 0 <= shape["angle"] <= 40.001 for shape in frame["shapes"])
        assert -0.31 <= frame["shine"] <= 1.31
        assert 0 <= frame["word_alpha"] <= 1
        words.add(frame["word"])
    assert words == {0, 1, 2}, "as três palavras aparecem"
    assert login.login_frame(1000)["word_alpha"] == 1 and login.login_frame(1000)["word_y"] == 0
    assert login.login_frame(0)["tiles"] != login.login_frame(600)["tiles"], "os ícones sobem e descem"


def test_only_the_last_username_is_kept_never_the_pin(tmp_path):
    door = Door(tmp_path / "acesso.json")
    person = door.enter("Lucas ", "4321", lambda data: OWNER)
    assert person.username == "lucas" and door.last == "lucas"
    saved = (tmp_path / "acesso.json").read_text(encoding="utf-8")
    assert "4321" not in saved, "o PIN nunca fica salvo"
    assert json.loads(saved)["last"] == "lucas"

    def refuse(_data):
        raise ValueError("Usuário ou PIN inválidos.")
    with pytest.raises(ValueError):
        door.enter("ana", "1111", refuse)
    assert Door(tmp_path / "acesso.json").last == "lucas", "um erro não troca o último usuário"


def test_without_internet_only_who_already_entered_here(tmp_path):
    door = Door(tmp_path / "acesso.json")
    door.enter("lucas", "4321", lambda data: OWNER)

    def offline(_data):
        raise ConnectionError
    assert door.enter("lucas", "4321", offline).display_name == "Lucas"
    with pytest.raises(ValueError):
        door.enter("lucas", "0000", offline)
    with pytest.raises(ValueError):
        door.enter("ana", "1234", offline)


def test_installed_program_never_skips_the_login(monkeypatch):
    from srstudio.app import turbo_posters

    monkeypatch.setenv("SR_STUDIO_SKIP_LOGIN", "1")
    assert turbo_posters._login_skipped()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert not turbo_posters._login_skipped()


def _root():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    root.withdraw()
    return root


def test_login_screen_enters_shows_errors_and_links_the_store(tmp_path, monkeypatch):
    root = _root()
    monkeypatch.setattr(login, "run_background", lambda _w, work, done, failed=None, name="": _run(work, done, failed))
    door = Door(tmp_path / "acesso.json")
    door.data["last"] = "lucas"
    answers = {"pin": "4321"}

    def ask(data):
        if data["password"] != answers["pin"]:
            raise ValueError("Usuário ou PIN não conferem. Confira e tente de novo.")
        return OWNER
    entered, closed, linked = [], [], []
    state = {"connected": False}
    try:
        screen = login.LoginScreen(root, door, ask, entered.append, closed=lambda: closed.append(1),
                                   connected=lambda: state["connected"], connect=lambda code: (linked.append(code), state.update(connected=True)),
                                   version="Beta 1.11", now=datetime(2026, 12, 19, 20, 30))
        screen.update()
        assert screen.username.get() == "lucas" and screen.pin.get() == "", "lembra só o usuário; o PIN começa vazio"
        assert screen.link_box.winfo_ismapped(), "PC sem loja mostra como ligar"
        screen.pin.set("4321")
        screen._enter()
        assert not entered and "Ligue este PC" in screen.status.get()
        monkeypatch.setattr("tkinter.simpledialog.askstring", lambda *a, **k: " codigo-do-pc ")
        screen._link_store()
        screen.update()
        assert linked == ["codigo-do-pc"] and not screen.link_box.winfo_ismapped() and screen.status.get() == ""
        screen.pin.set("1111")
        screen._enter()
        screen.update()
        assert screen.alert.winfo_ismapped() and "não conferem" in screen.status.get() and screen.pin.get() == ""
        assert str(screen.button.cget("state")) == "normal"
        screen._toggle_pin()
        assert screen.pin_entry.cget("show") == "" and screen.show_button.cget("text") == "Esconder"
        screen.draw(1234)  # o lado azul-marinho se mexe sem erro
        screen.pin.set("4321")
        screen._enter()
        assert entered and entered[0].username == "lucas" and not closed
        assert not screen.winfo_exists()
    finally:
        root.destroy()


def _run(work, done, failed):
    try:
        result = work()
    except Exception as error:  # noqa: BLE001 - o mesmo caminho do run_background
        if failed:
            failed(error)
        return
    done(result)


def test_closing_the_login_closes_the_program(tmp_path):
    root = _root()
    closed = []
    try:
        screen = login.LoginScreen(root, Door(tmp_path / "acesso.json"), lambda d: OWNER, lambda p: None, closed=lambda: closed.append(1))
        screen._close()
        assert closed == [1]
    finally:
        root.destroy()


def test_sr_studio_asks_for_login_every_time_it_opens(tmp_path, monkeypatch):
    monkeypatch.delenv("SR_STUDIO_SKIP_LOGIN", raising=False)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    try:
        studio = SRStudioTurboPosters()
    except tk.TclError as error:
        if "display" in str(error).lower():
            pytest.skip("Tk display unavailable")
        raise
    try:
        access.use(None)
        studio._ask_who()
        studio.update()
        assert isinstance(studio._sign_in, login.LoginScreen)
        assert studio.state() == "withdrawn", "só a tela de login aparece"
        screen = studio._sign_in
        screen.destroy()
        screen.done(Person.from_answer(OWNER))
        studio.update()
        assert access.current().username == "lucas" and studio._sign_in is None
        assert studio.state() != "withdrawn"
    finally:
        access.use(None)
        studio.destroy()
