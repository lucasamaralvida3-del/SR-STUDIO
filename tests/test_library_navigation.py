from __future__ import annotations

import tkinter as tk
from pathlib import Path

import pytest

from srstudio.app.turbo_posters import SRStudioTurboPosters


def test_official_desktop_library_keeps_all_four_destinations(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    try:
        studio = SRStudioTurboPosters()
    except tk.TclError as error:
        if "display" in str(error).lower():
            pytest.skip("Tk display unavailable")
        raise
    try:
        studio.withdraw()
        for route, tab in (
            ("Banco de Produtos", "Produtos"),
            ("Banco de Imagens", "Imagens"),
            ("Planilhas", "Planilhas"),
            ("Modelos", "Modelos"),
        ):
            studio.navigate(route)
            assert studio._active_nav == "Biblioteca"
            assert studio._library_tab == tab
            assert studio.content.winfo_children()
        assert "Biblioteca" in studio.nav_buttons
        assert "Validação" not in studio.nav_buttons
        assert "Exportação" not in studio.nav_buttons
        # Review and export remain available through the production flow.
        studio.navigate("Validação")
        studio.navigate("Exportação")
    finally:
        studio.destroy()
