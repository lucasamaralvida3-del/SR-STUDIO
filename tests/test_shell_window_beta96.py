"""Beta 96: o SR Studio continua respondendo enquanto trabalha."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

import pytest

from srstudio.core.models import Product
from srstudio.graphics2 import studio_gallery
from srstudio.images.library import ImageLibrary


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    for name in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.delenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", raising=False)
    return tmp_path


# --- cartazes de atacado -----------------------------------------------------
def test_wholesale_pdf_respects_copies_and_remembers_the_file() -> None:
    import inspect

    from srstudio.app import cartazes_pro
    source = inspect.getsource(cartazes_pro._CartazesProViewMixin._generate_pdf)
    assert "range(copies(product))" in source
    assert "self._remember_wholesale_pdf(products, output)" in source


# --- janela ------------------------------------------------------------------
@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"sem janela: {error}")
    yield window
    window.destroy()


def _run_until(window, ready, seconds: float = 20) -> None:
    limit = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < limit, "a tela não respondeu a tempo"
        window.update()
        time.sleep(.01)


def test_background_result_arrives_on_the_window_thread(root) -> None:
    from srstudio.app.background import run_background
    seen: list[tuple] = []
    main = threading.get_ident()
    run_background(root, lambda progress: progress("meio") or threading.get_ident(),
                   lambda worker: seen.append(("fim", worker != main, threading.get_ident() == main)),
                   progress=lambda value: seen.append((value, threading.get_ident() == main)))
    run_background(root, lambda: 1 / 0, lambda _value: seen.append("errado"), lambda error: seen.append(type(error).__name__))
    closed = tk.Frame(root)
    run_background(closed, lambda: time.sleep(.1), lambda _value: seen.append("tela fechada"))
    closed.destroy()
    _run_until(root, lambda: len(seen) >= 3 and not root._sr_mailbox.polling)
    assert ("meio", True) in seen and ("fim", True, True) in seen and "ZeroDivisionError" in seen
    assert "tela fechada" not in seen and "errado" not in seen


def test_gallery_screen_pages_searches_and_changes_a_photo(root, home) -> None:
    from srstudio.app.studio_gallery_view import PAGE, StudioGalleryView
    root.geometry("1200x800")
    products = [Product(code="8", original_name="PRODUTO QUE NAO EXISTE 3KG")]
    view = StudioGalleryView(root, ImageLibrary(home / "images"), lambda: products)
    _run_until(root, lambda: len(view.results) > 1000)
    _run_until(root, lambda: sum(item.path in view._photos for item in view._page_items()) == PAGE)
    view._turn_page(1)
    assert view.page == 1 and view.back.instate(["!disabled"])
    view._search_for("picanha")
    assert 0 < len(view.results) < 100 and view.page == 0
    view._show_group("missing")
    view._search_for("")
    assert [item.name for item in view.results] == ["PRODUTO QUE NAO EXISTE 3KG"]
    view._choose_for(view.results[0])
    view._search_for("abacate")
    view._pick(0)
    view._use_for_target()
    _run_until(root, lambda: view.gallery.count("missing") == 0)
    assert studio_gallery.photo_for(products[0])


def test_double_click_does_not_open_two_studios(root, monkeypatch) -> None:
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    started, results, toasts = [], [], []
    gate = threading.Event()
    fake = SimpleNamespace(_g2_opening=False, toast=SimpleNamespace(show=lambda *args: toasts.append(args[0])), configure=lambda **_k: None,
                           _root=root._root, winfo_exists=root.winfo_exists,
                           _show_graphics2_launch_result=lambda result, retry: results.append(result))

    def launch():
        started.append(1)
        gate.wait(5)
        return "ok"
    SRStudioTurboPosters._open_graphics2(fake, launch, retry=None)
    SRStudioTurboPosters._open_graphics2(fake, launch, retry=None)
    gate.set()
    _run_until(root, lambda: bool(results))
    assert started == [1] and results == ["ok"] and "já está abrindo" in toasts[1]
    assert fake._g2_opening is False
