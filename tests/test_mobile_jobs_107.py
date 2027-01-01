"""Encarte e foto pedidos pelo celular, feitos por este PC."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from test_real_sheet_and_grid import _sheet, isolated_home  # noqa: F401

from srstudio import access
from srstudio.graphics2 import mobile_job, photo_engine
from srstudio.graphics2.photo_desk import PhotoDesk
from srstudio.mobile import flyer_share
from srstudio.mobile import jobs as worker
from srstudio.mobile.cloud import RelayConnection, RelayOffline
from srstudio.mobile.jobs import JobWorker

RELAY = RelayConnection.parse("https://loja.test/functions/v1/sr-relay/" + "0" * 24 + "/" + "a" * 43)
JOB = {"id": "80000000-0000-0000-0000-000000000001", "kind": "flyer", "title": "Terça Verde / SANJU?", "username": "ana", "display_name": "Ana", "approved": False,
       "params": {"campaign_id": "terca-verde", "city": "santa-juliana", "date": "15/12/2026"}, "file": {"name": "Terça.xlsx", "file": "arquivo.xlsx", "size": 4},
       "url": "https://loja.test/storage/v1/object/sign/pedidos/x?token=y"}


@pytest.fixture(autouse=True)
def nobody(monkeypatch):
    monkeypatch.delenv(access.PERSON_ENV, raising=False)


# ---- Montar a partir da planilha ------------------------------------------------------------
def test_whole_flyer_comes_from_the_sheet(tmp_path) -> None:
    document, note = mobile_job.build_flyer(_sheet(tmp_path / "terca.xlsx"), JOB["params"])
    placed = [slot for page in document.pages for slot in page.slots.values() if slot.product_id]
    assert len(placed) == 24 and all(page.metadata.get("campaign_id") == "terca-verde" for page in document.pages)
    assert all(any(slot.product_id for slot in page.slots.values()) for page in document.pages)
    assert document.active_page_id == document.pages[0].id and (not note or "sem foto" in note)


def test_automatic_campaign_and_clear_refusals(tmp_path) -> None:
    document, _note = mobile_job.build_flyer(_sheet(tmp_path / "a.xlsx"), {"campaign_id": "auto"})
    assert document.pages[0].metadata["campaign_id"] == "terca-verde"
    with pytest.raises(ValueError, match="Sem preço na planilha: ABACAXI"):
        mobile_job.build_flyer(_sheet(tmp_path / "b.xlsx", [(1287, "CADA", "ABACAXI", None, None), (1309, "KG", "ALHO", 29.78, 22.74)]), {"campaign_id": "terca-verde"})
    (tmp_path / "c.xlsx").write_bytes(b"nada")
    answer = _run(tmp_path, {"job": JOB, "file": str(tmp_path / "c.xlsx")})
    assert not answer["ok"] and answer["message"]


def _run(tmp_path, request) -> dict:
    source, target = tmp_path / "pedido.json", tmp_path / "resposta.json"
    source.write_text(json.dumps(request), encoding="utf-8")
    assert mobile_job.main([str(source), str(target)]) in (0, 1)
    return json.loads(target.read_text(encoding="utf-8"))


def test_flyer_is_saved_here_and_goes_for_approval(tmp_path, monkeypatch) -> None:
    sent = {}

    def share(document, **options):
        sent.update(options, pages=len(document.pages))
        return options["title"], len(document.pages), "90000000-0000-0000-0000-000000000001"
    monkeypatch.setattr(flyer_share, "share_document", share)
    answer = mobile_job.make_flyer(JOB, _sheet(tmp_path / "terca.xlsx"))
    assert answer["ok"] and answer["flyer_id"].startswith("9") and "página" in answer["message"]
    assert sent["author"] == "ana" and sent["approved"] is False and sent["title"] == "Terça Verde / SANJU?"
    project = Path(answer["project"])
    assert project.is_file() and project.parent == mobile_job.projects_folder() and not set(project.name) & set('/\\:*?"<>|')


def test_phone_shows_what_this_pc_can_build() -> None:
    made = mobile_job.options()
    assert ("quinta-file", "Quinta Filé") in {(row["id"], row["name"]) for row in made["campaigns"]} and {"id": "santa-juliana", "name": "Santa Juliana"} in made["cities"]
    assert len(json.dumps(made)) < 64 * 1024


# ---- Foto ---------------------------------------------------------------------------------------
@pytest.fixture
def photo(tmp_path) -> Path:
    image = Image.effect_noise((640, 480), 14).convert("RGB")
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((200, 90, 430, 400), 30, fill=(200, 30, 30))
    pen.rectangle((240, 180, 390, 300), fill=(250, 240, 220))
    image.save(tmp_path / "celular.jpg", quality=92)
    return tmp_path / "celular.jpg"


def test_phone_photo_becomes_the_product_photo(photo, monkeypatch) -> None:
    from srstudio.graphics2 import studio_gallery
    chosen = []
    monkeypatch.setattr(studio_gallery, "choose_photo", lambda name, path, product_id="": chosen.append((name, Path(path), product_id)))
    answer = mobile_job.keep_photo({"params": {"name": " Café  500 g", "code": "789"}}, photo)
    assert answer["ok"] and chosen[0][0] == "Café 500 g" and chosen[0][2] == "789" and chosen[0][1].is_file()
    if photo_engine.available():
        assert "sem o fundo" in answer["message"]
        with Image.open(chosen[0][1]) as made:
            assert made.mode == "RGBA" and made.width < 400 and made.getpixel((2, 2))[3] < 60
    else:
        assert "inteira" in answer["message"]
    with pytest.raises(ValueError, match="nome"):
        mobile_job.keep_photo({"params": {}}, photo)


def test_photo_that_does_not_separate_stays_whole(photo, tmp_path, monkeypatch) -> None:
    def speck(self):  # o motor achou só um pontinho
        self.select_lasso([(300, 200), (310, 200), (310, 210)])
    monkeypatch.setattr(PhotoDesk, "select_subject", speck)
    made, said = mobile_job.cut_out(photo, tmp_path / "fotos")
    with Image.open(made) as image:
        assert "inteira" in said and image.size == (640, 480)


def test_table_and_its_shadow_leave_the_cut(tmp_path) -> None:
    """Produto sobre a mesa: a seleção pega a sombra junto; ela sai, e o rótulo da cor da mesa fica."""
    table = Image.new("RGB", (600, 800), (150, 130, 100))
    pen = ImageDraw.Draw(table)
    pen.ellipse((120, 560, 480, 700), fill=(90, 78, 60))  # sombra: a mesma cor, mais escura
    pen.rectangle((200, 200, 400, 620), fill=(30, 90, 200))
    pen.rectangle((260, 380, 340, 440), fill=(150, 130, 100))  # rótulo da cor da mesa
    mask = Image.new("L", table.size)
    ImageDraw.Draw(mask).rectangle((120, 200, 480, 700), fill=255)
    kept = mobile_job.table_and_shadow(table, mask)
    assert kept.getbbox()[0] >= 190 and kept.getbbox()[2] <= 410 and kept.getbbox()[3] <= 640
    assert kept.getpixel((300, 410)) == 255 and kept.getpixel((150, 680)) == 0
    assert mobile_job.table_and_shadow(Image.new("RGB", (60, 60), (150, 130, 100)), Image.new("L", (60, 60), 255)) is None


# ---- A fila -------------------------------------------------------------------------------------------
class Shop:
    """A loja respondendo ao PC."""

    def __init__(self, jobs=(), *, old=False) -> None:
        self.jobs, self.calls, self.old = list(jobs), [], old

    def call(self, method, path, data, instance, *, explain=False):
        self.calls.append((path, data))
        if self.old:
            raise ValueError("A fila recusou os dados ou usa uma versão incompatível.")
        if path == "jobs":
            return {"job": self.jobs.pop(0) if self.jobs else None}
        return {"status": "ok"}


def _wait(worker_, seconds=10):
    limit = time.time() + seconds
    while worker_.busy and time.time() < limit:
        time.sleep(.01)
    assert not worker_.busy


def test_worker_does_one_job_at_a_time_and_answers(monkeypatch) -> None:
    import threading
    gate, seen = threading.Event(), []
    monkeypatch.setattr(worker, "fetch", lambda relay, url, size, target: target.write_bytes(b"abcd"))

    def host(request, folder):
        seen.append((request["job"]["id"], Path(request["file"]).read_bytes()))
        gate.wait(5)
        return {"ok": True, "message": "3 páginas.", "flyer_id": "9"}
    shop, made = Shop([JOB, JOB]), JobWorker(host=host, options=lambda: {"campaigns": []})
    made.poll(shop, "pc")
    made.poll(shop, "pc")  # ocupado: só avisa que continua ligado
    assert [path for path, _data in shop.calls] == ["jobs", "jobs/alive"] and shop.calls[0][1] == {"fresh": True, "options": {"campaigns": []}}
    assert "Ana" in made.state
    gate.set()
    _wait(made)
    assert seen == [(JOB["id"], b"abcd")] and shop.calls[-1] == ("jobs/update", {"id": JOB["id"], "status": "done", "message": "3 páginas.", "flyer_id": "9"})
    assert made.finished.popleft()[1]["ok"] and not made.state
    made.poll(shop, "pc")
    _wait(made)
    assert [data for path, data in shop.calls if path == "jobs"][1] == {}


def test_worker_explains_failures_and_leaves_offline_jobs_in_the_queue(monkeypatch) -> None:
    def refuse(*_args):
        raise ValueError("O arquivo do pedido é grande demais.")

    def offline(*_args):
        raise RelayOffline("x")
    shop, made = Shop([JOB, JOB]), JobWorker(host=lambda *_: {"ok": True})
    monkeypatch.setattr(worker, "fetch", refuse)
    made.poll(shop, "pc")
    _wait(made)
    assert shop.calls[-1][1]["status"] == "failed" and "grande demais" in shop.calls[-1][1]["message"]
    monkeypatch.setattr(worker, "fetch", offline)
    made.poll(shop, "pc")
    _wait(made)
    assert shop.calls[-1][0] == "jobs"


def test_old_server_is_asked_only_once() -> None:
    shop, made = Shop(old=True), JobWorker(host=lambda *_: {"ok": True})
    for _ in range(3):
        made.poll(shop, "pc")
    assert len(shop.calls) == 1 and not made.busy


def test_files_only_come_from_the_shop(tmp_path, monkeypatch) -> None:
    for url, size in (("https://outro.test/x", 4), ("http://loja.test/x", 4), ("https://loja.test/x", 0), ("https://loja.test/x", 99_000_000)):
        with pytest.raises(ValueError):
            worker.fetch(RELAY, url, size, tmp_path / "x")

    class Opener:
        def open(self, request, timeout):
            import io
            return io.BytesIO(b"abc")
    monkeypatch.setattr(worker, "build_opener", lambda *_: Opener())
    with pytest.raises(RelayOffline, match="incompleto"):
        worker.fetch(RELAY, "https://loja.test/x", 4, tmp_path / "x")
    worker.fetch(RELAY, "https://loja.test/x", 3, tmp_path / "x")
    assert (tmp_path / "x").read_bytes() == b"abc"


def test_host_process_answers_through_files(tmp_path) -> None:
    script = tmp_path / "host.py"
    script.write_text("import json, sys\nassert sys.argv[1] == '--mobile-job'\nr = json.load(open(sys.argv[2], encoding='utf-8'))\n"
                      "json.dump({'ok': True, 'message': r['job']['title']}, open(sys.argv[3], 'w', encoding='utf-8'))\n", encoding="utf-8")
    assert worker.run_host({"job": JOB, "file": "x"}, tmp_path, command=[sys.executable, str(script)]) == {"ok": True, "message": JOB["title"]}
    script.write_text("raise SystemExit(3)", encoding="utf-8")
    (tmp_path / "resposta.json").unlink()
    assert "fechou antes" in worker.run_host({"job": JOB}, tmp_path, command=[sys.executable, str(script)])["message"]
    script.write_text("import time\ntime.sleep(30)", encoding="utf-8")
    with pytest.raises(ValueError, match="demorou"):
        worker.run_host({"job": JOB}, tmp_path, command=[sys.executable, str(script)], timeout=.6)


def test_real_host_builds_the_job(tmp_path) -> None:
    """O mesmo caminho do programa instalado: outro processo, planilha de verdade e a resposta no arquivo."""
    pytest.importorskip("PySide6")
    sheet = _sheet(tmp_path / "terca.xlsx")
    answer = worker.run_host({"job": JOB, "file": str(sheet)}, tmp_path, command=[sys.executable, "-m", "srstudio.graphics2.entrypoint"], timeout=240)
    # Sem conexão com a loja neste teste: monta, guarda o projeto e explica por que não mandou.
    assert not answer["ok"] and "conectado" in answer["message"], answer
    assert list(mobile_job.projects_folder().glob("*.srscene"))
