"""Beta 1.32: o preço impresso é sempre o da planilha, igual no cartaz e no encarte."""
from __future__ import annotations

import os
import sys
import time
from decimal import Decimal
from pathlib import Path

import pytest
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.core.models import Product, to_decimal
from srstudio.core.money import cents, reais, typed_price
from srstudio.diagnostics.day_panel import _reais
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.operations import _price_parts
from srstudio.importers.columns import price_problem
from srstudio.posters.core import PosterKind
from srstudio.posters.editing import PosterProductEditor
from srstudio.posters.importers import WholesaleReportImporter
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.posters.manual import money
from srstudio.pricing.engine import PriceEngine


# ---- Ler ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "value"), [
    ("9 99", None), ("9.99.9", None), ("9,9,9", None), ("1 299,90", "1299.90"), ("1.234.567,80", "1234567.80"), ("1.234.567", "1234567"),
    ("R$ 1.299", "1299"), ("R$1.299,00", "1299.00"), ("R$ 9.99", "9.99"), ("R$ 9 ,99", "9.99"), ("9,99", "9.99"), ("1,299.90", "1299.90"), ("-3", "-3"),
])
def test_written_price_is_never_multiplied(text, value) -> None:
    assert to_decimal(text) == (None if value is None else Decimal(value))


def test_calculated_number_keeps_its_decimal_point() -> None:
    assert to_decimal(2.885) == Decimal("2.885") and to_decimal("2.885") == Decimal("2.885") and price_problem(2.885) == ""
    assert "R$ 1299,00 ou R$ 1,30" in price_problem("1.299") and not price_problem("1.299,00") and not price_problem("R$ 1.299")


def test_typed_thousand_is_a_thousand() -> None:
    assert typed_price("1.299") == "1299" and typed_price("9.99") == "9.99" and typed_price(" R$ 12,5 ") == "R$ 12,5"
    assert money("1.299") == Decimal("1299") and money("1.299,90") == Decimal("1299.90") and money("5,99") == Decimal("5.99")
    product = Product(original_name="TV", price=Decimal("10"))
    assert PosterProductEditor().apply(product, PosterKind.PROMOTION, "price1", "1.299").changed
    assert to_decimal(product.price) == Decimal("1299")


# ---- Escrever ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw", ["2.885", "9.995", "1.005", "4.125", "19.90", "0.5", "1299.9"])
def test_poster_flyer_and_screens_round_alike(raw) -> None:
    amount, shown = Decimal(raw), reais(Decimal(raw))
    whole, rest = _price_parts(raw)
    assert whole + rest == shown == _reais(raw) == LegacyPosterBridge._money(amount)
    parts = PriceEngine().split(amount)
    assert f"{parts.integer},{parts.cents}" == shown
    assert cents(Decimal("2.885")) == Decimal("2.89")


# ---- Mudar pelo Estúdio ------------------------------------------------------------------------------------------
def test_wrong_price_is_refused_in_the_product_editor() -> None:
    session = _flyer(2)
    router = GraphicsCommandRouter(session)
    product_id = next(slot.product_id for slot in session.page.slots.values() if slot.product_id)

    def change(**values):
        return router.dispatch({"name": "update_product_data", "product_id": product_id, "changes": values, "cascade": True})

    def price():
        return next(item["price"] for item in session.document.metadata["products"] if item["id"] == product_id)
    before = price()
    for text in ("abc", "9 99", "-2"):
        result = change(price=text)
        assert not result.ok and "Preço inválido" in result.message and price() == before
    assert change(price="1.299").ok and to_decimal(price()) == Decimal("1299")
    assert change(app_price="").ok


def test_request_in_words_understands_thousands() -> None:
    session = _flyer(3)
    router = GraphicsCommandRouter(session)
    name = next(item["name"] for item in session.document.metadata["products"])
    assert router.dispatch({"name": "talk", "text": f"muda o preço de {name} para 1.299,90"}).ok
    assert "1299.90" in {str(item["price"]) for item in session.document.metadata["products"]}


# ---- Relatório de atacado --------------------------------------------------------------------------------------------
def _report(monkeypatch, tmp_path: Path, *pages: str):
    import srstudio.posters.importers as module
    made = [type("Page", (), {"extract_text": lambda self, text=text: text})() for text in pages]
    monkeypatch.setattr(module, "PdfReader", lambda _path: type("Reader", (), {"pages": made})())
    return WholesaleReportImporter().import_file(tmp_path / "782.pdf")


def test_wholesale_report_loses_no_product(monkeypatch, tmp_path) -> None:
    result = _report(monkeypatch, tmp_path, """782-Listagem de Produtos Atacarejo
Empresa: 1 - LOJA
101 - SMART TV 50 POLEGADAS 2.499,90Preço Varejo:
A partir de 2 100,00 2.399,90
102 - COPO DESCARTAVEL 0,10Preço Varejo:
A partir de 1.000 0,02 0,08
103 - ARROZ TIPO 1 5KG 25,90Preço Varejo:""", """782-Listagem de Produtos Atacarejo
A partir de 6 1,00 24,90
104 - SEM QUANTIDADE 5,00Preço Varejo:
105 - FEIJAO 1KG 8,00Preço Varejo:
A partir de 10 1,00 7,00""")
    tv, cup, rice, beans = result.products
    assert (to_decimal(tv.retail_price), to_decimal(tv.wholesale_price), tv.metadata["total"]) == (Decimal("2499.90"), Decimal("2399.90"), "4799,80")
    assert (cup.quantity, cup.metadata["total"]) == ("1000", "80,00")
    assert rice.code == "103" and to_decimal(rice.wholesale_price) == Decimal("24.90") and beans.code == "105"
    assert result.warnings == ["SEM QUANTIDADE: não consegui ler a quantidade e o preço de atacado no relatório."]


# ---- Projetos e banco ------------------------------------------------------------------------------------------------
def test_recent_projects_show_the_newest_even_when_the_clock_repeats(tmp_path, monkeypatch) -> None:
    from datetime import datetime, timezone

    from srstudio.projects import recent
    fixed = datetime(2026, 12, 24, tzinfo=timezone.utc)
    monkeypatch.setattr(recent, "datetime", type("Clock", (), {"now": staticmethod(lambda _zone: fixed)}))
    store = recent.RecentProjectsStore(tmp_path / "recentes.json")
    for name in ("a", "b", "c", "a"):
        store.touch(tmp_path / f"{name}.srproject")
    assert [item.name for item in store.load()] == ["a", "c", "b"]


def test_recent_projects_show_the_newest_and_keep_the_unplugged_ones(tmp_path) -> None:
    from srstudio.projects.recent import RecentProjectsStore
    store = RecentProjectsStore(tmp_path / "recentes.json", limit=5)
    files = [tmp_path / f"p{n}.srproject" for n in range(8)]
    for path in files:
        path.write_text("{}")
        store.touch(path)
    assert [item.name for item in store.load()] == ["p7", "p6", "p5", "p4", "p3"]
    store.set_favorite(files[3], True)
    assert [item.name for item in store.touch(files[0])][:2] == ["p3", "p0"]
    files[7].unlink()  # o pendrive saiu
    assert "p7" not in {item.name for item in store.remove_missing()}
    files[7].write_text("{}")
    assert "p7" in {item.name for item in store.remove_missing()}


def test_saving_a_project_never_leaves_pieces_behind(tmp_path, monkeypatch) -> None:
    import json

    from srstudio.core.models import StudioProject
    from srstudio.projects import store as module
    store, target = module.ProjectStore(tmp_path / "auto"), tmp_path / "loja.srproject"
    store.save(StudioProject(name="Antes"), target)
    monkeypatch.setattr(module.json, "dump", lambda *_a, **_k: (_ for _ in ()).throw(OSError("disco cheio")))
    with pytest.raises(OSError, match="disco cheio"):
        store.save(StudioProject(name="Depois"), target)
    assert json.loads(target.read_text(encoding="utf-8"))["name"] == "Antes"
    assert [path.name for path in tmp_path.iterdir() if path.is_file()] == ["loja.srproject"]


def test_product_base_writes_the_sheet_in_one_go(tmp_path, monkeypatch) -> None:
    from srstudio.products import database as module
    base = module.ProductDatabase(tmp_path / "p.sqlite3")
    opened, real = [], module.sqlite3.connect
    monkeypatch.setattr(module.sqlite3, "connect", lambda *args, **options: opened.append(1) or real(*args, **options))
    assert base.bulk_upsert(module.ProductRecord(code=str(n), name=f"P{n}") for n in range(50)) == 50 and len(opened) == 1
    assert base.bulk_upsert([module.ProductRecord(code="1", name="NOVO")]) == 1 and len(base.search("NOVO")) == 1


