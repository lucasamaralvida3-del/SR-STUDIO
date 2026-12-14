from datetime import date
from http.client import HTTPConnection
import json
import sqlite3
from contextlib import closing
from threading import Thread
from uuid import uuid4

import pytest
from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter

from srstudio.core.models import Product, StudioProject
from srstudio.mobile.catalog import PosterCatalog, retain_other_campaigns, validity_bounds
from srstudio.mobile.printing import prepare_pdf
from srstudio.mobile.receiver import RequestServer
from srstudio.mobile.requests import CatalogSelection, InvalidRequest, PosterRequest, RequestStore
from srstudio.posters import PosterBatchResult, PosterKind
from srstudio.posters.importers import PromotionWorkbookImporter
from srstudio.projects.store import ProjectStore


def promotion(name="SABÃO 1KG", title="SEGUNDA DA LIMPEZA SANJU", validity="14 A 15/12/2026"):
    return Product(original_name=name, campaign=title, validity=validity, price="9,99", code="123", unit="UN")


def wholesale(name, price="19,90"):
    return Product(original_name=name, retail_price="22,90", wholesale_price=price, quantity="6", unit="À LATA")


def set_queue(project, kind, products):
    queues = project.settings.setdefault("poster_queues", {})
    old = set(queues.get(kind.value, []))
    project.products = [p for p in project.products if p.id not in old] + products
    queues[kind.value] = [p.id for p in products]


@pytest.mark.parametrize(("text", "expected"), [
    ("14 a 15/12/2026", (date(2026, 12, 14), date(2026, 12, 15))),
    ("31/12 a 02/01/2027", (date(2026, 12, 31), date(2027, 1, 2))),
    ("31/12/2026 a 02/01/2027", (date(2026, 12, 31), date(2027, 1, 2))),
    ("14/12/2026", (date(2026, 12, 14), date(2026, 12, 14))),
    ("31 a 32/12/2026", None),
    ("15 a 14/12/2026", None),
    ("", None),
])
def test_catalog_recognizes_real_promotion_validity(text, expected):
    assert validity_bounds(text) == expected


def test_excel_import_keeps_campaign_title_and_club_items_together(tmp_path):
    source = tmp_path / "promocoes.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.append(["SEGUNDA DA LIMPEZA SANJU 14 a 15/12/2026"])
    sheet.append(["CÓDIGO", "PRODUTO", "PROMOÇÃO", "CLUBE"])
    sheet.append(["987", "SABÃO EM PÓ 1 KG", 8.99, None])
    sheet.append(["876", "DETERGENTE 500 ML", None, 3.99])
    book.save(source)

    imported = PromotionWorkbookImporter().import_file(source)
    assert not imported.errors
    assert len(imported.products) == 2
    project = StudioProject()
    set_queue(project, PosterKind.PROMOTION, imported.products)
    catalog = PosterCatalog()
    catalog.refresh(project, date(2026, 12, 13))
    for day in (14, 15):
        groups = catalog.public(PosterKind.PROMOTION, date(2026, 12, day))["campaigns"]
        assert [row["name"] for row in groups] == ["SEGUNDA DA LIMPEZA SANJU"]
        assert groups[0]["validity"] == "14/12/2026 a 15/12/2026"
        assert any(item["club"] for item in groups[0]["items"])
        assert len(groups[0]["items"]) == 2
    for day in (13, 16):
        assert catalog.public(PosterKind.PROMOTION, date(2026, 12, day)) == {"campaigns": []}


def test_importing_another_campaign_keeps_active_campaigns_and_reimport_replaces_matching_rows(tmp_path):
    project = StudioProject()
    monday = promotion()
    tuesday = promotion(name="PASTA", title="HIGIENE", validity="15 A 17/12/2026")
    revised = promotion(name="SABÃO EM PÓ")
    today = date(2026, 12, 15)
    set_queue(project, PosterKind.PROMOTION, [monday])
    retain_other_campaigns(project, [tuesday], today)
    set_queue(project, PosterKind.PROMOTION, [tuesday])
    retain_other_campaigns(project, [revised], today)
    set_queue(project, PosterKind.PROMOTION, [revised])
    store = ProjectStore(tmp_path / "autosave")
    reloaded = store.load(store.save(project, tmp_path / "loja.srproject"))
    catalog = PosterCatalog()
    catalog.refresh(reloaded, today)
    active = catalog.public(PosterKind.PROMOTION, today)["campaigns"]
    assert {item["name"] for group in active for item in group["items"]} == {"PASTA", "SABÃO EM PÓ"}
    assert [group["name"] for group in catalog.public(PosterKind.PROMOTION, date(2026, 12, 16))["campaigns"]] == ["HIGIENE"]


