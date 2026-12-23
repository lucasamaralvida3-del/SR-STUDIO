"""Beta 1.23: datas inteiras, avisos na importação, colunas com outro nome, histórico de preço e a própria senha."""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio import access
from srstudio.app.columns_window import choices_problem
from srstudio.core.models import Product, StudioProject
from srstudio.core.promo_dates import find_period, looks_like_date, read_period
from srstudio.diagnostics import error_log
from srstudio.diagnostics.day_panel import day_items, search_past
from srstudio.graphics2.catalog_identity import sheet_context
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.importers.columns import explain, is_total_row, learn, learned, price_problem
from srstudio.importers.excel.reader import ExcelImporter
from srstudio.importers.pipeline import UnifiedImportPipeline
from srstudio.mobile.catalog import validity_bounds
from srstudio.posters.importers import PromotionWorkbookImporter
from srstudio.products.database import ProductDatabase
from srstudio.products.offers import dearer, history_line, past_offers
from srstudio.products.sync import ProductKnowledgeSync

TODAY = date(2026, 12, 22)
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def own_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("SR_STUDIO_COLUMNS", str(tmp_path / "colunas.json"))


def _sheet(tmp_path: Path, rows, name: str = "lista.xlsx") -> Path:
    book = Workbook()
    book.active.title = "OFERTAS"
    for row in rows:
        book.active.append(row)
    book.save(tmp_path / name)
    return tmp_path / name


# ---- Datas ---------------------------------------------------------------------
@pytest.mark.parametrize(("written", "read", "start", "end"), [
    ("OFERTA TERÇA VERDE 31/12/2026", "31/12/2026", date(2026, 12, 31), date(2026, 12, 31)),
    ("16 A 18/12/2026", "16 A 18/12/2026", date(2026, 12, 16), date(2026, 12, 18)),
    ("30 E 31/12/2026", "30 E 31/12/2026", date(2026, 12, 30), date(2026, 12, 31)),
    ("30, 31/12 E 01/01/2027", "30, 31/12 E 01/01/2027", date(2026, 12, 30), date(2027, 1, 1)),
    ("30-31/12/2026", "30 A 31/12/2026", date(2026, 12, 30), date(2026, 12, 31)),
    ("28/12 A 02/01/2027", "28/12 A 02/01/2027", date(2026, 12, 28), date(2027, 1, 2)),
    ("28 A 02/01/2027", "28 A 02/01/2027", date(2026, 12, 28), date(2027, 1, 2)),
    ("31/12/26", "31/12/2026", date(2026, 12, 31), date(2026, 12, 31)),
    ("28.12.2026", "28/12/2026", date(2026, 12, 28), date(2026, 12, 28)),
    ("OFERTA_SANJU_15-12-2026", "15/12/2026", date(2026, 12, 15), date(2026, 12, 15)),
    ("DIA 31/12", "31/12/2026", date(2026, 12, 31), date(2026, 12, 31)),
    ("VÁLIDO ATÉ 02/01", "02/01/2027", date(2027, 1, 2), date(2027, 1, 2)),
    ("DE 28 DE DEZEMBRO A 2 DE JANEIRO", "28/12 A 02/01/2027", date(2026, 12, 28), date(2027, 1, 2)),
    ("2026-12-22 00:00:00", "22/12/2026", date(2026, 12, 22), date(2026, 12, 22)),
])
def test_a_date_is_read_whole(written, read, start, end) -> None:
    found = find_period(written, today=TODAY)
    assert found is not None and (found.text, found.start, found.end) == (read, start, end)
    assert find_period(found.text, today=TODAY).text == read  # ler de novo o que foi impresso dá no mesmo


@pytest.mark.parametrize("text", ["", "abc 99/99", "31/02/2026", "ARROZ 1/2 KG", "OFERTA ARROZ 1/2 KG", "PRODUTO 10 A 20 KG", "12/2026", "5,99", "COCA 2 E 3/12", None])
def test_what_is_not_a_date_stays_out(text) -> None:
    assert read_period(text, today=TODAY) == ""