# ---- Celular e internet ---------------------------------------------------------------------------------------------------
CODE = "https://loja.supabase.co/functions/v1/sr-relay/" + "a" * 24 + "/" + "B" * 43


class _Answer:
    def __init__(self, body) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self, _size=-1):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def _internet(monkeypatch, *answers) -> list:
    from srstudio.mobile import cloud
    asked, queue = [], list(answers)

    def open_(request, timeout=0):
        asked.append(request.full_url.rsplit("/desktop/", 1)[1])
        return _Answer(queue.pop(0) if queue else b'{"requests": []}')
    monkeypatch.setattr(cloud, "build_opener", lambda *_a: type("Opener", (), {"open": staticmethod(open_)}))
    return asked


def test_sync_survives_a_broken_answer(tmp_path, monkeypatch) -> None:
    """Antes, a resposta cortada no meio encerrava a sincronização e a tela continuava dizendo "Conectado"."""
    import time
    from http.client import IncompleteRead

    from srstudio.mobile.cloud import CloudSync
    from srstudio.mobile.requests import RequestStore
    asked = _internet(monkeypatch, b"{}", IncompleteRead(b"{"), b"<html>Entre no Wi-Fi</html>")
    sync = CloudSync(tmp_path / "cloud.json", RequestStore(tmp_path / "pedidos.sqlite3"), type("Catalog", (), {"export_relay": lambda self: {}})())
    monkeypatch.setattr(sync._wake, "wait", lambda _seconds: time.sleep(.01))
    sync.configure(CODE)
    seen = set()
    sync.start()
    for _ in range(300):
        seen.add(sync.state)
        if sync.state == "Conectado à fila HTTPS.":
            break
        time.sleep(.01)
    assert sync.running and sync.state == "Conectado à fila HTTPS." and asked.count("sync") >= 3
    assert not any("Expecting" in state or "IncompleteRead" in state for state in seen)
    sync.stop()


def test_phone_always_gets_an_answer(monkeypatch) -> None:
    from srstudio.mobile import jobs
    sent = []
    monkeypatch.setattr(jobs, "fetch", lambda *_a: None)
    relay = type("Relay", (), {"call": lambda self, _m, path, data, _i, explain=False: sent.append((path, data))})()
    worker = jobs.JobWorker(host=lambda _request, _folder: (_ for _ in ()).throw(KeyError("photo")))
    worker._busy.acquire()
    worker._work(relay, "pc", {"id": "1", "title": "Encarte", "file": {"file": "a.xlsx"}})
    assert sent == [("jobs/update", {"id": "1", "status": "failed", "message": "O PC não conseguiu terminar."})] and not worker.busy


def test_same_code_twice_in_the_wholesale_report(tmp_path) -> None:
    from srstudio.posters.history import WholesaleHistoryStore
    store, source = WholesaleHistoryStore(tmp_path / "h.sqlite3"), tmp_path / "782.pdf"
    source.write_bytes(b"a")

    def item(quantity: str, price: str) -> Product:
        return Product(code="101", original_name="CERVEJA", retail_price=Decimal("3.99"), wholesale_price=Decimal(price), quantity=quantity)
    assert store.analyze_and_store(source, [item("12", "3.18"), item("24", "3.00")]).new == 1


def test_interrupted_download_leaves_nothing_behind(tmp_path, monkeypatch) -> None:
    from srstudio.images import cloud_sync
    monkeypatch.setattr(cloud_sync.urllib.request, "urlopen", lambda *_a, **_k: _Answer(ConnectionResetError("caiu")))
    sync = object.__new__(cloud_sync.ImageBankCloudSync)
    sync.cache_dir, sync.timeout = tmp_path, 1
    with pytest.raises(ConnectionResetError):
        sync._download("https://x/y.webp", tmp_path / "y.webp", "0" * 64)
    assert not list(tmp_path.iterdir())


# ---- PDF dos cartazes -----------------------------------------------------------------------------------------------------------
def _poster(name: str) -> Product:
    return Product(code=name, original_name=name, price=Decimal("9.99"))


def _ready(service, product: Product, *, vector: bool) -> None:
    from PIL import Image
    from pypdf import PdfWriter
    kind = PosterKind.PROMOTION
    if vector:
        writer = PdfWriter()
        page = writer.add_blank_page(425.28, 595.2)
        page.merge_page(page)
        with service.pdf_artifact_path(product, kind).open("wb") as file:
            writer.add_metadata({"/Subject": "x" * 300})
            writer.write(file)
        return
    Image.effect_noise((service.PRINT_WIDTH, service.PRINT_HEIGHT), 20).convert("RGB").save(service.artifact_path(product, kind))


def test_one_poster_without_vector_does_not_turn_the_others_into_images(tmp_path) -> None:
    from pypdf import PdfReader

    from srstudio.posters.staging import PosterStagingService
    service = PosterStagingService(tmp_path / "cache")
    products = [_poster("A"), _poster("B"), _poster("C")]
    for product, vector in zip(products, (True, False, True), strict=True):
        _ready(service, product, vector=vector)
    output = service.promote_pdf([*products, products[1], products[1]], PosterKind.PROMOTION, tmp_path / "lote.pdf")
    pages = PdfReader(str(output)).pages
    assert [len(page.images) for page in pages] == [0, 1, 0, 1, 1]
    single = service.promote_pdf([products[1]], PosterKind.PROMOTION, tmp_path / "um.pdf")
    assert output.stat().st_size < single.stat().st_size * 1.2  # as cópias dividem a mesma imagem
    assert sorted(path.name for path in tmp_path.iterdir()) == ["cache", "lote.pdf", "um.pdf"]


def test_open_pdf_is_explained(tmp_path, monkeypatch) -> None:
    from srstudio.posters.staging import PosterStagingService
    service, product, target = PosterStagingService(tmp_path / "cache"), _poster("A"), tmp_path / "lote.pdf"
    _ready(service, product, vector=True)
    target.write_bytes(b"antigo")
    monkeypatch.setattr(Path, "replace", lambda self, _target: (_ for _ in ()).throw(PermissionError()))
    with pytest.raises(RuntimeError, match="aberto em outro programa"):
        service.promote_pdf([product], PosterKind.PROMOTION, target)
    assert target.read_bytes() == b"antigo" and len(list(tmp_path.iterdir())) == 2


def test_checked_poster_is_not_read_again_until_it_changes(tmp_path, monkeypatch) -> None:
    from srstudio.posters import staging
    service, product = staging.PosterStagingService(tmp_path), _poster("A")
    _ready(service, product, vector=False)
    path = service.ready_artifact(product, PosterKind.PROMOTION)
    opened, real = [], staging.Image.open
    monkeypatch.setattr(staging.Image, "open", lambda *args, **options: opened.append(1) or real(*args, **options))
    assert service.ready_artifact(product, PosterKind.PROMOTION) == path and not opened
    path.write_bytes(b"x" * 5000)
    assert service.ready_artifact(product, PosterKind.PROMOTION) is None and opened


def test_price_edited_while_the_batch_runs_is_not_mixed_up(tmp_path, monkeypatch) -> None:
    """O lote leva minutos: o PDF feito com o preço antigo não pode ser guardado como o do preço novo."""
    from types import SimpleNamespace

    from PIL import Image

    from srstudio.posters import staging
    service, product, kind = staging.PosterStagingService(tmp_path / "cache"), _poster("A"), PosterKind.PROMOTION
    old = service.signature(product, kind)

    def batch(products, _kind, folder, _campaign, *, on_progress):
        made = folder / "1.pdf"
        writer = staging.PdfWriter()
        writer.add_blank_page(425.28, 595.2)
        writer.add_metadata({"/Subject": f"{products[0].price} " + "x" * 300})
        writer.write(made)
        product.price = Decimal("8.99")  # a pessoa muda o preço na tabela
        on_progress("ok", 1, str(made))
        return SimpleNamespace(batch_error="", files={}, errors={})

    def picture(item, _kind, _campaign, _pdf):
        path = service.artifact_path(item, kind)
        Image.effect_noise((service.PRINT_WIDTH, service.PRINT_HEIGHT), 20).convert("RGB").save(path)
        return staging.StagedPoster(item.id, "", path, service.PRINT_WIDTH, service.PRINT_HEIGHT, True)

    monkeypatch.setattr(service.batch_renderer, "render_pdfs", batch)
    monkeypatch.setattr(service, "_poster_from_pdf", picture)
    assert service.stage_many_turbo([product], kind).generated == 1
    assert service.ready_pdf_artifact(product, kind) is None and service.ready_artifact(product, kind) is None
    assert sorted(path.stem for path in (tmp_path / "cache" / kind.value).iterdir()) == [old, old]


