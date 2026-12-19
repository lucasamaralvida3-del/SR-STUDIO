"""Beta 1.11: abertura do Estúdio de Encartes, que fica até a janela do estúdio aparecer."""
from __future__ import annotations

import tkinter as tk

import pytest

from srstudio.app import shell_look as shell


def test_tiles_spin_together_and_the_orange_square_takes_over():
    start = shell.studio_frame(0)
    assert start["hero"] == 0 and all(tile["scale"] < .2 for tile in start["tiles"])
    turning = shell.studio_frame(800)
    spread = max(t["x"] for t in turning["tiles"]) - min(t["x"] for t in turning["tiles"])
    assert spread > 150 and all(tile["scale"] > .9 for tile in turning["tiles"])
    joined = shell.studio_frame(1600)
    assert all(tile["scale"] == 0 for tile in joined["tiles"]) and joined["hero"] > 0
    named = shell.studio_frame(2400)
    assert named["name"] == 1 and 0 < named["ring"] <= 1 and named["page"] == 0


def test_it_breathes_while_the_studio_loads_and_opens_the_window_at_the_end():
    waits = [shell.studio_frame(ms) for ms in range(2600, 6000, 90)]
    assert all(frame["waiting"] and frame["page"] == 0 for frame in waits)
    assert max(f["hero"] for f in waits) > 1.03 and min(f["hero"] for f in waits) < .97, "o laranja respira"
    end = shell.studio_frame(6000, outro=1.0)
    assert end["page"] == 1 and end["name"] == 0 and end["hero_y"] == pytest.approx(200 - 118) and not end["waiting"]


def test_opening_waits_for_the_studio_window(monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    root.withdraw()
    now = {"t": 0.0}
    ready = {"yes": False}
    finished = []
    try:
        opening = shell.StudioOpening(root, finish=lambda: finished.append(1))
        opening._clock = lambda: now["t"]
        opening._start = 0.0
        opening._ready = lambda: ready["yes"]
        for second in (0.5, 1.6, 2.6, 5.0, 9.0):
            now["t"] = second
            opening._tick()
        assert not opening.closed and opening._outro_start is None, "sem o estúdio na tela, a abertura continua"
        ready["yes"] = True
        now["t"] = 9.1
        opening._tick()
        assert opening._outro_start == pytest.approx(9.1)
        now["t"] = 9.1 + 1.5 * shell.STUDIO_OUTRO_MS / 1000
        opening._tick()
        assert opening.closed and finished == [1]
        late = shell.StudioOpening(root)
        late._clock = lambda: now["t"]
        late._start = now["t"] - shell.STUDIO_LONGEST_MS / 1000 - 1
        late._ready = lambda: False
        late._tick()
        assert late._outro_start is not None, "se a janela não for vista, a abertura sai sozinha"
        late.close()
    finally:
        root.destroy()
