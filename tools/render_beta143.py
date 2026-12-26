#!/usr/bin/env python3
"""Tutorial do primeiro acesso no programa de verdade, com janela (Beta 1.43)."""
from __future__ import annotations

import argparse
import os
import shutil

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "home143"
    shutil.rmtree(home, ignore_errors=True)  # sempre como num PC novo
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, professional, turbo_posters

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    failures: list[str] = []

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def shot(name: str) -> None:
        app.update()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((max(0, x), max(0, y), x + app.winfo_width(), y + app.winfo_height())).save(out / f"tutorial-143-{name}.png")

    professional._show_splash(app)
    settle(2500)
    # O mesmo caminho do login: entra, pergunta da senha, e só então o tutorial.
    person = access.Person("ana", "Ana Paula", "owner", access.permissions_of("owner"), given_pin=True)
    access.use(person)
    app._paint_person()
    app.navigate("Início")
    app._pin_window = turbo_posters.PinWindow(app, app._door, person, lambda _data: {}, typed="1234")
    app.after(900, app._first_steps)
    settle(1600)
    check(app._tutorial is None, "com a pergunta da senha aberta, o tutorial espera")
    shot("00-senha")
    app._pin_window.no.invoke()
    settle(1500)
    tutorial = app._tutorial
    check(tutorial is not None and not tutorial.closed, "depois da pergunta, o tutorial abre")
    for number, step in enumerate(tutorial.steps, 1):
        settle(250)
        check(not step.target or tutorial._spot(step) is not None, f"o passo {step.title} aponta para a aba")
        shot(f"{number:02d}")
        tutorial.next()
    check(tutorial.closed and not app._seen_tutorial.pending("ana"), "no fim, fica anotado que a pessoa já viu")
    app._first_steps()
    settle(300)
    check(app._tutorial is tutorial, "não aparece de novo")
    app.set_ui_theme("dark")
    app.geometry("1280x700+0+0") if os.name != "nt" else (app.state("normal"), app.geometry("1280x700+0+0"))
    settle(900)
    app._show_tutorial()
    for _ in range(5):
        app._tutorial.next()
    settle(300)
    shot("20-noite-pequena")
    app.geometry("1180x640+0+0")
    settle(900)
    check(app._tutorial.size == (app.winfo_width(), app.winfo_height()), "mudar o tamanho da janela ajusta o tutorial")
    app._tutorial.close()
    access.use(access.Person("caixa", "Caixa", "operator", access.permissions_of("operator")))
    app._show_tutorial()
    check([step.target for step in app._tutorial.steps if step.target == "Encartes Studio"] == [], "quem não faz encarte não vê a aba do Estúdio")
    app._tutorial.close()
    settle(200)
    app.destroy()
    print("FALHAS:", failures, flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