def test_internal_renderer_makes_one_page_per_poster(tmp_path) -> None:
    from pypdf import PdfReader

    from srstudio.posters.core import PosterTemplateLibrary, PrintPosterService
    template = PosterTemplateLibrary.for_kind(PosterKind.PROMOTION)[0]
    products = [_poster(name) for name in ("ARROZ 5KG", "FEIJÃO 1KG", "CAFÉ 500G")]
    for product in products:
        product.validity = "24 A 31/12/2026"
    result = PrintPosterService().generate_pdf(products, template, tmp_path / "x.pdf", "OFERTA")
    assert result.generated == 3 and len(PdfReader(str(tmp_path / "x.pdf")).pages) == 3


# ---- Troca de projeto e avisos --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("dirty", "answer", "leaves", "saved"), [(False, None, True, 0), (True, False, False, 0), (True, True, True, 1)])
def test_changing_project_asks_and_keeps_a_copy(monkeypatch, dirty, answer, leaves, saved) -> None:
    from types import SimpleNamespace

    from srstudio.app import workspace
    asked, kept = [], []
    monkeypatch.setattr(workspace.messagebox, "askyesno", lambda *args: asked.append(args) or answer, raising=False)
    shell = SimpleNamespace(session=SimpleNamespace(refresh_dirty=lambda: dirty, autosave=lambda force: kept.append(force)))
    assert workspace.SRStudioWorkspace._may_leave_project(shell, "Abrir projeto", "Abrir outro?") is leaves
    assert len(asked) == int(dirty) and len(kept) == saved


def test_failure_words() -> None:
    import errno

    from srstudio.app.workspace import _failure_text
    assert "Controle.xlsx" in _failure_text(PermissionError(errno.EACCES, "Permission denied", r"/x/Controle.xlsx"))
    assert "cheio" in _failure_text(OSError(errno.ENOSPC, "No space left"))
    assert "Registro de erros" in _failure_text(ValueError("x"))


def test_poster_that_came_back_is_no_longer_to_be_removed() -> None:
    from types import SimpleNamespace

    from srstudio.posters import wholesale_management as wm
    offer = Product(code="789", original_name="ARROZ TIO 5KG", retail_price=Decimal("20"), wholesale_price=Decimal("18"), quantity="3")
    project = SimpleNamespace(settings={}, products=[])
    wm.state(project)["removed"].append({"identity": wm.identity(offer), "name": offer.name, "codes": ["789"], "date": "", "resolved": False})
    wm.prepare_import(project, [offer], None)
    assert wm.state(project)["removed"][0]["resolved"]


# ---- Espaço em disco ---------------------------------------------------------------------------------------------------------------
def _photo_flyer(tmp_path: Path, name: str):
    from srstudio.graphics2.model import AssetRef, GraphicsDocument
    document, photo = GraphicsDocument(name=name), tmp_path / f"{name}.png"
    photo.write_bytes(bytes(range(256)) * 40)
    document.assets["foto"] = AssetRef(id="foto", source=str(photo))
    return document


def _aged(path: Path, days: float) -> None:
    import os
    import time
    moment = time.time() - days * 86400
    os.utime(path, (moment, moment))


def test_idle_flyer_keeps_only_the_last_automatic_copy(tmp_path) -> None:
    from srstudio.graphics2.autosave import AutosaveManager, prune_idle, source_autosave_root
    from srstudio.graphics2.package import load_package, save_package
    packages = tmp_path / "graphics2-bridge"
    root = source_autosave_root(packages / "x.srscene").parent
    made = {}
    for name in ("parado", "salvo", "aberto"):
        document = _photo_flyer(tmp_path, name)
        package = save_package(document, packages / f"{name}.srscene")
        save_package(document, packages / f"{name}.previous.srscene")
        manager = AutosaveManager(source_autosave_root(package))
        points = [manager.save(document) for _ in range(4)]
        made[name] = package, points
    for name, days in (("parado", 10), ("salvo", 10), ("aberto", 0)):
        package, points = made[name]
        for index, point in enumerate(points):
            _aged(point, days + (3 - index) / 100)
        _aged(package, 30 if name == "parado" else 1)
        _aged(package.with_name(f"{name}.previous.srscene"), 20 if name == "parado" else 1)
    made["parado"][1][3].write_bytes(b"")  # a última ficou pela metade: vale a anterior
    _aged(made["parado"][1][3], 10)
    outside = tmp_path / "outra"
    assert prune_idle(outside) == 0
    assert prune_idle(root, packages) > 0
    left = {name: [point.exists() for point in points] for name, (_package, points) in made.items()}
    assert left == {"parado": [False, False, True, False], "salvo": [False] * 4, "aberto": [True] * 4}
    assert load_package(made["parado"][1][2]).name == "parado"
    assert sorted(path.name for path in packages.iterdir()) == ["aberto.previous.srscene", "aberto.srscene", "parado.srscene", "salvo.previous.srscene", "salvo.srscene"]


def test_heavy_flyer_keeps_fewer_copies_but_never_less_than_three(tmp_path, monkeypatch) -> None:
    from srstudio.graphics2.autosave import AutosaveManager
    monkeypatch.setattr(AutosaveManager, "MAX_BYTES", 1)
    manager, document = AutosaveManager(tmp_path / "auto"), _photo_flyer(tmp_path, "pesado")
    for _ in range(6):
        manager.save(document)
    assert len(manager.list_recovery_points(document.id)) == 3


def test_photos_enter_the_package_without_being_squeezed_again(tmp_path) -> None:
    import zipfile

    from srstudio.graphics2.package import load_package, save_package
    path = save_package(_photo_flyer(tmp_path, "x"), tmp_path / "x.srscene")
    with zipfile.ZipFile(path) as pack:
        kinds = {info.filename: info.compress_type for info in pack.infolist()}
    assert kinds["assets/foto.png"] == zipfile.ZIP_STORED and kinds["scene.json"] == zipfile.ZIP_DEFLATED
    opened = load_package(path, extract_assets_to=tmp_path / "fora")
    assert Path(opened.assets["foto"].source).read_bytes() == (tmp_path / "x.png").read_bytes()


def test_old_automatic_project_copies_leave(tmp_path) -> None:
    from srstudio.projects.store import ProjectStore
    store = ProjectStore(tmp_path)
    for index in range(8):
        path = tmp_path / f"p{index}.autosave.srproject"
        path.write_text("{}")
        _aged(path, index * 40)
    assert store.prune_autosaves(keep=2) == 5
    assert sorted(path.name[:2] for path in tmp_path.iterdir()) == ["p0", "p1", "p2"]