def test_posters_studio_and_phone_agree_on_the_date() -> None:
    title = "OFERTA QUARTA CAFÉ COM PÃO SANJU 30, 31/12 E 01/01/2027"
    assert PromotionWorkbookImporter.period_from(title) == sheet_context(title)["period"] == "30, 31/12 E 01/01/2027"
    assert validity_bounds("30, 31/12 E 01/01/2027") == (date(2026, 12, 30), date(2027, 1, 1))
    assert PromotionWorkbookImporter.clean_campaign_title(title) == "OFERTA QUARTA CAFÉ COM PÃO!!"
    assert PromotionWorkbookImporter.clean_campaign_title("QUINTA FILÉ DIA 31/12") == "QUINTA FILÉ!!"
    assert looks_like_date("VALIDADE 45/13") and not looks_like_date("TERÇA VERDE")


def test_file_date_inside_the_period_is_not_a_conflict(tmp_path) -> None:
    rows = [["OFERTAS 30 E 31/12/2026"], ["PRODUTO", "PROMOÇÃO", "ENTRADA"], ["ARROZ 5KG", 24.9, "UN"]]
    good = PromotionWorkbookImporter().import_file(_sheet(tmp_path, rows, "OFERTAS 31-12-2026.xlsx"))
    assert not good.errors and good.products[0].validity == "30 E 31/12/2026"
    assert PromotionWorkbookImporter().import_file(_sheet(tmp_path, rows, "OFERTAS 05-01-2027.xlsx")).errors


def test_studio_refuses_a_date_that_does_not_exist() -> None:
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    refused = router.dispatch({"name": "set_flyer_date", "value": "abc 99/99"})
    assert not refused.ok and "não é uma data" in refused.message
    assert not router.dispatch({"name": "set_flyer_date", "value": "  "}).ok
    for value in ("31/12/2026", "30 E 31/12/2026", "SOMENTE HOJE"):
        assert router.dispatch({"name": "set_flyer_date", "value": value}).ok


# ---- Importação ------------------------------------------------------------------
def test_product_without_price_is_announced(tmp_path) -> None:
    result = PromotionWorkbookImporter().import_file(_sheet(tmp_path, [
        ["OFERTAS TERÇA VERDE 22/12/2026"], ["CÓDIGO", "PRODUTO", "PROMOÇÃO", "CLUBE", "ENTRADA"], [1, "ARROZ 5KG", 24.9, None, "UN"], [2, "SEM PRECO", None, None, "UN"],
        [3, "ZERO", 0, None, "UN"], [4, "ERRO", "#N/D", None, "UN"], [None, "TOTAL", 50, None, None], [None, "CERVEJAS", None, None, None], [5, "TOMATE", 4.99, -1, "KG"]]))
    assert [product.name for product in result.products] == ["ARROZ 5KG", "TOMATE"] and not result.errors
    assert len(result.left_out) == 3 and result.warnings[0].startswith("3 produtos ficaram FORA dos cartazes")
    said = "\n".join(result.warnings)
    assert "SEM PRECO" in said and "ZERO: a PROMOÇÃO vale zero" in said and "#N/D" in said and "TOMATE: o preço do CLUBE tem valor negativo" in said
    assert "TOTAL" not in said and "CERVEJAS" not in said


def test_studio_sheet_warns_and_keeps_the_date_cell(tmp_path) -> None:
    path = _sheet(tmp_path, [["PRODUTO", "PREÇO", "VALIDADE"], ["ARROZ 5KG", "R$ 24,90", datetime(2026, 12, 22)], ["ERRO", "#N/D", None], ["NEG", -5, None], ["TOTAL", 50, None]])
    project = StudioProject()
    summary = UnifiedImportPipeline().import_file(path, project)
    assert [(product.name, product.price) for product in project.products] == [("ARROZ 5KG", Decimal("24.90")), ("ERRO", None), ("NEG", None)]
    assert project.products[0].validity == "22/12/2026"
    assert any("#N/D" in text for text in summary.warnings) and any("negativo" in text for text in summary.warnings)
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    result = router.dispatch({"name": "import_product_catalog", "path": str(path)})
    assert result.ok and len(result.payload["unread_prices"]) == 2 and "não li ERRO" in result.message


@pytest.mark.parametrize(("value", "bad"), [(9.9, False), ("R$ 1.299,90", False), ("7,49/kg", False), (None, False), ("-", False), (0, True), ("-3", True), ("#REF!", True), ("a combinar", True)])
def test_price_problem(value, bad) -> None:
    assert bool(price_problem(value)) is bad


def test_total_row_only_without_a_code() -> None:
    assert is_total_row("Total geral") and is_total_row("TOTAL") and not is_total_row("TOTAL", "55") and not is_total_row("SABÃO TOTAL 1KG")


