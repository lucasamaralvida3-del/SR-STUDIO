#!/usr/bin/env python3
"""Beta 1.25: a cópia de segurança em Configurações, feita e desfeita de verdade, no claro e no escuro."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home125"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home / "Roaming"), LOCALAPPDATA=str(home / "Local"), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, professional, turbo_posters
    from srstudio.diagnostics import backup
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def start():
        app = turbo_posters.SRStudioTurboPosters()
        app.set_setting(opening_animation=False)
        professional._show_splash(app)
        settle(app, 2500)
        access.use(access.Person("ana", "Ana", "owner", access.permissions_of("owner")))
        app._paint_person()
        return app

    def settle(app, milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def shot(app, name: str) -> None:
        settle(app, 500)
        app.update_idletasks()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + app.winfo_width(), y + app.winfo_height())).save(out / f"tela-125-{name}.png")
    pen = out / "pendrive125"
    pen.mkdir(exist_ok=True)
    columns = home / ".srstudio5" / "colunas.json"
    app = start()
    try:
        app.navigate("Configurações")
        shot(app, "sem-pasta")
        columns.write_text('{"ARTIGO": "name"}', encoding="utf-8")
        app.set_setting(backup_folder=str(pen), backup_last="")
        app._daily_backup()  # a do dia, com o programa usando os bancos
        for _ in range(40):
            settle(app, 250)
            if not app._backing_up:
                break
        check(len(backup.copies(pen)) == 1 and bool(app._ui_theme_settings.backup_last), "a cópia do dia foi feita com o programa aberto")
        app._daily_backup()
        check(not app._backing_up, "não faz duas no mesmo dia")
        app.navigate("Configurações")
        shot(app, "com-pasta")
        app.set_ui_theme("dark")
        app.navigate("Configurações")
        shot(app, "noite")
        app.set_setting(backup_folder=str(out / "tirado"))
        app.run_backup()
        settle(app, 1500)
        shot(app, "pasta-sumiu")
        app.set_setting(backup_folder=str(pen))
        columns.write_text('{"ARTIGO": "code"}', encoding="utf-8")
        backup.ask_to_restore(backup.copies(pen)[0])
    except Exception as exc:
        failures.append(f"{type(exc).__name__}: {exc}")
        import traceback
        traceback.print_exc()
    app.destroy()
    app = start()
    check(columns.read_text(encoding="utf-8") == '{"ARTIGO": "name"}', "a cópia voltou ao abrir de novo")
    settle(app, 2500)
    shot(app, "voltou")
    app.destroy()
    print("falhas:", failures or "nenhuma")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