def test_backup_takes_the_flyers_and_brings_them_back(tmp_path, monkeypatch) -> None:
    from srstudio.diagnostics import backup
    from srstudio.graphics2.autosave import AutosaveManager, source_autosave_root
    from srstudio.graphics2.package import load_package, save_package
    pc, pen = tmp_path / "pc", tmp_path / "pen"
    pen.mkdir()
    monkeypatch.setattr(backup.Path, "home", staticmethod(lambda: pc))
    for name in ("APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(pc / name))
    monkeypatch.setenv("SR_STUDIO_G2_AUTOSAVE_ROOT", str(pc / ".srstudio5" / "autosave-g2"))
    flyers = pc / ".srstudio5" / backup.FLYERS
    for name, days in (("salvo", 1), ("aberto", 3), ("antigo", 100)):
        document = _photo_flyer(tmp_path, name)
        package = save_package(document, flyers / f"{name}.srscene")
        _aged(package, days)
        save_package(document, flyers / f"{name}.previous.srscene")
        if name == "aberto":  # o trabalho de hoje ainda não foi salvo pela pessoa
            document.name = "aberto hoje"
            AutosaveManager(source_autosave_root(package)).save(document)
    first = backup.make(pen)
    kept = pen / backup.FOLDER / "encartes"
    assert first.flyers == 2 and sorted(path.name for path in kept.iterdir()) == ["aberto.srscene", "salvo.srscene"]
    assert backup.make(pen).flyers == 0  # nada mudou
    (flyers / "aberto.srscene").unlink()
    (flyers / "salvo.srscene").write_bytes(b"mexido depois")
    assert backup.restore(first.archive) >= 1
    assert load_package(flyers / "aberto.srscene").name == "aberto hoje"
    assert (flyers / "salvo.srscene").read_bytes() == b"mexido depois"  # o que está no computador fica
    assert load_package(kept / "salvo.srscene").name == "salvo"  # e a cópia não foi trocada pela volta


# ---- Edição na tabela de cartazes ------------------------------------------------------------------------------------------------
def _offer(price: str, club: str | None = None, kind: int = 1) -> Product:
    return Product(code="7", original_name="CAFÉ 500G", price=Decimal(price), app_price=None if club is None else Decimal(club),
                   metadata={"promotion_type": kind})


def test_typing_step_by_step_does_not_lose_the_club_price() -> None:
    editor, product = PosterProductEditor(), _offer("14.99", "13.99", 2)
    start = editor.begin(product)
    for text in ("", "1", "13,99", "", "1", "12", "12,", "12,9"):  # apagou, parou no meio, passou pelo preço do Clube
        editor.back(product, start)
        editor.apply(product, PosterKind.PROMOTION, "price1", text)
    assert (product.price, product.app_price, product.metadata["promotion_type"]) == (Decimal("12.9"), Decimal("13.99"), 2)
    assert [row["before"] for row in product.metadata["edit_history"]] == ["14,99"]
    editor.back(product, start)
    assert product.price == Decimal("14.99") and product.metadata == {"promotion_type": 2}


@pytest.mark.parametrize("column", ["price1", "price2"])
def test_club_only_poster_stays_club_only_when_the_price_changes(column) -> None:
    editor, product = PosterProductEditor(), _offer("5.94", None, 3)
    assert editor.apply(product, PosterKind.PROMOTION, column, "4,99").changed
    assert (product.price, product.app_price, product.metadata["promotion_type"]) == (Decimal("4.99"), None, 3)
    editor.apply(product, PosterKind.PROMOTION, "price2", "")  # tirar o Clube continua fazendo dele uma oferta comum
    assert product.metadata["promotion_type"] == 1


def _table(product: Product, kind: PosterKind, field: str, typed: list[str]):
    """A tela de cartazes sem janela: só o que a célula em edição usa."""
    from types import SimpleNamespace

    from srstudio.app.advanced_posters import _AdvancedPosterViewMixin as View
    from srstudio.posters import wholesale_management as wm
    wholesale = kind == PosterKind.WHOLESALE
    project = SimpleNamespace(settings={}, products=[product])
    editor = PosterProductEditor()
    view = SimpleNamespace(
        is_wholesale=wholesale, kind=kind, project=project, _product_editor=editor, _cell_editor=SimpleNamespace(destroy=lambda: None), _cell_after=None,
        _cell_product_id=product.id, _cell_field=field, _cell_before=editor.raw_value(product, kind, field), _cell_start=editor.begin(product),
        _cell_name=wm.state(project)["names"].get(wm.identity(product)), _cell_text=lambda: typed[-1], _queue_products=lambda: [product],
        _commercial_validator=SimpleNamespace(evaluate_batch=lambda *_: {}), _update_product_row=lambda *_a, **_k: None, on_changed=None,
        _refresh_commercial_line=lambda: None, _schedule_product_rerender=lambda item: None, _refresh_preview=lambda: None,
        status_label=SimpleNamespace(configure=lambda **_k: None))
    view._show_cell_change = lambda *a, **k: View._show_cell_change(view, *a, **k)
    view._apply_cell_value = lambda close: View._apply_cell_value(view, close)
    return view, project, lambda commit: View._close_cell_editor(view, commit)


def test_escape_gives_back_what_was_there() -> None:
    from srstudio.posters import wholesale_management as wm
    product = Product(code="9", original_name="ARROZ 5KG", retail_price=Decimal("20"), wholesale_price=Decimal("18"), quantity="3")
    typed = ["ARROZ TIO"]
    view, project, close = _table(product, PosterKind.WHOLESALE, "name", typed)
    view._apply_cell_value(False)
    assert product.name == "ARROZ TIO" and wm.state(project)["names"] == {"9": "ARROZ TIO"}
    close(False)
    assert product.name == "ARROZ 5KG" and wm.state(project)["names"] == {} and view._cell_editor is None
    assert "edited" not in product.metadata
    view, project, close = _table(product, PosterKind.WHOLESALE, "price2", ["17,49"])
    close(True)
    assert product.wholesale_price == Decimal("17.49") and product.metadata["atacado_print_selected"]


def test_who_cannot_change_prices_cannot_do_it_in_batch(monkeypatch) -> None:
    from types import SimpleNamespace

    from srstudio.app import advanced_posters as posters
    product, said = _offer("9.90"), []
    monkeypatch.setattr(posters.access, "can", lambda _permission: False)
    monkeypatch.setattr(posters.access, "refusal", lambda _permission: "sem permissão")
    monkeypatch.setattr(posters.messagebox, "showwarning", lambda *args, **_k: said.append(args[1]), raising=False)
    view = SimpleNamespace(_selected_queue_products=lambda: [product], _product_editor=PosterProductEditor(), kind=PosterKind.PROMOTION, is_wholesale=False)
    posters._AdvancedPosterViewMixin._batch_edit(view, "price2", "8,99")
    assert said == ["sem permissão"] and product.app_price is None


def test_old_pdf_reports_leave(tmp_path) -> None:
    from srstudio.diagnostics.cache_care import prune_reports
    for name, days in (("novo", 10), ("velho", 200)):
        (tmp_path / f"{name}.json").write_text("{}")
        _aged(tmp_path / f"{name}.json", days)
    assert prune_reports(tmp_path) == 1 and [path.name for path in tmp_path.iterdir()] == ["novo.json"]
    assert prune_reports(tmp_path / "nao existe") == 0


def test_price_that_lost_the_comma_on_an_old_phone_is_pointed_out() -> None:
    from srstudio.app.mobile_requests_view import MobileRequestsWindow as View
    form = {"kind": "promotion", "name": "CAFÉ", "price": "1290.00", "secondary_price": "", "unit": "UN", "requester": "ANA"}
    assert "R$ 12,90 chegava como R$ 1290,00" in "\n".join(View._request_lines("1", form))
    for right in ("12.90", "5.00", "99.00"):
        assert "vírgula" not in "\n".join(View._request_lines("1", {**form, "price": right}))


# ---- Erros em palavras simples -----------------------------------------------------------------------------------------------------
def test_errors_are_told_in_plain_words() -> None:
    import errno
    import json
    import sqlite3
    import zipfile
    from urllib.error import URLError

    from srstudio.core.plain_error import OFFLINE, plain_error
    from srstudio.posters.printing import PrintingError

    def told(make) -> str:
        try:
            make()
        except Exception as exc:  # noqa: BLE001
            return plain_error(exc)
        raise AssertionError("deveria falhar")

    busy = PermissionError(errno.EACCES, "Permission denied", r"C:\Loja\Encarte.pdf")

    def wrapped() -> None:
        try:
            raise busy
        except OSError as exc:
            raise OSError(f"Não foi possível publicar o arquivo exportado: {exc}") from exc

    assert "Encarte.pdf" in plain_error(busy) and "feche-o" in plain_error(busy)
    assert told(wrapped) == plain_error(busy)
    assert "disco está cheio" in plain_error(OSError(errno.ENOSPC, "No space left on device"))
    assert "Não encontrei sumiu.xlsx" in told(lambda: open("/nao/existe/sumiu.xlsx"))
    assert plain_error(URLError("getaddrinfo failed")) == OFFLINE == plain_error(TimeoutError("timed out"))
    assert "outra janela" in plain_error(sqlite3.OperationalError("database is locked"))
    assert "senha" in plain_error(zipfile.BadZipFile("File is not a zip file"))
    assert plain_error(ValueError("Escolha uma planilha.")) == "Escolha uma planilha."
    assert plain_error(PrintingError("Confira a impressora.")) == "Confira a impressora."
    for strange in (KeyError("price"), json.JSONDecodeError("Expecting value", "", 0), TypeError("unsupported operand")):
        text = plain_error(strange)
        assert "inesperado" in text and "price" not in text and "operand" not in text


def test_explained_errors_stay_in_the_log(tmp_path, monkeypatch) -> None:
    from srstudio.diagnostics import error_log
    monkeypatch.setattr(error_log, "_home", [tmp_path])
    monkeypatch.setattr(error_log, "_noted", set())
    try:
        {}["preco"]
    except KeyError as exc:
        failure = exc
    assert "inesperado" in error_log.explain("Teste da noite", failure)  # fora do except, como nas tarefas de fundo
    written = "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    assert "Teste da noite" in written and "preco" in written
    assert error_log.explain("Outro", ValueError("Escolha a foto.")) == "Escolha a foto."
    assert "Outro" not in "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())


def test_print_again_never_sends_another_batch(tmp_path) -> None:
    """O "Imprimir" usa sempre o mesmo arquivo: dois lotes seguidos não podem trocar de lugar no histórico."""
    from datetime import datetime, timedelta

    from srstudio.posters import made
    pdf, now = tmp_path / "Plaquinhas.pdf", datetime.now()
    pdf.write_bytes(b"pdf")
    made.record(tmp_path, pdf, ["LOTE 1"], 1, now=now - timedelta(seconds=40))
    made.record(tmp_path, pdf, ["LOTE 2"], 1, now=now)
    assert [(item.names[0], item.available) for item in made.recent(tmp_path)] == [("LOTE 2", True), ("LOTE 1", False)]


def test_note_with_emoji_does_not_hold_the_others(tmp_path) -> None:
    from srstudio import access
    access.note("sheet_imported", "🎄" * 300, folder=tmp_path)
    access.note("sheet_imported", "Lista\u200e de quinta.xlsx", folder=tmp_path)
    sent: list[dict] = []
    assert access.send_notes(sent.extend, folder=tmp_path) == 2
    assert all(len(row["detail"].encode("utf-16-le")) // 2 <= 300 and row["detail"].isprintable() for row in sent)
    assert sent[1]["detail"] == "Lista de quinta.xlsx" and not list(tmp_path.glob("*.json"))


def test_phone_shows_both_cents() -> None:
    from srstudio.core.models import StudioProject
    from srstudio.mobile.catalog import PosterCatalog
    from srstudio.posters import PosterKind as Kind
    project = StudioProject(name="x")
    project.products = [Product(id="1", code="1", original_name="ARROZ", retail_price=19.9, wholesale_price="18.5", quantity="3")]
    project.settings["poster_queues"] = {"wholesale": ["1"]}
    catalog = PosterCatalog()
    catalog.refresh(project)
    row = catalog.public(Kind.WHOLESALE)["items"][0]
    assert (row["price"], row["secondary_price"]) == ("19.90", "18.50")


# ---- Planilha importada de novo ----------------------------------------------------------------------------------------------------
def test_the_same_offer_from_two_places_enters_the_flyer_once() -> None:
    from srstudio.core.models import StudioProject
    from srstudio.graphics2.compat import from_studio_project
    project = StudioProject(name="x")
    project.products = [
        Product(id="cartaz", code="3", original_name="PICANHA KG", price="59.90", unit="KG", source="planilha"),
        Product(id="encarte", code="3", original_name="PICANHA KG", price=59.9, unit="KG", source="excel", metadata={"section": "QUINTA FILÉ"}),
        Product(id="outro-preco", code="3", original_name="PICANHA KG", price="54.90", unit="KG"),
        Product(id="clube", code="3", original_name="PICANHA KG", price="59.90", unit="KG", metadata={"promotion_type": 3}),
        Product(id="sem-preco-1", code="9", original_name="ALCATRA"), Product(id="sem-preco-2", code="9", original_name="ALCATRA")]
    kept = [row["id"] for row in from_studio_project(project).metadata["products"]]
    assert kept == ["encarte", "outro-preco", "clube", "sem-preco-1", "sem-preco-2"]
    assert len(project.products) == 6  # o projeto continua inteiro: os cartazes usam a fila deles


@pytest.mark.parametrize(("answer", "names"), [(True, ["ARROZ NOVO", "NA FILA"]), (False, ["ARROZ", "ARROZ NOVO", "NA FILA"]), (None, ["ARROZ", "NA FILA"])])
def test_importing_another_sheet_asks_what_to_do(monkeypatch, tmp_path, answer, names) -> None:
    from types import SimpleNamespace

    from srstudio.app import turbo_posters as turbo
    from srstudio.core.models import StudioProject
    project = StudioProject(name="x")
    project.products = [Product(id="1", original_name="ARROZ", price="9.90", source="excel"), Product(id="2", original_name="NA FILA", price="5", source="excel")]
    project.settings["poster_queues"] = {"promotion": ["2"]}
    monkeypatch.setattr(turbo.messagebox, "askyesnocancel", lambda *_a, **_k: answer, raising=False)
    monkeypatch.setattr(turbo.messagebox, "showinfo", lambda *_a, **_k: None, raising=False)
    monkeypatch.setattr(turbo, "run_background", lambda _self, work, done, *_a, **_k: done(work()))

    def imported(_path):
        project.products.append(Product(id="3", original_name="ARROZ NOVO", price="8.90", source="excel"))
        return SimpleNamespace(message="ok")
    shell = SimpleNamespace(project=project, workflow=SimpleNamespace(import_source=imported), _mark_changed=lambda: None, keep_sheet=lambda *_: None,
                            _refresh_dirty=lambda: None, navigate=lambda _name: None, _wait_dialog=lambda *_: SimpleNamespace(destroy=lambda: None))
    shell._flyer_products = lambda: turbo.SRStudioTurboPosters._flyer_products(shell)
    turbo.SRStudioTurboPosters.import_source(shell, chosen=tmp_path / "nova.xlsx")
    assert sorted(product.name for product in project.products) == names


def test_same_product_with_two_prices_is_pointed_out() -> None:
    from srstudio.graphics2.flyer_check import check_flyer
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession

    def rows(prices: tuple[str, str]) -> list[dict]:
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [{"id": str(n), "code": "3", "name": "PICANHA", "price": price, "unit": "KG"} for n, price in enumerate(prices)]
        assert ItemSlotCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "nova-ponte", "date": "24/12/2026"}).ok
        return [row for row in check_flyer(session.document)["rows"] if row["kind"] == "two_prices"]
    found = rows(("59.90", "54.90"))
    assert len(found) == 1 and found[0]["level"] == "warning" and "59,90" in found[0]["detail"] and "54,90" in found[0]["detail"]
    assert not rows(("59.90", "59.90"))


