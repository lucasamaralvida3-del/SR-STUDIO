#!/usr/bin/env python3
"""Fotografa a tela de login da Beta 1.11 (normal, PIN errado e PC sem loja)."""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home111"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import tkinter as tk

    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import login_view as login

    root = tk.Tk()
    root.withdraw()
    failures: list[str] = []
    login.run_background = lambda _w, work, done, failed=None, name="": _run(work, done, failed)

    def ask(data):
        if data["password"] != "4321":
            raise ValueError("Usuário ou PIN não conferem. Confira e tente de novo.")
        return {"username": "lucas", "display_name": "Lucas", "role": "owner", "permissions": access.permissions_of("owner")}

    def wait(ms: int) -> None:
        root.after(ms, root.quit)
        root.mainloop()

    def grab(window, name: str) -> None:
        window.update()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        ImageGrab.grab((x, y, x + window.winfo_width(), y + window.winfo_height())).convert("RGB").save(out / f"{name}.png")

    for name, connected, wrong, hour in (("login-111-entrar", True, False, 20), ("login-111-pin-errado", True, True, 9),
                                         ("login-111-pc-sem-loja", False, False, 14)):
        try:
            door = access.Door(home / f"{name}.json")
            door.data["last"] = "lucas"
            screen = login.LoginScreen(root, door, ask, lambda _p: None, connected=lambda c=connected: c, version="Beta 1.11",
                                       now=datetime(2026, 12, 19, hour, 0))
            screen.attributes("-topmost", True)
            wait(900)
            if wrong:
                screen.pin.set("1111")
                screen._enter()
                wait(400)
            grab(screen, name)
            if name == "login-111-entrar":  # alguns instantes do movimento
                for ms in (500, 1500, 3200):
                    wait(ms // 3)
                    grab(screen, f"{name}-mexendo-{ms}")
            screen._closed = True
            screen.destroy()
        except Exception:  # noqa: BLE001
            failures.append(f"{name}\n{traceback.format_exc()}")
    try:
        from srstudio.app import shell_look as shell

        opening = shell.StudioOpening(root)
        opening.window.attributes("-topmost", True)
        opening._closed = True  # sem relógio: cada foto escolhe o instante
        for ms, outro in ((350, None), (900, None), (1650, None), (2400, None), (4300, None), (5000, .45), (5000, 1.0)):
            opening.draw(ms, outro)
            wait(120)
            grab(opening.window, f"login-111-estudio-{ms:04d}" + ("" if outro is None else f"-saindo-{round(outro * 100):03d}"))
        opening.window.destroy()
    except Exception:  # noqa: BLE001
        failures.append(f"abertura do estudio\n{traceback.format_exc()}")
    print("\n".join(failures) or "Tela de login e abertura do estudio fotografadas.")
    root.destroy()
    return 1 if failures else 0


def _run(work, done, failed):
    try:
        result = work()
    except Exception as error:  # noqa: BLE001
        if failed:
            failed(error)
        return
    done(result)


if __name__ == "__main__":
    raise SystemExit(main())
