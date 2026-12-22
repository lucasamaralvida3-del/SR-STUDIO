"""Beta 1.16: o programa faz menos trabalho repetido, e o resultado continua o mesmo."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

from srstudio.app import ui_theme
from srstudio.diagnostics.cache_care import mark_used, prune_posters
from srstudio.graphics2 import legacy_image_bank_bridge as bank
from srstudio.graphics2 import product_image_library as library

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "srstudio"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    for key in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path / "home"))
    monkeypatch.setenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", str(tmp_path / "bank"))


def _links(root: Path, count: int = 12) -> None:
    root.mkdir(parents=True, exist_ok=True)
    index = {}
    for i in range(count):
        photo = root / f"foto{i}.png"
        Image.new("RGB", (4, 4), (i, i, i)).save(photo)
        index[f"p{i}"] = {"product_id": f"p{i}", "name": f"CAFE MARCA{i} 500G", "image_path": str(photo)}
    (root / "products.json").write_text(json.dumps(index), encoding="utf-8")


def _flyer(tmp_path):
    spec = importlib.util.spec_from_file_location("beta91_116", Path(__file__).with_name("test_flyer_check_beta91.py"))
    beta91 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(beta91)
    return beta91._built(beta91._sheet(tmp_path / "a.xlsx"))


def test_photo_links_only_return_files_that_exist(tmp_path):
    root = tmp_path / "fotos"
    _links(root)
    assert set(library.read_product_links(root=root)) == {f"p{i}" for i in range(12)}
    (root / "foto3.png").unlink()  # apagada por fora: some na hora, mesmo com o índice igual
    assert "p3" not in library.read_product_links(root=root)
    found = library.read_product_links(root=root)
    found["p1"]["image_path"] = "mexido"  # quem recebe pode mexer sem estragar o que está guardado
    assert library.read_product_links(root=root)["p1"]["image_path"].endswith("foto1.png")
    library.remove_product_links(["p1"], root=root)
    assert "p1" not in library.read_product_links(root=root)
    assert library.read_product_links(root=tmp_path / "nada") == {}


def test_link_by_name_is_the_same_with_the_table(tmp_path):
    links = {"1": {"name": "CAFE PILAO 500G", "image_path": "a.png"}, "2": {"name": "CAFE PILAO 500 G", "image_path": "b.png"},
             "3": {"name": "ARROZ TIO 5KG", "image_path": "c.png"}, "4": {"name": "ARROZ TIO 5KG", "image_path": "c.png"},
             "5": {"name": "", "image_path": "d.png"}}
    table = bank.links_by_signature(links)
    for name, expected in (("CAFE PILAO 500G", None), ("ARROZ TIO 5KG", "c.png"), ("FEIJAO 1KG", None), ("", None)):
        for used in (None, table):
            link = bank._link_by_name({"name": name}, links, used)
            assert (link or {}).get("image_path") == expected, name


def test_photos_are_checked_again_only_when_something_changed(tmp_path, monkeypatch):
    from srstudio.graphics2.model import GraphicsDocument
    calls = []
    original = bank.hydrate_legacy_bank
    monkeypatch.setattr(bank, "hydrate_legacy_bank", lambda document, **kw: calls.append(1) or original(document, **kw))
    document = GraphicsDocument()
    document.metadata["products"] = [{"id": "p2", "name": "CAFE MARCA2 500G"}, {"id": "zz", "name": "NADA 1KG"}]
    sync = bank.ProductPhotoSync()
    sync.run(document)
    assert calls == [1] and not document.metadata["products"][0].get("image_path")
    for _ in range(5):
        sync.run(document)
    assert calls == [1]  # cinco cliques, nenhuma volta ao disco
    _links(library.library_root())  # chegou foto nova
    sync.run(document)
    assert len(calls) == 2 and document.metadata["products"][0]["image_path"].endswith("foto2.png")
    sync.run(document)
    assert len(calls) == 2
    document.metadata["products"][0].pop("image_path")  # Ctrl+Z devolveu o produto sem a foto
    document.metadata["products"][0].pop("image")
    sync.run(document)
    assert document.metadata["products"][0]["image_path"].endswith("foto2.png")
    sync._when = time.monotonic() - sync.RECHECK_SECONDS - 1
    count = len(calls)
    sync.run(document)
    assert len(calls) == count + 1  # de tempos em tempos confere de novo


def test_selecting_changes_nothing_but_the_selection(tmp_path):
    """É o que permite mandar para a tela só a seleção, sem refazer o encarte."""
    router = _flyer(tmp_path)

    def without_selection(payload):
        data = json.loads(json.dumps(payload, default=str))
        data["editor"].pop("selection")
        data["editor"].pop("anchor_id")
        for page in data["pages"]:
            for node in page["nodes"].values():
                node.pop("selected", None)
        return data

    before = without_selection(router.payload())
    page = router.session.page
    for node_id in list(page.nodes)[:25]:
        for scope in ("node", "auto"):
            result = router.dispatch({"name": "select", "node_id": node_id, "semantic": scope == "auto", "semantic_scope": scope})
            assert result.ok and not result.changed
    assert without_selection(router.payload()) == before
    result = router.dispatch({"name": "clear_selection"})
    assert result.ok and not result.changed
    assert without_selection(router.payload()) == before


def test_the_screen_gets_only_the_selection():
    host = (SRC / "graphics2" / "qt_host.py").read_text(encoding="utf-8")
    assert "selectionOnly = Signal(str)" in host and 'name not in {"select", "clear_selection"}' in host
    qml = (SRC / "graphics2" / "qml" / "GraphicsEditor.qml").read_text(encoding="utf-8")
    assert "function onSelectionOnly(raw) { window.refreshSelection(raw) }" in qml
    refresh = qml.split("function refreshSelection(raw)")[1].split("function afterSelection")[0]
    assert "page =" not in refresh and "\n        scene =" not in refresh


def test_starting_does_not_load_excel_and_pdf():
    code = ("import sys; import srstudio.posters.core, srstudio.posters.importers, srstudio.posters.staging, srstudio.graphics2;"
            "print([m for m in ('openpyxl', 'pypdf') if m in sys.modules])")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
    assert out.stdout.strip().endswith("[]"), out.stdout + out.stderr


def test_old_posters_leave_the_cache_and_nothing_else(tmp_path):
    cache = tmp_path / "cache"
    old = time.time() - 90 * 86400
    keep, drop = [], []
    for name, age, gone in (("poster-staging/promotion/a.pdf", old, True), ("poster-staging/render-cache/b.png", old, True),
                            ("poster-previews/c.PNG", old, True), ("poster-staging/promotion/novo.pdf", None, False),
                            ("poster-staging/promotion/lista.json", old, False), ("poster-models/x/modelo.png", old, False)):
        path = cache / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * 100)
        if age:
            os.utime(path, (age, age))
        (drop if gone else keep).append(path)
    reused = cache / "poster-staging/promotion/reusado.pdf"
    reused.write_bytes(b"y")
    os.utime(reused, (old, old))
    mark_used(reused)
    assert prune_posters(cache) == (3, 300)
    assert not any(path.exists() for path in drop) and all(path.exists() for path in [*keep, reused])
    assert prune_posters(tmp_path / "nada") == (0, 0)


def test_poster_model_is_read_once_until_the_file_changes(tmp_path, monkeypatch):
    import shutil

    from srstudio.posters import PosterTemplateAnalyzer
    from srstudio.posters.legacy_bridge import legacy_models_root
    source = next(path for path in sorted(legacy_models_root().rglob("*.pptx")))
    model = tmp_path / "modelo.pptx"
    shutil.copy(source, model)
    reads = []
    original = PosterTemplateAnalyzer._inspect
    monkeypatch.setattr(PosterTemplateAnalyzer, "_inspect", lambda self, *a: reads.append(1) or original(self, *a))
    first = PosterTemplateAnalyzer().inspect(model)
    first.metadata["mexido"] = True
    second = PosterTemplateAnalyzer().inspect(model)
    assert reads == [1] and "mexido" not in second.metadata and second.fields == first.fields
    os.utime(model, (1, 1))
    PosterTemplateAnalyzer().inspect(model)
    assert reads == [1, 1]


def test_printing_progress_never_touches_the_window_from_another_thread():
    source = (SRC / "app" / "cartazes_pro.py").read_text(encoding="utf-8")
    body = source.split("def _send_to_printer")[1].split("def _write_pdf_audit")[0]
    assert "self.after(0" not in body and "progress=progress" in body


def test_recovery_tries_older_copies_and_tells_when_it_fails():
    source = (SRC / "app" / "workspace.py").read_text(encoding="utf-8")
    body = source.split("def _offer_recovery")[1].split("def _maintenance_tick")[0]
    assert "for candidate in candidates[:5]" in body and "log_error(" in body and "showwarning(" in body


# -- Modo noturno, com o Tk de verdade ---------------------------------------
@pytest.fixture
def window():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    ui_theme.install_live_theme()
    yield root
    ui_theme.set_live_theme("light", {})
    root.destroy()


def test_new_screen_is_painted_once_and_goes_back_to_light(window):
    import tkinter as tk
    from tkinter import ttk
    styles: dict = {}
    ui_theme.set_live_theme("dark", styles)
    frame = tk.Frame(window, bg="#FFFFFF")
    label = tk.Label(frame, text="Oi", bg="#FFFFFF", fg="#152033")
    entry = ttk.Entry(frame)
    first = ui_theme.apply_widget_theme(window, "dark")
    assert {frame, label, entry} <= set(first)
    assert label.cget("background") == "#111A28" and label.cget("foreground") == "#E8EFFA"
    again = ui_theme.apply_widget_theme(window, "dark")
    assert frame not in again and label not in again  # nada para refazer
    label.configure(bg="#F3F6FA")  # passou o mouse
    assert label.cget("background") == "#101827"
    late = tk.Label(frame, text="Novo", bg="#FFFFFF")
    assert late in ui_theme.apply_widget_theme(window, "dark")
    ui_theme.set_live_theme("light")
    ui_theme.apply_widget_theme(window, "light")
    assert label.cget("background") == "#F3F6FA" and label.cget("foreground") == "#152033" and late.cget("background") == "#FFFFFF"


def test_reopening_a_table_does_not_redraw_the_program(window):
    from tkinter import ttk
    style = ttk.Style(window)
    style.theme_use("clam")
    styles: dict = {}
    ui_theme.set_live_theme("dark", styles)

    def open_screen():
        ttk.Style(window).configure("Teste.Treeview", background="#FFFFFF", foreground="#152033", rowheight=30)
        ttk.Style(window).map("Teste.Treeview", background=[("selected", "#EAEEFF")])

    open_screen()
    assert "Teste.Treeview" in ui_theme.touched_styles()
    ui_theme.apply_ttk_theme(style, "dark", ["Teste.Treeview"], styles)
    assert str(style.lookup("Teste.Treeview", "background")) == "#111A28"
    sent = []
    real = window.tk

    class Spy:
        def __getattr__(self, name):
            return getattr(real, name)

        def call(self, *args):
            sent.append(args)
            return real.call(*args)

    spying = ttk.Style(window)
    spying.tk = Spy()
    spying.configure("Teste.Treeview", background="#FFFFFF", foreground="#152033", rowheight=30)
    spying.map("Teste.Treeview", background=[("selected", "#EAEEFF")])
    assert sent == []  # reabrir a tela com as mesmas cores não manda nada para o Tk
    assert ui_theme.touched_styles() == set()
    assert str(style.lookup("Teste.Treeview", "background")) == "#111A28"
    ui_theme.set_live_theme("light")
    ui_theme.apply_ttk_theme(style, "light", ["Teste.Treeview"], styles)
    assert str(style.lookup("Teste.Treeview", "background")) == "#FFFFFF"
    assert int(style.lookup("Teste.Treeview", "rowheight")) == 30