# ---- PowerPoint em lote ---------------------------------------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell do Windows")
def test_accents_in_the_file_name_do_not_stop_the_batch(tmp_path) -> None:
    """O motor escreve o caminho do PDF com o nome do produto; "CAFÉ" derrubava a leitura e o resto saía um por um."""
    from srstudio.posters.legacy_batch import LegacyBatchRenderer
    out, script, seen = tmp_path / "pdfs", tmp_path / "motor.ps1", []
    out.mkdir()
    script.write_text("""param([string]$OutputDir)
$i = 0
foreach($nome in @("CAFÉ PILÃO 500G", "AÇÚCAR – ESPECIAL", "MAÇÃ ÀS TERÇAS ÉÊÔÚ")) {
    $i++
    $pdf = Join-Path $OutputDir ("{0:D3}_OFERTA_{1}.pdf" -f $i, $nome)
    Set-Content -LiteralPath $pdf -Value "pdf"
    Write-Output ("STAGE|{0}|SALVANDO_PDF" -f $i)
    Write-Output ("OK|{0}|{1}|SEM LIMITE" -f $i, $pdf)
}
[Console]::Error.WriteLine("É " * 20000)
Write-Output "ERR|4|Não abriu: É"
Write-Output "BATCH_DONE|3"
""", encoding="utf-8-sig")
    result = LegacyBatchRenderer()._run(script, ["-OutputDir", str(out)], out, on_progress=lambda *event: seen.append(event))
    assert not result.batch_error and sorted(result.files) == [1, 2, 3] and all(path.is_file() for path in result.files.values())
    assert [event[1] for event in seen if event[0] == "ok" and Path(event[2]).is_file()] == [1, 2, 3]
    assert list(result.errors) == [4] and result.errors[4].endswith("abriu: É")  # o Windows em inglês não tem o "ã" no console


