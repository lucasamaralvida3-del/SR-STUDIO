#!/usr/bin/env python3
"""Beta 2.03: mandar para o Clube SR, com um site de mentira."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--size", default="1366x768")
    parser.add_argument("--theme", default="")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from clube_de_mentira import PASSWORD, FakeClub, picture
    from PIL import ImageGrab
    from render_beta200 import _find
    from test_clube_enviar_203 import MILK, SKIM, FakeCiss, poster

    from srstudio.app import cartazes_productivity, club_send_view, manual_poster_view, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.products import club

    site = FakeClub()
    club.SITE = site.url
    site.add(149075, name="IOGURTE MORANGO 850G", codes=f"{MILK};{SKIM};" + ";".join(str(7891000000100 + index) for index in range(20)), image=picture("#C94F7C"),
             start="2020-01-01T05:30", end="2099-01-02T15:30")
    professional_posters.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    app = SRStudioTurboPosters()
    width, height = (int(part) for part in args.size.split("x"))
    app.geometry(f"{args.size}+0+0")
    suffix = f"-{args.theme}" if args.theme else ""
    if args.theme:
        app.set_ui_theme(args.theme)

    def wait(ready=lambda: False, seconds: float = 1.4) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            app.update()
            time.sleep(.02)

    def shot(name: str) -> None:
        wait()
        ImageGrab.grab(bbox=(0, 0, width, height)).save(out / f"{name}{suffix}.png")

    app.club.login("loja@exemplo.com", PASSWORD)
    app.open_manual_poster(poster(near_expiry=False))
    shot("203-clube-1-desmarcado")
    view = _find(app, manual_poster_view.ManualPosterView)
    view.near_expiry.set(True)
    view.ciss = FakeCiss()
    shot("203-clube-2-marcado")
    club_send_view.bank_photo = lambda *_args: club_send_view.Photo(club_send_view.club_send.square(picture("#4F7CC9")), "Do SR Studio")
    view.to_club()
    window = _find(view, club_send_view.ClubSendWindow)
    wait(lambda: window.found is not None and not window.busy, 10)
    shot("203-clube-3-conferir")
    window.send()
    wait(lambda: window.result is not None, 10)
    shot("203-clube-4-pronto")
    app.destroy()
    site.close()
    print("ok", len(list(out.glob("203-*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