def test_catalog_http_batch_keeps_copies_and_rejects_stale_selection_but_accepts_retry(tmp_path):
    project = StudioProject()
    products = [wholesale("SUCO UVA"), wholesale("SUCO LARANJA")]
    products[0].metadata["cost"] = "10.00"
    set_queue(project, PosterKind.WHOLESALE, products)
    catalog = PosterCatalog()
    catalog.refresh(project)
    store = RequestStore(tmp_path / "requests.sqlite3")
    server = RequestServer(("127.0.0.1", 0), store, "test-code", catalog)
    thread = Thread(target=server.serve_forever)
    thread.start()

    def call(method, path, data=None, token="test-code"):
        client = HTTPConnection(*server.server_address, timeout=8)
        try:
            client.request(method, path, json.dumps(data) if data is not None else None, {
                "Authorization": f"Bearer {token}", "Content-Type": "application/json",
            })
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    try:
        path = "/v1/poster-catalog/wholesale"
        assert call("GET", path, token="errado")[0] == 401
        status, body = call("GET", path)
        assert status == 200
        assert [item["minimum"] for item in body["items"]] == ["6", "6"]
        assert all("cost" not in item for item in body["items"])
        products[0].metadata["render_state"] = "ERRO"
        catalog.refresh(project)
        assert call("GET", path) == (status, body)
        items = [{"id": item["id"], "copies": copies} for item, copies in zip(body["items"], (2, 3))]
        order = {"id": str(uuid4()), "requester": "Mariana", "items": items}
        assert call("POST", "/v1/poster-requests", order)[0] == 201
        with closing(sqlite3.connect(store.path)) as previous_beta:
            assert not previous_beta.execute("SELECT * FROM requests").fetchall()
        row = store.list()[0]
        request = PosterRequest(row["id"], json.loads(row["form"]))
        assert row["status"] == "pending"
        assert [(p.name, p.quantity, p.unit, copies) for p, copies in request.products_with_copies()] == [
            ("SUCO UVA", "6", "À LATA", 2), ("SUCO LARANJA", "6", "À LATA", 3)
        ]
        assert not store.reserve_print(request.id)
        assert store.approve(request.id)
        set_queue(project, PosterKind.WHOLESALE, [wholesale("SUCO NOVO")])
        catalog.refresh(project)
        assert call("POST", "/v1/poster-requests", {**order, "id": str(uuid4())})[0] == 409
        assert call("POST", "/v1/poster-requests", order) == (200, {"id": request.id, "status": "approved"})
        assert len(store.list()) == 1
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_copy_counts_duplicate_the_corresponding_pages_without_rendering_more_products(tmp_path, monkeypatch):
    import srstudio.mobile.printing as printing

    products = [promotion("SABÃO"), promotion("DETERGENTE")]
    request = PosterRequest(str(uuid4()), {
        "kind": "promotion",
        "items": [{"product": item.to_dict(), "copies": copies} for item, copies in zip(products, (2, 3))],
    })

    def generate(self, selected, template, pdf):
        assert [p.id for p in selected] == [p.id for p in products]
        writer = PdfWriter()
        writer.add_blank_page(width=105, height=180)
        writer.add_blank_page(width=245, height=180)
        writer.write(pdf)
        return PosterBatchResult(generated=2)

    monkeypatch.setattr(printing.SRPrintPosterService, "generate_pdf", generate)
    result = tmp_path / "cartazes.pdf"
    prepare_pdf(request, result)
    assert [float(page.mediabox.width) for page in PdfReader(result).pages] == [105, 105, 245, 245, 245]


@pytest.mark.parametrize("copies", [0, 101, -1, "2", True])
def test_batch_rejects_invalid_copy_counts(copies):
    with pytest.raises(InvalidRequest):
        CatalogSelection.parse({"id": str(uuid4()), "requester": "Mariana", "items": [{"id": "a" * 24, "copies": copies}]})


def test_promotion_can_use_an_excel_date_in_validade_column(tmp_path):
    source = tmp_path / "ofertas.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.append(["QUARTA DA FEIRA SANJU"])
    sheet.append(["PRODUTO", "PROMOÇÃO", "VALIDADE"])
    sheet.append(["BANANA", 5.99, date(2026, 12, 16)])
    book.save(source)

    imported = PromotionWorkbookImporter().import_file(source)
    assert imported.products[0].validity == "16/12/2026"