def test_forgotten_timer_never_calls_another_function() -> None:
    import tkinter as tk

    from srstudio.app import tk_safe
    if not tk_safe.install():
        pytest.skip("sem tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"sem janela: {error}")
    problems, ran = [], []
    root.report_callback_exception = lambda *failure: problems.append(failure[1])
    try:
        for turn in range(60):
            frame = tk.Frame(root)
            for _ in range(5):
                frame.after(1, lambda: ran.append("da tela que sumiu"))
            frame.destroy()
            keep = tk.Frame(root)
            for _ in range(12):
                keep.bind("<Control-Key-1>", lambda event: event, add="+")
            keep.after(1, lambda: ran.append("viva"))
            cancelled = keep.after(1, lambda: ran.append("cancelada"))
            keep.after_cancel(cancelled)
            root.after(4, root.quit)
            root.mainloop()
        assert not problems and ran == ["viva"] * 60
    finally:
        root.destroy()


def test_date_with_a_dot_stays_in_the_file_name() -> None:
    from srstudio.core.filenames import with_extension
    assert with_extension("Ofertas 24.12", ".pdf").name == "Ofertas 24.12.pdf"
    assert with_extension("Ofertas 24.12.pdf", ".pdf").name == "Ofertas 24.12.pdf"
    assert with_extension("Ofertas.png", ".pdf").name == "Ofertas.pdf"
    assert with_extension("Ofertas", ".srscene").name == "Ofertas.srscene"
    assert with_extension("Encarte S. Juliana", ".pdf").name == "Encarte S. Juliana.pdf"


def test_swapped_flyer_still_belongs_to_the_project(tmp_path, monkeypatch) -> None:
    """Trocar o layout ou abrir um encarte salvo: ao reabrir pelo SR Studio, é esse que aparece."""
    from srstudio.core.models import Product, StudioProject
    from srstudio.graphics2.autosave import AutosaveManager, source_autosave_root
    from srstudio.graphics2.model import GraphicsDocument, GraphicsPage
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.project_session import keep_link, project_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project
    monkeypatch.setenv("SR_STUDIO_G2_AUTOSAVE_ROOT", str(tmp_path / "auto"))
    project = StudioProject(name="Semana", products=[Product(original_name="ARROZ", price="19.90")])
    first = prepare_studio_project(project, tmp_path / "dados")
    before = load_package(first.package_path)
    swapped = GraphicsDocument(name="Outro", pages=[GraphicsPage(name="NOVO LAYOUT")])
    keep_link(swapped, before)
    os.utime(first.package_path, (1, 1))
    AutosaveManager(source_autosave_root(first.package_path)).save(swapped)
    again = prepare_studio_project(project, tmp_path / "dados")
    assert again.reused_session and load_package(again.package_path).pages[0].name == "NOVO LAYOUT"

    os.utime(first.package_path, (1, 1))  # trabalho que a versão antiga guardou no endereço da cópia
    swapped.pages[0].name = "FEITO DEPOIS DE SALVAR"
    AutosaveManager(source_autosave_root(tmp_path / "copia.srscene")).save(swapped)
    prepare_studio_project(project, tmp_path / "dados")
    assert load_package(first.package_path).pages[0].name == "FEITO DEPOIS DE SALVAR"

    monkeypatch.setenv("SR_GRAPHICS_ENGINE_2_BRIDGE", "1")
    monkeypatch.delenv("SR_GRAPHICS_ENGINE_2_SOURCE_PROJECT", raising=False)
    assert project_package(first.package_path) is None  # arquivo solto, aberto direto
    monkeypatch.setenv("SR_GRAPHICS_ENGINE_2_SOURCE_PROJECT", project.id)
    assert project_package(first.package_path) == first.package_path and project_package(tmp_path / "x.pptx") is None


def test_missing_photo_message_names_the_photo() -> None:
    from srstudio.graphics2.export_output import ExportValidationError, _raise_for_fatal_warnings
    from srstudio.graphics2.qt_renderer import RenderWarning
    warnings = [RenderWarning("IMAGE_NOT_LOCAL", r"Imagem indisponível para exportação: C:\Fotos\ARROZ.png"), RenderWarning("IMAGE_SOURCE_EMPTY", "Imagem sem origem local.")]
    with pytest.raises(ExportValidationError, match="ARROZ.png. Coloque a foto de novo"):
        _raise_for_fatal_warnings(warnings, strict_assets=True)


def test_work_closed_without_saving_is_offered_again(tmp_path) -> None:
    from srstudio.core.models import Product, StudioProject
    from srstudio.projects.session import ProjectSession
    from srstudio.projects.store import ProjectStore
    from srstudio.projects.unsaved import last_unsaved
    copies = tmp_path / "autosave"
    store = ProjectStore(copies)

    def close(project: StudioProject, age: int) -> Path:
        path = store.autosave(project)
        os.utime(path, (time.time() - age, time.time() - age))
        return path
    saved = StudioProject(name="Salvo", products=[Product(original_name="CAFE", price="10")])
    store.save(saved, tmp_path / "salvo.srproject")
    close(saved, 10)  # fechou já salvo
    close(StudioProject(name="Vazio"), 20)  # abriu e fechou
    work = StudioProject(name="Novo Projeto SR", products=[Product(original_name="ARROZ", price="19.90")])
    path = close(work, 86400)

    def look(current: str = ""):
        return last_unsaved(store.recovery_candidates(), [str(tmp_path / "salvo.srproject")], tmp_path / "encartes", current=current)
    found = look()
    assert (found.path, found.products, found.saved_as) == (path, 1, "")
    assert look(current=work.id) is None
    saved.products.append(Product(original_name="LEITE", price="5"))
    close(saved, 5)  # mudou depois de salvar
    assert (look().products, look().saved_as) == (2, str(tmp_path / "salvo.srproject"))
    close(work, 40 * 86400)
    assert look(current=saved.id) is None  # velho demais

    session = ProjectSession(work, store, copies)
    session.mark_unsaved()
    assert session.refresh_dirty()
    session.save(tmp_path / "trabalho.srproject")
    assert not session.refresh_dirty()


def test_printing_posters_does_not_erase_the_flyer(tmp_path) -> None:
    """Lista de cartazes importada no SR Studio não é motivo para recomeçar o encarte."""
    from test_sheet_update_beta97 import BLOCKS, _assembled, _changed, _codes, _project, _reopen, _sheet

    from srstudio.core.models import Page, Product, StudioProject
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.package import load_package, save_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project
    # O encarte veio do projeto, e depois entraram os cartazes.
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "a")
    save_package(router.session.document, package)
    listed = len(router.session.document.metadata["products"])
    project.products.append(Product(code="900", original_name="SABAO EM PO 1KG", price="12.90", metadata={"promotion_type": 1}))
    project.settings["poster_queues"] = {"promotion": [project.products[-1].id], "wholesale": []}
    prepared, router = _reopen(project, tmp_path / "a")
    document = router.session.document
    assert prepared.reused_session and len(_codes(router.session)) == 20
    assert not router.payload()["editor"]["sheet_waiting"] and len(document.metadata["products"]) == listed + 1
    # Tirar o produto dos cartazes tira também da lista do Estúdio; o encarte segue.
    project.products.pop()
    prepared, router = _reopen(project, tmp_path / "a")
    assert prepared.reused_session and len(_codes(router.session)) == 20

    # Outra lista de cartazes no lugar daquela: também não é "planilha nova" do encarte.
    project.products.append(Product(code="901", original_name="AMACIANTE 2L", price="9.90"))
    assert _reopen(project, tmp_path / "a")[0].reused_session
    project.products[-1] = Product(code="902", original_name="ESPONJA", price="1.90")
    prepared, router = _reopen(project, tmp_path / "a")
    names = {row["original_name"] for row in router.session.document.metadata["products"]}
    assert prepared.reused_session and not router.payload()["editor"]["sheet_waiting"] and "ESPONJA" in names and "AMACIANTE 2L" not in names

    # A planilha foi importada dentro do Estúdio: o projeto só conhece os cartazes.
    project = StudioProject(name="Semana", pages=[Page()], products=[Product(code="1", original_name="CAFE 500G", price="10")])
    prepared = prepare_studio_project(project, tmp_path / "b")
    router = ItemSlotCommandRouter(GraphicsSession(load_package(prepared.package_path)))
    assert router.dispatch({"name": "import_product_catalog", "path": str(_sheet(tmp_path / "b.xlsx", _changed(BLOCKS, 201, 4, 19.9)))}).ok
    assert router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original"}).ok
    save_package(router.session.document, prepared.package_path)
    project.products = [Product(code="2", original_name="LEITE 1L", price="5")]
    prepared, router = _reopen(project, tmp_path / "b")
    names = [row["original_name"] for row in router.session.document.metadata["products"]]
    assert prepared.reused_session and len(_codes(router.session)) == 20
    assert "LEITE 1L" in names and "CAFE 500G" not in names


