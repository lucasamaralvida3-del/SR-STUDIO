#!/usr/bin/env python3
"""Beta 1.13: fotografa o modo noturno de cada tela e o instante logo depois de trocar de menu.

- ``noite-113-tela-NN.png``: a tela já assentada, no modo noturno.
- ``noite-113-troca-NN.png``: o que aparece logo depois do clique no menu, antes de o programa
  ter tempo de "se arrumar". É aqui que a piscada branca aparecia.
- ``aviso-113-*.png``: a boas-vindas, as notificações e o sininho aberto (quando existirem).
"""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

SCREENS = ("Início", "Promoções", "Atacado", "Central 5.0", "Banco de Produtos", "Banco de Imagens", "Planilhas", "Modelos",
           "Validação", "Exportação", "Encartes Studio", "SR IA", "Configurações")


def white_share(image, box=None) -> float:
    """Quanto da imagem é quase branco (0 a 1)."""
    part = image.convert("L") if box is None else image.crop(box).convert("L")
    histogram = part.histogram()
    return sum(histogram[235:]) / max(1, sum(histogram))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    import render_studio_shell
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.attributes("-topmost", True)
    failures: list[str] = []
    report: list[str] = []

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def grab():
        x, y = app.winfo_rootx(), app.winfo_rooty()
        return ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).convert("RGB")

    from srstudio.core.models import Product
    app.project.products.extend(
        Product(code=str(100 + i), original_name=name, price=price)
        for i, (name, price) in enumerate((("ABACATE KG", "6.99"), ("PICANHA BOVINA KG", "59.90"), ("CERVEJA SKOL LATA 350ML", "3.49"),
                                           ("BISCOITO MARCA NOVA 90G", "2.99"), ("REFRIGERANTE SEM FOTO 2L", "7.49"))))
    settle(1500)
    app.set_ui_theme("dark")
    settle(1500)
    side = None
    for number, name in enumerate(SCREENS):
        try:
            app.navigate(name)
            app.update_idletasks()  # o primeiro desenho, antes de qualquer arrumação posterior
            first = grab()
            side = side or app.sidebar.winfo_width()
            first.save(out / f"noite-113-troca-{number:02d}.png")
            settle(2200)
            done = grab()
            done.save(out / f"noite-113-tela-{number:02d}.png")
            box = (side, 0, done.width, done.height)
            report.append(f"{name}: branco na troca {white_share(first, box):.1%}, depois {white_share(done, box):.1%}")
        except Exception:  # noqa: BLE001 - a próxima tela ainda deve ser fotografada
            failures.append(f"{name}\n{traceback.format_exc()}")
    print("\n".join(report), flush=True)
    print("\n".join(failures) or "Todas as telas abriram.", flush=True)
    app.destroy()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
