#!/usr/bin/env python3
"""Beta 1.49: a entrada com o código errado e a janela "PCs da loja", sem falar com a loja de verdade."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import shutil
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
CODE = "https://loja.example/functions/v1/sr-relay/" + "a" * 24 + "/" + "D" * 43


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "pcs149"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio.access import Door
    from srstudio.app import access_view, login_view, pcs_view, professional, turbo_posters
    from srstudio.mobile.cloud import CloudSync, RelayConnection, WrongStoreCode
    listed = [{"instance": "a", "name": "ESCRITORIO", "main": True, "mine": True, "added_by": "", "seen_at": "2026-12-28T18:00:00+00:00"},
              {"instance": "b", "name": "CAIXA-02", "main": False, "mine": False, "added_by": "Lucas", "seen_at": "2026-12-28T19:30:00+00:00"}]
    RelayConnection.call = lambda *_a, **_k: {"pcs": listed, "users": [], "require_account": True}  # type: ignore[method-assign]
    errors: list[str] = []
    root = turbo_posters.SRStudioTurboPosters()
    root.report_callback_exception = lambda kind, error, _trace: errors.append(f"{kind.__name__}: {error}")
    root.set_setting(opening_animation=False)
    professional._show_splash(root)
    root.after(2000, root.quit)
    root.mainloop()

    def shot(window: tk.Toplevel, name: str) -> None:
        window.geometry("+20+20")
        window.attributes("-topmost", True)
        window.lift()
        root.after(1200, root.quit)
        root.mainloop()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        ImageGrab.grab((x, y, x + window.winfo_width(), y + window.winfo_height())).save(out / f"beta-149-{name}.png")

    def refuse(_data):
        raise WrongStoreCode("Este é o código do celular. Para ligar um PC, use o código que aparece no PC principal, em Contas e acesso.")
    login = login_view.LoginScreen(root, Door(home / "acesso.json"), refuse, lambda _p: None, connected=lambda: True, connect=lambda _c: None, version="Beta 1.49")
    login.username.set("lucas")
    login.pin.set("1234")
    login._enter()
    shot(login, "entrada")
    login._closed = True
    login.destroy()
    cloud = CloudSync(home / "cloud.json", None, None)
    cloud.configure(CODE)
    window = pcs_view.PcsWindow(root, cloud, when=access_view._when)
    root.after(600, lambda: (window.tree.selection_set("b"), window.copy_code()))
    shot(window, "pcs")
    window.destroy()
    users = access_view.UsersWindow(root, cloud, Door(home / "acesso.json"))
    shot(users, "contas")
    if users.winfo_reqheight() > users.winfo_height():
        errors.append("Contas não cabe na janela")
    users.destroy()
    root.set_ui_theme("dark")
    shot(pcs_view.PcsWindow(root, cloud, when=access_view._when), "pcs-escuro")
    print("ERROS:", len(errors), *map(ascii, errors), sep="\n    ", flush=True)
    os._exit(1 if errors else 0)


if __name__ == "__main__":
    raise SystemExit(main())
