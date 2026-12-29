"""Beta 1.10: menu lateral novo, abertura animada e tela de atualização."""
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path

import pytest

from srstudio.app import shell_look as shell
from srstudio.app.brand import brand_dir
from srstudio.app.design import NAV_SECTIONS
from srstudio.app.professional import PRIMARY_WORKFLOWS

ROOT = Path(__file__).resolve().parents[1]
BETA_FORM = ROOT / "installer" / "beta" / "SRStudioBetaResilient.cs"


def _labels() -> list[str]:
    return [*PRIMARY_WORKFLOWS, *(label for _section, items in NAV_SECTIONS for label in items)]


def test_menu_keeps_every_destination_and_each_area_has_its_own_color():
    labels = _labels()
    assert labels[:2] == ["Promoções", "Atacado"]
    assert {"Início", "Encartes Studio", "Biblioteca", "Central 5.0", "Configurações"} <= set(labels)
    tones = [shell.tone_of(label) for label in labels]
    assert len(set(tones)) == len(tones), "duas áreas com a mesma cor deixam o menu confuso"
    for label in labels:
        assert (brand_dir() / "icones" / f"{shell.ICONS[label]}.png").is_file(), label
    assert shell.shown_name("Encartes Studio") == "Estúdio de Encartes"
    assert shell.SUBTITLES == {"Promoções": "Cartaz de oferta", "Atacado": "Varejo + atacado"}


def test_store_name_uses_the_theme_color_and_logo_is_the_blue_square():
    assert shell.BRAND == "#6B86FF"
    logo = shell.logo_square(46)
    assert logo.size == (46, 46)
    assert logo.getpixel((23, 23))[:3] == (0x2C, 0x4B, 0xFA)
    assert logo.getpixel((0, 0))[3] < 200, "os cantos da logo são levemente arredondados"
    assert logo.getpixel((3, 23))[3] == 255


def test_tiles_are_full_color_with_white_icon():
    tile = shell.solid_tile("Promoções", shell.tone_of("Promoções"), 36)
    assert tile is not None and tile.size == (36, 36)
    assert tile.getpixel((4, 18))[:3] == (0xE5, 0x32, 0x2D)
    colors = {tile.getpixel((x, y))[:3] for x in range(8, 28) for y in range(8, 28)}
    assert any(min(color) > 230 for color in colors), "o ícone é branco"


def test_title_uses_the_program_font():
    image = shell.title_image("SR STUDIO", 40)
    assert image is not None
    assert image.height < 50 and 120 < image.width < 190


def test_opening_tiles_fall_gather_and_the_logo_moves_left():
    start = shell.opening_frame(0)
    assert not any(tile["visible"] for tile in start["tiles"][1:])
    falling = shell.opening_frame(520)
    xs = [tile["x"] for tile in falling["tiles"]]
    assert xs == sorted(xs) and xs[-1] - xs[0] == pytest.approx(6 * 82)
    assert all(tile["visible"] for tile in falling["tiles"])
    gathered = shell.opening_frame(1040)
    assert max(t["x"] for t in gathered["tiles"]) - min(t["x"] for t in gathered["tiles"]) < 5
    assert shell.opening_frame(900)["logo"]["scale"] == 0
    assert shell.opening_frame(1100)["logo"]["scale"] > 0
    end = shell.opening_frame(shell.OPENING_MS)
    assert end["done"] and end["reveal"] == 1 and end["subtitle"] == 1 and end["bar"] == 1
    assert end["logo"]["x"] == pytest.approx(440 - 178)
    assert not any(tile["visible"] for tile in end["tiles"])
    assert shell.OPENING_MS <= 2500, "a abertura não pode atrasar o trabalho"


def test_bar_fills_with_the_seven_colors_in_order():
    assert shell.bar_segments(0, 350) == []
    half = shell.bar_segments(.5, 350)
    assert [color for *_x, color in half] == [color for _icon, color in shell.OPENING_TILES[:4]]
    full = shell.bar_segments(1, 350)
    assert len(full) == 7 and full[-1][1] == pytest.approx(350)


def test_update_screen_shows_real_progress_and_a_clear_failure():
    source = BETA_FORM.read_text(encoding="utf-8-sig")
    for text in ("Atualizando para", "Versão nova encontrada", "Baixando a atualização", "Instalando e abrindo o SR Studio",
                 "O QUE TEM DE NOVO", "Não desligue o computador", "A ATUALIZAÇÃO NÃO TERMINOU", "Tentar de novo",
                 "Copiar o registro", "Abrir a pasta", "Supermercado Rodrigues", "Canal Beta"):
        assert text in source, text
    for color in ("#0B1C3F", "#2C4BFA", "#6B86FF", "#E5322D", "#7C3AED", "#F97316", "#16A34A", "#0EA5A4", "#DB2777"):
        assert color in source
    # O andamento vem do arquivo que o Launcher baixa, comparado com o tamanho do manifesto.
    assert "CurrentDownload" in source and '"delta.zip"' in source and '"desktop_core.zip"' in source
    assert 'Number(BetaBootstrap.Child(manifest, "bundle"), "size")' in source
    # O que já funcionava continua: Bootstrap, canal Beta e Launcher oficiais.
    for call in ("BetaBootstrap.EnsureBootstrap()", "BetaBootstrap.SetBetaChannel()", "BetaBootstrap.RunBootstrap()"):
        assert call in source
    assert "--render" in source and '"SRAnton.ttf"' in source
    form = source[source.index("class BetaForm"):]
    assert "MessageBox.Show(ex.Message" not in form, "o erro aparece na própria tela, não numa caixinha do Windows"


def test_friendly_version_rule_matches_the_python_side():
    source = BETA_FORM.read_text(encoding="utf-8-sig")
    assert re.search(r'"Beta 1\." \+ \(n - 100\)\.ToString\("00"\)', source)
    assert 'if (n == 200) return "Beta 2.0";' in source and 'if (n > 200) return "Beta 2."' in source


def test_sidebar_is_navy_and_opens_the_same_areas(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    try:
        studio = SRStudioTurboPosters()
    except tk.TclError as error:
        if "display" in str(error).lower():
            pytest.skip("Tk display unavailable")
        raise
    try:
        studio.withdraw()
        assert studio.sidebar.cget("bg").upper() == shell.NAVY
        assert list(studio.nav_buttons) == _labels()
        studio.navigate("Biblioteca")
        assert studio.nav_buttons["Biblioteca"].cget("bg").upper() == shell.NAVY_ACTIVE
        assert studio.nav_buttons["Início"].cget("bg").upper() == shell.NAVY
        texts = []

        def collect(widget):
            if isinstance(widget, tk.Label):
                texts.append(str(widget.cget("text")))
            for child in widget.winfo_children():
                collect(child)

        collect(studio.sidebar)
        assert "Estúdio de Encartes" in texts and "Supermercado Rodrigues" in texts
        assert "Cartaz de oferta" in texts
        studio.set_ui_theme("dark")
        studio.navigate("Início")
        assert studio.sidebar.cget("bg").upper() == shell.NAVY, "no tema escuro o menu continua azul-marinho"
        assert studio.nav_buttons["Biblioteca"].cget("highlightbackground").upper() == shell.NAVY, "sem bordas claras no tema escuro"
        assert studio.nav_buttons["Início"].cget("bg").upper() == shell.NAVY_ACTIVE
        studio.set_ui_theme("light")
    finally:
        studio.destroy()