def test_posters_accept_the_same_names_as_the_studio(tmp_path) -> None:
    result = PromotionWorkbookImporter().import_file(_sheet(tmp_path, [["OFERTAS 22/12/2026"], ["DESCRIÇÃO", "PREÇO", "UNIDADE"], ["ARROZ 5KG", 24.9, "UN"]]))
    assert [(product.name, product.price, product.validity) for product in result.products] == [("ARROZ 5KG", Decimal("24.9"), "22/12/2026")]


def test_support_tabs_never_become_offers(tmp_path) -> None:
    book = Workbook()
    book.active.title = "OFERTAS"
    for row in (["OFERTAS 22/12/2026"], ["PRODUTO", "PROMOÇÃO", "ENTRADA"], ["ARROZ 5KG", 24.9, "UN"]):
        book.active.append(row)
    other = book.create_sheet("ERP")
    for row in (["CÓDIGO", "DESCRIÇÃO", "PREÇO"], [1, "LEITE 1L", 3.99]):
        other.append(row)
    book.save(tmp_path / "duas.xlsx")
    assert [product.name for product in PromotionWorkbookImporter().import_file(tmp_path / "duas.xlsx").products] == ["ARROZ 5KG"]


def test_unknown_columns_are_shown_and_learned_once(tmp_path) -> None:
    path = _sheet(tmp_path, [["OFERTAS 22/12/2026"], ["ARTIGO", "LEVA POR", "TIPO"], ["ARROZ 5KG", 24.9, "UN"]])
    first = PromotionWorkbookImporter().import_file(path)
    assert first.errors and first.unknown is not None and first.unknown.headers == ("ARTIGO", "LEVA POR", "TIPO") and first.unknown.row == 2
    assert "ARTIGO, LEVA POR, TIPO" in explain(first.unknown) and "ARTIGO" in first.errors[0]
    assert ExcelImporter().import_file(path).unknown.headers == first.unknown.headers
    assert choices_problem({"name": "ARTIGO"}) and choices_problem({"promo_price": "X"}) and choices_problem({"name": "A", "promo_price": "A"})
    choice = {"name": "ARTIGO", "promo_price": "LEVA POR", "unit": "TIPO"}
    assert choices_problem(choice) == ""
    learn(choice)
    assert learned() == {"ARTIGO": "name", "LEVA POR": "promo_price", "TIPO": "unit"}
    assert PromotionWorkbookImporter().import_file(path).products[0].price == Decimal("24.9")
    assert ExcelImporter().import_file(path).products[0]["name"] == "ARROZ 5KG"


# ---- Histórico de preço ------------------------------------------------------------
def _week(price, validity: str, club=None, campaign: str = "TERÇA VERDE!!") -> StudioProject:
    project = StudioProject()
    project.products = [Product(code="10", original_name="TOMATE", price=price, app_price=club, unit="KG", validity=validity, campaign=campaign)]
    return project


def test_history_answers_the_last_price_and_the_rises(tmp_path) -> None:
    database = ProductDatabase(tmp_path / "produtos.sqlite3")
    sync = ProductKnowledgeSync(database)
    for price, validity in (("9.90", "08/12/2026"), ("8.99", "15/12/2026"), ("8.99", "15/12/2026")):
        sync.sync_project(_week(price, validity))
    now = _week("10.49", "22/12/2026").products
    assert [(rise.name, rise.before, rise.now) for rise in dearer(database, now)] == [("TOMATE", Decimal("8.99"), Decimal("10.49"))]
    sync.sync_project(_week("10.49", "22/12/2026"))
    offers = past_offers(database, now[0])
    assert [str(offer.price) for offer in offers] == ["8.99", "9.90"] and offers[0].campaign == "TERÇA VERDE"
    assert history_line(offers) == "Ofertas anteriores: 15/12 R$ 8,99 · 08/12 R$ 9,90" and history_line([]) == ""
    assert not dearer(database, _week("10.49", "29/12/2026", club="8.50").products)  # no Clube ficou mais barato


def test_wholesale_prices_do_not_mix_with_offers(tmp_path) -> None:
    database = ProductDatabase(tmp_path / "produtos.sqlite3")
    project = _week("5.00", "")
    project.products[0].metadata["poster_kind"] = "wholesale"
    ProductKnowledgeSync(database).sync_project(project)
    assert past_offers(database, _week("9.90", "22/12/2026").products[0]) == []


