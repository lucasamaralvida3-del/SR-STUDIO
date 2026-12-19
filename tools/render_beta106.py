#!/usr/bin/env python3
"""Abre o SR Studio pedindo usuário, entra com níveis diferentes e confere o que cada um consegue."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    home = root / "home"
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from render_studio_shell import bigger_screen
    bigger_screen()
    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import access_view, advanced_posters, cartazes_productivity, turbo_posters
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    people = {"lucas": ("Lucas", "owner"), "marina": ("Marina", "manager"), "ana": ("Ana", "designer"), "beto": ("Beto", "operator")}
    log = [("price_changed", "Acém bovino: de 29,90 para 27,90", "Marina", "pc"), ("flyer_approved", "Terça Verde 15/12", "Marina", "app"), ("flyer_shared", "Terça Verde 15/12, 6 páginas", "Ana", "pc"),
           ("poster_request", "Café torrado 500 g", "Beto", "app"), ("user_created", "Beto: Operador", "Lucas", "pc"), ("login", "", "Lucas", "app")]

    class Shop:
        def call(self, method, path, data, instance, explain=False):
            if path == "login":
                if data["username"] not in people or data["password"] != "1234":
                    raise ValueError("Usuário ou PIN inválidos.")
                name, role = people[data["username"]]
                return {"username": data["username"], "display_name": name, "role": role, "permissions": access.permissions_of(role)}
            if path == "users":
                return {"require_account": False, "users": [{"username": key, "display_name": name, "role": role, "active": key != "beto", "grants": {"prices": True} if key == "ana" else {},
                                                             "last_login": "2026-12-17T20:15:00+00:00"} for key, (name, role) in people.items()]}
            if path == "log/list":
                return {"log": [{"id": 100 - i, "at": f"2026-12-17T{20 - i}:05:00+00:00", "display_name": who, "action": action, "detail": detail, "source": source}
                                for i, (action, detail, who, source) in enumerate(log)]}
            return {"status": "ok"}
    access_view._relay = lambda _cloud: (Shop(), "pc")
    access.Door().set_asks(True)
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.attributes("-topmost", True)
    failures: list[str] = []

    def settle(milliseconds: int = 1200) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def shot(name: str, window=None) -> None:
        if window is not None:
            window.attributes("-topmost", True)
            window.lift()
        settle()
        box = window or app
        x, y = box.winfo_rootx(), box.winfo_rooty()
        ImageGrab.grab((x, y, x + box.winfo_width(), y + box.winfo_height())).convert("RGB").save(root / f"{name}.png")

    def check(good: bool, what: str) -> None:
        if not good:
            failures.append(what)

    def enter(username: str, pin: str) -> None:
        app._sign_in.username.set(username)
        app._sign_in.pin.set(pin)
        app._sign_in.button.invoke()
        settle(1500)
    settle(1500)
    check(app._sign_in is not None, "não pediu usuário ao abrir")
    enter("beto", "9999")
    check(app._sign_in is not None and "inválidos" in app._sign_in.status.get(), "aceitou PIN errado")
    shot("tela-entrada")
    enter("beto", "1234")
    check(access.current() is not None and access.current().level == "Operador", "Operador não entrou")
    opened = []
    app._show_graphics2_studio_entrypoint = lambda: opened.append("estudio")
    app.navigate("Encartes Studio")
    app._open_users()
    app._open_log()
    check(not opened and not any(isinstance(w, (access_view.UsersWindow, access_view.LogWindow)) for w in app.winfo_children()), "Operador abriu o que não podia")
    shot("tela-operador")
    app._switch_person()
    settle(400)
    enter("ana", "1234")
    app.navigate("Encartes Studio")
    check(opened == ["estudio"], "Encartes não abriu o estúdio")
    app._switch_person()
    settle(400)
    enter("lucas", "1234")
    app.navigate("Início")
    for theme in ("light", "dark"):
        app.set_ui_theme(theme)
        app._open_users()
        users = next(w for w in app.winfo_children() if isinstance(w, access_view.UsersWindow))
        settle()
        users.tree.selection_set("ana")
        shot(f"tela-contas-{theme}", users)
        check(users.winfo_reqheight() <= users.winfo_height(), f"Contas não cabe na janela ({users.winfo_reqheight()} > {users.winfo_height()})")
        users.destroy()
        app._open_log()
        records = next(w for w in app.winfo_children() if isinstance(w, access_view.LogWindow))
        shot(f"tela-registro-{theme}", records)
        check(len(records.tree.get_children()) == len(log), "registro incompleto")
        records.destroy()
    shot("tela-dono")
    print("falhas:", failures)
    app.destroy()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
