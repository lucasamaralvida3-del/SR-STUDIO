"""Beta 1.31: versões antigas saem do disco, recorte em grupo, ajustes que não se perdem."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pytest
from PIL import Image
from test_fundo_automatico_130 import BOX, draw, fake_mask, photo, recognizer  # noqa: F401
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import product_cutout
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.cutout_queue import CutoutQueue, Task
from srstudio.graphics2.product_cutout import cut_photo
from srstudio.settings.store import SettingsStore, StudioSettings
from srstudio.updater.old_versions import copies_size, leftovers, prune_versions

DAY = 86400


# ---- Versões antigas do programa ------------------------------------------------------------------------
def _home(tmp_path: Path) -> Path:
    home, now = tmp_path / "SRStudio", time.time()

    def folder(name: str, age_days: float, size: int = 1000) -> Path:
        path = home / name
        (path / "SRStudio5").mkdir(parents=True)
        (path / "SRStudio5" / "SR Studio 5.exe").write_bytes(b"x" * size)
        os.utime(path, (now - age_days * DAY, now - age_days * DAY))
        return path
    for name, age in (("Backups/bundle_20261223_162500", 1), ("Backups/bundle_20261220_090000", 4), ("Backups/20261101_080000", 50),
                      ("Backups/minhas fotos", 90), ("Staging/bundle_20261210_101010", 13), ("Staging/delta_" + "a" * 32, 3), ("App", 1), ("Data", 400),
                      ("ProductImages", 400)):
        folder(name, age)
    (home / "Backups" / "leia.txt").write_text("nota")
    return home


def test_only_the_newest_copy_of_the_program_stays(tmp_path) -> None:
    home = _home(tmp_path)
    (home / "Backups" / "20261101_080000" / "SRStudio5" / "SR Studio 5.exe").chmod(0o400)  # só de leitura segura a pasta no Windows
    assert copies_size(home) == 5000
    assert prune_versions(home) == (4, 4000)
    assert sorted(path.name for path in (home / "Backups").iterdir()) == ["bundle_20261223_162500", "leia.txt", "minhas fotos"]
    assert not list((home / "Staging").iterdir())
    for name in ("App", "Data", "ProductImages"):
        assert (home / name / "SRStudio5" / "SR Studio 5.exe").is_file()
    assert prune_versions(home) == (0, 0)


def test_last_copy_leaves_after_a_week_or_when_asked(tmp_path) -> None:
    home = _home(tmp_path)
    prune_versions(home)
    assert not leftovers(home) and leftovers(home, now=time.time() + 7 * DAY)
    assert prune_versions(home, everything=True) == (1, 1000) and (home / "Backups" / "minhas fotos").is_dir()


def test_update_in_progress_is_not_touched(tmp_path) -> None:
    home = tmp_path / "SRStudio"
    for name in ("Backups/bundle_20261223_220000", "Backups/bundle_20261223_220100", "Staging/bundle_20261223_220100"):
        (home / name).mkdir(parents=True)
    assert not leftovers(home) and not leftovers(home, everything=True)
    assert prune_versions(tmp_path / "nada") == (0, 0) and copies_size(tmp_path / "nada") == 0


@pytest.mark.skipif(os.name == "nt", reason="atalho de pasta pede permissão no Windows")
def test_shortcut_to_another_folder_is_never_followed(tmp_path) -> None:
    home, outside = tmp_path / "SRStudio", tmp_path / "importante"
    outside.mkdir()
    (outside / "encarte.srscene").write_text("x")
    (home / "Backups").mkdir(parents=True)
    (home / "Backups" / "bundle_20250101_000000").symlink_to(outside, target_is_directory=True)
    assert prune_versions(home, everything=True, now=time.time() + 90 * DAY) == (0, 0) and (outside / "encarte.srscene").is_file()


def test_screen_shows_and_cleans_the_old_versions() -> None:
    app = Path(product_cutout.__file__).parents[1] / "app"
    assert "Versões antigas do programa" in (app / "settings_view.py").read_text(encoding="utf-8")
    assert "prune_versions" in (app / "turbo_posters.py").read_text(encoding="utf-8")


# ---- Ajustes ----------------------------------------------------------------------------------------------
def test_strange_value_does_not_erase_the_other_settings(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "dark", "autosave_every": "abc", "auto_cutout": False, "ajuste_novo": 7}), encoding="utf-8")
    store = SettingsStore(path)
    found = store.load()
    assert (found.theme, found.autosave_every, found.auto_cutout) == ("dark", StudioSettings().autosave_every, False)
    store.update(theme="light")
    assert json.loads(path.read_text(encoding="utf-8"))["ajuste_novo"] == 7  # de uma versão mais nova
    assert [item.name for item in tmp_path.iterdir()] == ["settings.json"]


def test_cut_file_is_kept_aside(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"theme": "da', encoding="utf-8")
    assert SettingsStore(path).load() == StudioSettings()
    assert (tmp_path / "settings.danificado.json").read_text(encoding="utf-8") == '{"theme": "da'


def test_two_programs_saving_together(tmp_path) -> None:
    path, errors = tmp_path / "settings.json", []

    def save(key: str, values) -> None:
        try:
            for value in values:
                SettingsStore(path).update(**{key: value})
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    threads = [threading.Thread(target=save, args=("autosave_every", range(20, 60))), threading.Thread(target=save, args=("theme", ["dark", "light"] * 20))]
    for item in threads:
        item.start()
    for item in threads:
        item.join()
    assert not errors and json.loads(path.read_text(encoding="utf-8"))["history_limit"] == 300


# ---- Recorte automático -----------------------------------------------------------------------------------------
def test_sheet_photos_are_one_step_of_undo(tmp_path, recognizer) -> None:  # noqa: F811
    session = _flyer(4)
    router = GraphicsCommandRouter(session)
    nodes = [slot.node_by_role["image"] for slot in session.page.slots.values() if slot.node_by_role.get("image")][:3]
    photos = [draw(tmp_path / f"{n}.jpg", (60 * n + 30, 90, 120)) for n in range(3)]
    for node, source in zip(nodes, photos, strict=True):
        router.dispatch({"name": "replace_image", "node_id": node, "source": str(source)})
    steps = len(session.history._undo)
    cuts = [str(cut_photo(source, trim=True).path) for source in photos]
    router.dispatch({"name": "apply_cutout", "pairs": [[str(photos[0]), cuts[0]], [str(photos[1]), cuts[1]]]})
    router.dispatch({"name": "apply_cutout", "pairs": [[str(photos[2]), cuts[2]]]})
    assert [session.page.node(node).metadata["bound_image_source"] for node in nodes] == cuts
    assert len(session.history._undo) == steps + 1
    router.dispatch({"name": "undo"})
    assert [session.page.node(node).metadata["bound_image_source"] for node in nodes] == [str(source) for source in photos]


def test_queue_counts_only_the_sheet_photos(tmp_path, recognizer, monkeypatch) -> None:  # noqa: F811
    """O último grupo só entra no encarte quando faltam zero: uma foto solta na fila não pode segurar as da planilha."""
    gate, done, finished = threading.Event(), [], threading.Event()
    original = product_cutout.locate
    monkeypatch.setattr(product_cutout, "locate", lambda image: gate.wait(10) and original(image))
    queue = CutoutQueue(lambda answer: (done.append(answer), len(done) == 2 and finished.set()), idle=.05)
    queue.add(Task(str(draw(tmp_path / "planilha.jpg"))))
    time.sleep(.1)
    queue.add(Task(str(draw(tmp_path / "solta.jpg", (30, 120, 60))), "peca"))
    gate.set()
    assert finished.wait(20) and [item["left"] for item in done] == [0, 0] and not done[0]["node_id"]


def test_library_photo_does_not_leave_a_second_copy(photo, recognizer) -> None:  # noqa: F811
    made = cut_photo(photo, trim=True)
    assert [item for item in made.path.parent.glob("*.png")] == [made.path]
    with Image.open(made.path) as image:
        assert image.getpixel((0, 0)) == (0, 0, 0, 0)  # o fundo escondido não fica no arquivo
        assert image.width < BOX[2] - BOX[0] + 20


def test_memory_returns_by_itself(monkeypatch) -> None:
    monkeypatch.setattr(product_cutout, "_IDLE", .05)
    product_cutout._SESSIONS["prova"] = type("Session", (), {
        "get_inputs": lambda self: [type("Name", (), {"name": "x"})], "get_outputs": lambda self: [type("Name", (), {"name": "y"})],
        "run": lambda self, _names, _values: ["feito"]})()
    assert product_cutout._infer(product_cutout.Model("prova", 1, (0, 0, 0), (1, 1, 1)), None) == "feito"
    for _ in range(100):
        if not product_cutout._SESSIONS:
            break
        time.sleep(.02)
    assert not product_cutout._SESSIONS


# ---- Achados do teste com ações aleatórias ---------------------------------------------------------------------------
def test_swap_with_an_empty_place_explains_instead_of_failing() -> None:
    session = _flyer(3)
    router = GraphicsCommandRouter(session)
    router.dispatch({"name": "add_item_slot"})
    empty = next(slot for slot in session.page.slots.values() if not slot.product_id)
    full = next(slot for slot in session.page.slots.values() if slot.product_id)
    result = router.dispatch({"name": "swap_offers", "slot_id": full.id, "other_slot_id": empty.id})
    assert not result.ok and "vazio" in result.message


def test_redo_remembers_who_leads_the_page() -> None:
    session = _flyer(5)
    router = GraphicsCommandRouter(session)
    from srstudio.graphics2.page_lead import lead_slots
    other = next(slot for slot in session.page.slots.values() if slot.product_id and slot not in lead_slots(session.page))
    chosen = other.product_id
    assert router.dispatch({"name": "set_page_lead", "slot_id": other.id}).changed
    router.dispatch({"name": "undo"})
    assert session.page.metadata.get("lead_product") != chosen
    router.dispatch({"name": "redo"})
    assert session.page.metadata["lead_product"] == chosen


def test_product_kept_in_one_place_updates_the_screen() -> None:
    session = _flyer(3)
    router = GraphicsCommandRouter(session)
    slots = [slot for slot in session.page.slots.values() if slot.product_id]
    router.dispatch({"name": "bind_product", "slot_id": slots[1].id, "product_id": slots[0].product_id})
    session.page.slots[slots[1].id].locked = False
    before = session.document.to_dict()
    result = router.dispatch({"name": "move_product", "slot_id": slots[0].id, "product_id": slots[0].product_id})
    assert result.changed == (session.document.to_dict() != before)