def test_old_history_gets_the_new_columns(tmp_path) -> None:
    import sqlite3
    path = tmp_path / "antigo.sqlite3"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE price_history(id INTEGER PRIMARY KEY AUTOINCREMENT, product_key TEXT NOT NULL, price TEXT NOT NULL, campaign TEXT, recorded_at TEXT NOT NULL)")
        con.execute("INSERT INTO price_history(product_key,price,campaign,recorded_at) VALUES('10','7.50','Promoção','2026-12-01T10:00:00')")
        con.execute("INSERT INTO price_history(product_key,price,campaign,recorded_at) VALUES('10','6.00','Atacado','2026-12-02T10:00:00')")
    offers = past_offers(ProductDatabase(path), _week("9.90", "22/12/2026").products[0])
    assert [(str(offer.price), offer.campaign) for offer in offers] == [("7.50", "")]


def test_lookup_reaches_older_sheets_and_the_day_panel_tells_the_rises(tmp_path) -> None:
    database = ProductDatabase(tmp_path / "produtos.sqlite3")
    ProductKnowledgeSync(database).sync_project(_week("8.99", "15/12/2026"))
    rows = search_past(database, "tomate", [])
    assert [(row.product.name, row.origin, str(row.main)) for row in rows] == [("TOMATE", "Já foi oferta", "8.99")]
    assert search_past(database, "tomate", rows) == []
    items = day_items(promotions=[Product(original_name="X", price="1")], wholesale=[], today=TODAY, dearer=[{"name": "TOMATE", "before": "8.99", "now": "10.49"}])
    row = next(item for item in items if item.key == "dearer")
    assert row.title == "1 oferta mais cara que da última vez" and "de 8,99 para 10,49" in row.detail


# ---- A própria senha -----------------------------------------------------------------
def test_first_use_flag_comes_from_the_server_and_is_not_kept_offline(tmp_path) -> None:
    door = access.Door(tmp_path / "acesso.json")
    person = door.enter("ana", "1234", lambda _data: {"username": "ana", "display_name": "Ana", "role": "operator", "given_pin": True})
    assert person.given_pin and not door.offline("ana", "1234").given_pin


def test_changing_the_password_checks_before_asking_the_server(tmp_path) -> None:
    door, sent = access.Door(tmp_path / "acesso.json"), []
    person = access.Person("ana", "Ana", "operator")
    door.remember(person, "1234")
    for new, again in (("12", "12"), ("abcd", "abcd"), ("5678", "5679"), ("1234", "1234")):
        with pytest.raises(ValueError):
            door.change_pin(person, "1234", new, again, sent.append)
    assert not sent
    door.change_pin(person, "1234", "5678", "5678", sent.append)
    assert sent == [{"username": "ana", "password": "1234", "new_password": "5678"}]
    assert door.offline("ana", "5678").username == "ana"
    with pytest.raises(ValueError):
        door.offline("ana", "1234")
    kept = (tmp_path / "acesso.json").read_text(encoding="utf-8")
    assert "5678" not in json.loads(kept)["known"]["ana"]["seal"][:4] and '"5678"' not in kept