def test_open_studio_is_found_after_the_program_restarts(tmp_path) -> None:
    from srstudio.core.models import Product, StudioProject
    from srstudio.graphics2.full_studio_bridge import remember_window, remembered_window
    from srstudio.graphics2.studio_bridge import offers_mark
    (tmp_path / "graphics2-bridge").mkdir()
    remember_window(tmp_path, "p1", 321, "marca")
    assert remembered_window(tmp_path, "p1") == (321, "marca") and remembered_window(tmp_path, "p2") is None
    (tmp_path / "graphics2-bridge" / "janela.json").write_text("{", encoding="utf-8")
    assert remembered_window(tmp_path, "p1") is None

    project = StudioProject(products=[Product(original_name="ARROZ", price="19.90")])
    mark = offers_mark(project)
    project.settings["poster_queues"] = {"promotion": []}
    project.products[0].metadata["render_at"] = "agora"
    assert offers_mark(project) == mark  # imprimir um cartaz não é lista nova
    project.products[0].price = Decimal("18.90")
    assert offers_mark(project) != mark


def test_opened_flyers_do_not_pile_up_on_the_disk(tmp_path) -> None:
    from srstudio.diagnostics.cache_care import prune_opened
    now = time.time()

    def folder(name: str, days: float) -> Path:
        place = tmp_path / name
        (place / "assets").mkdir(parents=True)
        (place / "assets" / "foto.png").write_bytes(b"x" * 1000)
        os.utime(place, (now - days * 86400,) * 2)
        return place
    old = [folder("runtime-g2/a", 8), folder("graphics2-bridge/cache/p", 9), folder("autosave-g2/r/recovered-assets/d", 31)]
    new = [folder("runtime-g2/b", 1), folder("autosave-g2/r/recovered-assets/e", 9)]
    flyer = tmp_path / "graphics2-bridge" / "encarte.srscene"
    flyer.write_bytes(b"encarte")
    os.utime(flyer, (now - 900 * 86400,) * 2)
    assert prune_opened(tmp_path, now=now) == 3000
    assert not any(place.exists() for place in old) and all(place.exists() for place in new) and flyer.exists()


def test_edited_photo_goes_back_to_the_original_after_reopening(tmp_path) -> None:
    from srstudio.graphics2.direct_edit import original_photo
    from srstudio.graphics2.model import GraphicsNode, NodeKind
    first, edited, again, other = (tmp_path / name for name in ("foto.png", "editada.png", "aberta-de-novo.png", "outra.png"))
    first.write_bytes(b"original")
    edited.write_bytes(b"editada")
    again.write_bytes(b"editada")
    other.write_bytes(b"trocada")
    node = GraphicsNode(kind=NodeKind.IMAGE, metadata={"photo_original": {"of": str(edited), "path": str(first)}})
    assert original_photo(node, str(edited)) == original_photo(node, str(again)) == str(first)
    assert original_photo(node, str(other)) == str(other)


@pytest.mark.parametrize("said, price", [("a picanha vai para 47,90", "47,90"), ("picanha por 47 e 90", "47,90"), ("picanha 47 reais", "47,00"),
                                         ("preço da picanha 47,5", "47,50"), ("picanha a 47", "47,00")])
def test_price_requests_the_way_people_say_them(tmp_path, said: str, price: str) -> None:
    from test_flyer_check_beta91 import _price, _slot
    from test_talk_beta97 import _flyer as spoken
    from test_talk_beta97 import _say
    router = spoken(tmp_path)
    found = _say(router, said)
    assert found["lines"][0]["ok"], found
    assert _price(*_slot(router.session, 2)) == price


def test_requests_with_two_products_and_loose_numbers(tmp_path) -> None:
    from test_talk_beta97 import _codes as placed
    from test_talk_beta97 import _flyer as spoken
    from test_talk_beta97 import _say
    router = spoken(tmp_path, left_out=())
    assert [line["ok"] for line in _say(router, "tira o fígado e a maminha")["lines"]] == [True, True] and not {"3", "8"} & placed(router.session)
    assert _say(router, "coloca a maminha de volta")["lines"][0]["ok"] and "8" in placed(router.session)
    assert not _say(router, "picanha 3")["lines"][0]["ok"]  # pode ser parte do nome
    assert _say(router, "costela a 20")["choices"], "duas costelas: pergunta qual"


@pytest.mark.parametrize("written, text", [
    ("SÁBADO 26/12", "26/12/2026"), ("QUINTA-FEIRA, 24/12 A DOMINGO 27/12", "24/12 A 27/12/2026"), ("SEXTA 25 A DOMINGO 27/12", "25 A 27/12/2026"),
    ("SEXTA 25/12 SÁBADO 26/12 DOMINGO 27/12", "25/12, 26/12, 27/12/2026"), ("QUINTA FILÉ SANJU 17/12/2026", "17/12/2026"),
    ("TERÇA 1/2 KG", ""), ("TERÇA VERDE 2/5", "")])
def test_weekday_next_to_the_date(written: str, text: str) -> None:
    from datetime import date

    from srstudio.core.promo_dates import read_period
    assert read_period(written, today=date(2026, 12, 24)) == text


def test_flyer_replaced_by_another_promotion_can_come_back(tmp_path) -> None:
    from test_sheet_update_beta97 import BLOCKS, _assembled, _project, _reopen, _row, _sheet

    from srstudio.graphics2.package import load_package, save_package
    from srstudio.graphics2.project_session import STARTED_OVER, replaced_flyer
    from srstudio.posters.importers import PromotionWorkbookImporter
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "data")
    save_package(router.session.document, package)
    kept = [page.name for page in router.session.document.pages]
    other = (("OFERTA DAS CARNES SANJU 20/12/2026", BLOCKS[0][1], [_row(0, 900 + i, f"PICANHA {i}", 70 + i) for i in range(5)]),)
    project.products = PromotionWorkbookImporter().import_file(_sheet(tmp_path / "c.xlsx", other)).products
    prepared, router = _reopen(project, tmp_path / "data")
    assert not prepared.reused_session and router.session.document.metadata[STARTED_OVER]
    assert [page.name for page in load_package(replaced_flyer(package)).pages] == kept
    # Ainda em branco, a lista muda de novo: o encarte guardado não é trocado por um vazio.
    project.products = PromotionWorkbookImporter().import_file(_sheet(tmp_path / "a.xlsx")).products
    _reopen(project, tmp_path / "data")
    assert [page.name for page in load_package(replaced_flyer(package)).pages] == kept


def test_price_changed_in_the_shell_waits_for_a_decision(tmp_path) -> None:
    """Metade do encarte saiu do projeto e um preço mudou: o encarte fica, e o preço aparece em "Planilha mudou"."""
    from test_sheet_update_beta97 import _assembled, _project, _reopen, _sheet

    from srstudio.graphics2.package import save_package
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "data")
    save_package(router.session.document, package)
    project.products = project.products[:12]
    project.products[0].price = Decimal("1.23")
    prepared, router = _reopen(project, tmp_path / "data")
    assert prepared.reused_session and router.payload()["editor"]["sheet_waiting"]
    seen = router.dispatch({"name": "preview_sheet_update"})
    assert seen.ok and len(seen.payload["changes"]) == 1, seen.message


def test_loose_text_box_grows_with_the_words() -> None:
    """A caixa fixa cortava a frase na página e no papel."""
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    key = router.dispatch({"name": "add_text", "text": "Seu texto", "x": 370, "y": 600, "width": 340, "height": 80}).payload["node_id"]
    box = lambda: (session.page.nodes[key].transform.width, session.page.nodes[key].transform.height)  # noqa: E731
    assert box() == (340, 80)
    router.dispatch({"name": "edit_text", "node_id": key, "text": "OFERTAS VÁLIDAS ENQUANTO DURAR O ESTOQUE DAS NOSSAS LOJAS"})
    place = session.page.nodes[key].transform
    assert place.width > 900 and place.x >= 0 and place.x + place.width <= session.page.width and place.height > 80
    router.dispatch({"name": "undo"})
    assert box() == (340, 80) and session.page.nodes[key].text == "Seu texto"
    session.page.nodes[key].transform.width = 200  # a pessoa estreitou: a largura é dela, só a altura acompanha
    router.dispatch({"name": "edit_text", "node_id": key, "text": "OFERTAS VÁLIDAS ENQUANTO DURAR O ESTOQUE"})
    assert box()[0] == 200 and box()[1] > 200


