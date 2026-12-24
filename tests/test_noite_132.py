"""Beta 1.32: o preço impresso é sempre o da planilha, igual no cartaz e no encarte."""
from __future__ import annotations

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
