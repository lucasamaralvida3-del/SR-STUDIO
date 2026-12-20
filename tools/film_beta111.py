#!/usr/bin/env python3
"""Filma o SR Studio da Beta 1.11 sendo usado de verdade: abertura, login, menus e o Estúdio de Encartes.

Só para o CI do Windows: grava a tela com o ffmpeg (gdigrab) e mexe mouse e teclado de verdade.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from render_studio_shell import bigger_screen
    os.environ.pop("SR_STUDIO_SKIP_LOGIN", None)  # o filme mostra a tela de login de verdade (depois do import, que liga o atalho)
    bigger_screen()
    try:  # tira da frente as janelas do próprio computador de testes
        import ctypes
        ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 6)
        subprocess.run(["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"], timeout=20)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(2)
    import tkinter as tk

    import film_input as hand
    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    from srstudio.app.login_view import LoginScreen
    from srstudio.app.professional import _show_splash
    from srstudio.graphics2.studio_bridge import StudioBridgeLaunchResult

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule

    class Relay:  # o servidor da loja, só para o filme
        def call(self, method, path, data, instance, explain=False):
            time.sleep(.6)
            if path == "login" and data.get("password") == "4321":
                return {"username": "lucas", "display_name": "Lucas", "role": "owner", "permissions": access.permissions_of("owner")}
            raise ValueError("Usuário ou PIN não conferem. Confira e tente de novo.")

    turbo_posters._relay = lambda _cloud: (Relay(), "pc")
    turbo_posters.LoginScreen = lambda *a, **k: LoginScreen(*a, **{**k, "connected": lambda: True})
    studio: dict[str, subprocess.Popen] = {}

    def open_studio(_project, _data_dir):
        studio["process"] = subprocess.Popen([sys.executable, str(ROOT / "tools" / "film_g2.py"), "--output-dir", str(out)], cwd=str(ROOT))
        return StudioBridgeLaunchResult(ok=True, launched=True, message="Estúdio de Encartes aberto.", graphics_api="software", pid=studio["process"].pid)
    turbo_posters.launch_studio_project = open_studio

    raw = out / "gravacao.mp4"
    recorder = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "1", "-i", "desktop",
                                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p", str(raw)], stdin=subprocess.PIPE)
    time.sleep(1.5)
    hand.move(960, 900)
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1920x1032+0+0")

    def pump() -> None:
        try:
            app.update()
        except tk.TclError:
            pass

    def wait(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            pump()
            time.sleep(.01)

    def until(test, seconds: float) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            pump()
            if test():
                return True
            time.sleep(.02)
        return False

    def center(widget) -> tuple[int, int]:
        widget.update_idletasks()
        return widget.winfo_rootx() + widget.winfo_width() // 2, widget.winfo_rooty() + widget.winfo_height() // 2

    def press(widget, before: float = .25, after: float = .6) -> None:
        hand.glide(center(widget), .6, pump)
        wait(before)
        hand.click()
        wait(after)

    try:
        _show_splash(app)  # abertura animada do SR Studio
        if not until(lambda: isinstance(app._sign_in, LoginScreen) and app._sign_in.winfo_ismapped(), 15):
            raise RuntimeError("a tela de login não apareceu")
        screen = app._sign_in
        wait(2.5)  # o lado azul-marinho se mexendo
        press(screen.user_entry)
        hand.type_text("lucas", pump=pump)
        press(screen.pin_entry)
        hand.type_text("4321", .18, pump)
        wait(.6)
        press(screen.show_button, after=1.0)  # mostra o PIN um instante
        press(screen.show_button, after=.4)
        press(screen.button, after=0)
        if not until(lambda: app._sign_in is None and app.state() != "withdrawn", 15):
            raise RuntimeError("não entrou")
        wait(2.5)
        for label in ("Promoções", "Atacado", "Biblioteca", "Central 5.0", "SR IA", "Configurações", "Início"):
            item = app.nav_buttons[label]
            hand.glide(center(item), .7, pump)
            wait(.35)
            hand.click()
            wait(2.6)
        # Passa o mouse pelo menu sem clicar, para ver o destaque.
        for label in ("Promoções", "Atacado", "Biblioteca"):
            hand.glide(center(app.nav_buttons[label]), .35, pump)
            wait(.25)
        press(app.nav_buttons["Encartes Studio"], after=0)
        if not until(lambda: "process" in studio, 20):
            raise RuntimeError("o estúdio não foi chamado")
        if not until(lambda: studio["process"].poll() is not None, 150):
            studio["process"].kill()
        wait(1.5)
        return 0 if studio["process"].returncode == 0 else 1
    finally:
        try:
            recorder.stdin.write(b"q")
            recorder.stdin.flush()
            recorder.wait(60)
        except Exception:  # noqa: BLE001
            recorder.kill()
        try:
            app.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