def test_new_text_is_born_in_front_of_the_offers(tmp_path) -> None:
    router = GraphicsCommandRouter(_flyer(4))
    page = router.session.page
    front = max(node.z_index for node in page.nodes.values() if node.z_index < 900)
    for name in ("add_text", "add_rect"):
        key = router.dispatch({"name": name}).payload["node_id"]
        assert router.session.page.nodes[key].z_index > front
    assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
    assert key not in router.session.page.nodes


def test_name_written_on_the_page_fits_the_card(tmp_path) -> None:
    """O nome maior saía cortado dos dois lados na tela e por cima do vizinho no papel."""
    from test_sheet_update_beta97 import _built, _sheet, _slot

    from srstudio.graphics2.reference_flyers import text_width_em
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    page, slot = _slot(session, 300)
    session.document.active_page_id = page.id
    key = slot.node_by_role["name"]

    def ink() -> float:
        node = session.page.nodes[key]
        return max(text_width_em(line) for line in node.text.split("\n")) * node.style["font_size"]
    others = {node.id: node.text for node in page.nodes.values() if node.id != key}
    about = dict(slot.metadata["product_snapshot"])
    old = session.page.nodes[key].text
    router.dispatch({"name": "edit_text", "node_id": key, "text": "Desinfetante Pinho Sol Limão Leve 1,5 Litro Pague 1 Litro"})
    node = session.page.nodes[key]
    assert node.text.replace("\n", " ") == "Desinfetante Pinho Sol Limão Leve 1,5 Litro Pague 1 Litro"
    assert ink() <= node.transform.width and "\n" in node.text
    assert {item.id: item.text for item in session.page.nodes.values() if item.id != key} == others
    assert session.page.slots[slot.id].metadata["product_snapshot"] == about  # o produto da planilha continua o mesmo
    router.dispatch({"name": "edit_text", "node_id": key, "text": "PINHO SOL\n1,5 LITRO"})
    assert session.page.nodes[key].text == "PINHO SOL\n1,5 LITRO" and ink() <= session.page.nodes[key].transform.width
    router.dispatch({"name": "undo"})
    router.dispatch({"name": "undo"})
    assert session.page.nodes[key].text == old


def test_new_text_can_be_read_on_dark_art() -> None:
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument, GraphicsNode, NodeKind, Transform
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    router = ItemSlotCommandRouter(session)
    session.document.metadata["products"] = [{"id": "1", "code": "1", "name": "PICANHA", "price": "59.90", "unit": "KG"}]
    router.dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "24/12/2026", "model": "original"})
    session.page.add_node(GraphicsNode(kind=NodeKind.RECT, name="claro", z_index=50, transform=Transform(x=0, y=1100, width=1080, height=250), style={"fill": "#FFF4D6"}))

    def color(y: float) -> str:
        made = router.dispatch({"name": "add_text", "text": "Texto", "x": 420, "y": y, "width": 240, "height": 72})
        return str(session.page.nodes[made.payload["node_id"]].style.get("color") or "")
    assert color(430) == "#FFFFFF" and color(1180) == ""


def test_date_typed_on_the_page_is_the_date_of_the_page() -> None:
    """Trocar a campanha trazia de volta a data velha, e a Conferência e a TV não ficavam sabendo da nova."""
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    for campaign in ("quinta-file", "limpeza"):
        session = GraphicsSession(GraphicsDocument())
        router = ItemSlotCommandRouter(session)
        session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": 5.9 + n, "unit": "UN"} for n in range(6)]
        router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "24/12/2026", "model": "original"})

        def find(words: str):
            return [node for node in session.page.nodes.values() if words in str(node.text or "")]
        router.dispatch({"name": "edit_text", "node_id": find("24/12/2026")[0].id, "text": "26 A 31/12/2026"})
        assert find("26 A 31/12/2026") and not find("24/12/2026") and session.page.metadata["campaign_date_display"] == "26 A 31/12/2026"
        city = find("JULIANA")[0].id
        router.dispatch({"name": "edit_text", "node_id": city, "text": "SÓ NA LOJA DE NOVA PONTE"})
        assert session.page.nodes[city].text == "SÓ NA LOJA DE NOVA PONTE"
        router.dispatch({"name": "change_campaign", "campaign_id": "terca-verde"})
        assert find("26 A 31/12/2026") and not find("24/12/2026") and find("NOVA PONTE") and not find("JULIANA")
        for _ in range(3):
            router.dispatch({"name": "undo"})
        assert find("24/12/2026") and find("JULIANA")
        # Data que a pessoa pôs em outro lugar da página continua lá.
        node = find("24/12/2026")[0]
        router.dispatch({"name": "move", "node_ids": [node.id], "dx": 60, "dy": 40})
        moved = session.page.nodes[node.id].transform
        router.dispatch({"name": "edit_text", "node_id": node.id, "text": "25/12/2026"})
        assert session.page.nodes[node.id].text == "25/12/2026" and session.page.metadata["campaign_date_display"] == "25/12/2026"
        assert (session.page.nodes[node.id].transform.x, session.page.nodes[node.id].transform.y) == (moved.x, moved.y)


def test_unit_typed_on_the_page_survives_a_new_arrangement() -> None:
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    router = ItemSlotCommandRouter(session)
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": 5.9 + n, "unit": "UN"} for n in range(6)]
    router.dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "24/12/2026", "model": "original"})

    def slot_of(product: str):
        return next(slot for slot in session.page.slots.values() if slot.product_id == product)

    def unit(product: str) -> str:
        return session.page.nodes[slot_of(product).node_by_role["unit"]].text
    router.dispatch({"name": "edit_text", "node_id": slot_of("1").node_by_role["unit"], "text": "CX"})
    router.dispatch({"name": "remove_from_page", "slot_id": slot_of("4").id})
    assert unit("1") == "CX" and unit("2") == "CADA"
    router.dispatch({"name": "change_campaign", "campaign_id": "terca-verde"})
    assert unit("1") == "CX" and unit("2") == "CADA"


def test_look_chosen_by_hand_stays_with_the_offer() -> None:
    """Tirar um produto da página, ou só mudar o preço, apagava a cor, o efeito e a transparência escolhidos nas ofertas."""
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    for campaign in ("quinta-file", "limpeza"):
        session = GraphicsSession(GraphicsDocument())
        router = ItemSlotCommandRouter(session)
        session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": 5.9 + n, "unit": "UN"} for n in range(6)]
        router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "24/12/2026", "model": "original"})

        def part(product: str, role: str):
            slot = next(slot for slot in session.page.slots.values() if slot.product_id == product)
            return session.page.nodes.get(str(slot.node_by_role.get(role) or ""))
        plain = part("1", "price_reais").style["color"]
        for role in ("name", "price_reais"):
            router.dispatch({"name": "select", "node_id": part("1", role).id})
            router.dispatch({"name": "text_style", "color": "#00FF00"})
            router.dispatch({"name": "set_effects", "effects": {"shadow": {"on": True}}})
            router.dispatch({"name": "set_opacity", "opacity": .5})
        router.dispatch({"name": "select", "node_id": part("2", "unit").id})
        router.dispatch({"name": "delete"})

        def worn(product: str) -> bool:
            return all((node := part(product, role)).style["color"] == "#00FF00" and node.style.get("effects") and node.opacity == .5 for role in ("name", "price_reais"))
        assert worn("1")
        router.dispatch({"name": "update_product_data", "product_id": "1", "changes": {"price": "3,33"}, "cascade": True})
        assert worn("1") and part("1", "price_reais").text == "3"
        gone = next(slot.id for slot in session.page.slots.values() if slot.product_id == "4")
        router.dispatch({"name": "remove_from_page", "slot_id": gone})
        assert worn("1") and part("2", "unit") is None and part("3", "unit") is not None
        assert part("3", "price_reais").style["color"] == part("5", "price_reais").style["color"] != "#00FF00"
        router.dispatch({"name": "change_campaign", "campaign_id": "terca-verde"})
        assert part("1", "price_reais").style["color"] != "#00FF00" and part("1", "price_reais").style.get("effects")  # a cor era da arte antiga; o efeito fica
        while part("1", "price_reais").style["color"] != plain or part("1", "price_reais").style.get("effects"):
            assert router.dispatch({"name": "undo"}).changed