def test_server_not_updated_yet_says_so(monkeypatch) -> None:
    """O PC pode atualizar antes do servidor da loja: a recusa explica isso em vez de parecer defeito."""
    import io
    from urllib.error import HTTPError

    from srstudio.mobile import cloud

    class Opener:
        def open(self, *_args, **_kwargs):
            raise HTTPError("x", 404, "x", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(cloud, "build_opener", lambda *_: Opener())
    relay = cloud.RelayConnection("https://loja.example", "a" * 24, "b" * 43)
    with pytest.raises(ValueError, match="ainda não foi ligada no servidor da loja"):
        relay.call("POST", "pin", {}, "pc", explain=True)


def test_refused_change_keeps_the_old_password(tmp_path) -> None:
    door = access.Door(tmp_path / "acesso.json")
    person = access.Person("ana", "Ana", "operator")
    door.remember(person, "1234")

    def refuse(_data):
        raise ValueError("A senha atual não confere.")
    with pytest.raises(ValueError, match="não confere"):
        door.change_pin(person, "1234", "5678", "5678", refuse)
    assert door.offline("ana", "1234").username == "ana"


def test_server_and_function_know_the_new_door() -> None:
    sql = (ROOT / "supabase" / "migrations" / "20261223010000_sr_relay_own_pin.sql").read_text(encoding="utf-8")
    assert "p_op = 'desktop_pin'" in sql and "extensions.crypt(password, account.password_hash)" in sql and "actor <> name" in sql
    code = (ROOT / "supabase" / "functions" / "sr-relay" / "index.ts").read_text(encoding="utf-8")
    assert '"POST desktop/pin": "desktop_pin"' in code and code.count('"desktop_pin"') == 3
    assert access.ACTIONS["pin_changed"]


def test_password_window_asks_only_who_received_one(tmp_path, monkeypatch) -> None:
    tk = pytest.importorskip("tkinter")
    from srstudio.app import access_view as view
    try:
        root = tk.Tk()
    except (tk.TclError, AttributeError):
        pytest.skip("sem tela")
    if not hasattr(root, "tk"):
        pytest.skip("sem tela")
    sent, done = [], []

    def run(_widget, work, ok, bad=None, name=""):
        try:
            result = work()
        except Exception as error:  # noqa: BLE001 - o mesmo caminho do run_background
            bad(error)
            return
        ok(result)
    monkeypatch.setattr(view, "run_background", run)
    door, person = access.Door(tmp_path / "acesso.json"), access.Person("ana", "Ana", "operator")
    try:
        window = view.PinWindow(root, door, person, sent.append, typed="1234", done=done.append)
        window.no.invoke()
        assert sent == [{"username": "ana", "password": "1234", "keep": True}] and not window.winfo_exists()
        window = view.PinWindow(root, door, person, sent.append, typed="1234", done=done.append)
        window.yes.invoke()
        assert len(window.entries) == 2  # acabou de digitar a atual: não pede de novo
        window.new.set("5678")
        window.again.set("0000")
        window._save()
        assert window.winfo_exists() and "diferentes" in window.status.get() and len(sent) == 1
        window.again.set("5678")
        window._save()
        assert sent[-1]["new_password"] == "5678" and done == ["5678"] and not window.winfo_exists()
        assert len(view.PinWindow(root, door, person, sent.append).entries) == 3
    finally:
        root.destroy()


# ---- Menu, erros e a faixa ----------------------------------------------------------------
def test_old_editor_and_its_screens_are_gone() -> None:
    from srstudio.app.design import NAV_SECTIONS, PAGE_META
    labels = {label for _section, items in NAV_SECTIONS for label in items}
    assert not {"SR IA", "Validação", "Exportação"} & (labels | set(PAGE_META))
    folder = ROOT / "src" / "srstudio"
    for name in ("app/ai_view", "app/proof_view", "app/export_view", "app/validation_view", "app/encartes_view", "editor/controller"):
        assert not (folder / f"{name}.py").exists()


def test_a_quiet_failure_leaves_a_note_once(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(error_log, "_home", [tmp_path])
    monkeypatch.setattr(error_log, "_noted", set())
    for _ in range(3):
        try:
            raise RuntimeError("placa sumiu")
        except RuntimeError:
            error_log.note_error("Adiantar a tela da TV")
    text = (tmp_path / error_log.NAME).read_text(encoding="utf-8")
    assert text.count("placa sumiu") == 1 or text.count("Adiantar a tela da TV") == 1
    error_log.note_error("fora de um erro")  # sem erro em andamento, nada é escrito
    assert (tmp_path / error_log.NAME).read_text(encoding="utf-8") == text and sys.exc_info()[0] is None


def test_strip_grows_and_shrinks_from_two_to_eight() -> None:
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    made = router.dispatch({"name": "add_multi_item_slot", "count": 5, "price_mode": "auto"})
    assert made.ok, made.message
    page = router.session.page
    root = next(str(slot.metadata["multi_parent_id"]) for slot in page.slots.values() if slot.metadata.get("multi_parent_id"))
    for count in (6, 8, 2):
        assert router.dispatch({"name": "set_multi_item_count", "root_node_id": root, "count": count}).ok
        assert sum(str(slot.metadata.get("multi_parent_id")) == root for slot in router.session.page.slots.values()) == count
    assert not router.dispatch({"name": "set_multi_item_count", "root_node_id": root, "count": 9}).ok
    qml = (ROOT / "src/srstudio/graphics2/qml/GraphicsEditor.qml").read_text(encoding="utf-8")
    assert "StripSize { host: window }" in qml
