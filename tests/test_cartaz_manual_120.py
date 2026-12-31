"""Beta 1.20: cartaz manual, limpar pedidos do celular, Central útil, som e preferências."""
from __future__ import annotations

import io
import json
import os
import wave
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from srstudio.core.models import Product, StudioProject
from srstudio.diagnostics import day_panel
from srstudio.diagnostics.cache_care import poster_cache_size
from srstudio.mobile.requests import CLEARED_NOTE, PosterRequest, RequestStore
from srstudio.posters import live_preview, made, manual
from srstudio.posters.auto_model import PosterAutoModelResolver
from srstudio.posters.core import PosterKind
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.posters.preflight import PosterBatchPreflight
from srstudio.settings.store import SettingsStore

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"
COMPLETE = {
    "one": manual.ManualPoster("one", "Café Cajubá moído na hora 500g", "ofertas de natal", "14,99", validity="22/12 A 24/12/2026"),
    "two": manual.ManualPoster("two", "Cerveja Skol lata 350ml", "fim de semana", "3,49", "2,99", unit="À LATA", validity="25/12 A 27/12/2026", limit="12 UN"),
    "club": manual.ManualPoster("club", "Óleo de soja Vitaliv 900ml", "", "5,94", validity="24/12/2026"),
    "wholesale": manual.ManualPoster("wholesale", "Sabonete Protex 85g", "", "5,83", "3,69", "12"),
    "sale": manual.ManualPoster("sale", "Bolacha araruta SR", "", "14,89"),
}


# ---- Cartaz manual ---------------------------------------------------------
def test_the_five_models_of_the_old_version_are_back_and_exist():
    assert [model.id for model in manual.MODELS] == ["one", "two", "club", "wholesale", "sale", "half"]  # o "Meio a meio" veio na 1.48
    for poster in COMPLETE.values():
        assert manual.model_path(poster).is_file()
        assert manual.problems(poster) == {}


@pytest.mark.parametrize("model,limit,filename", [
    ("one", "", "SEGUNDA_DA_LIMPEZA_1_PRECO.pptx"), ("one", "6 UN", "SEGUNDA_DA_LIMPEZA_1_PRECO_COM_LIMITE.pptx"),
    ("two", "", "SEGUNDA_DA_LIMPEZA_2_PRECOS.pptx"), ("two", "6 UN", "SEGUNDA_DA_LIMPEZA_2_PRECOS_COM_LIMITE.pptx"),
    ("club", "", "CLUBE_EXCLUSIVO.pptx"), ("club", "6 UN", "CLUBE_EXCLUSIVO_COM_LIMITE.pptx"), ("sale", "", "CARTAZ_VENDA.pptx")])
def test_the_chosen_model_is_the_one_the_powerpoint_engine_opens(model, limit, filename):
    poster = COMPLETE[model]
    poster = manual.ManualPoster.from_dict({**{key: getattr(poster, key) for key in poster.__dataclass_fields__}, "limit": limit})
    product = manual.to_product(poster)
    assert PosterAutoModelResolver().decide(product, PosterKind.PROMOTION).filename == filename == manual.model_path(poster).name


def test_what_was_typed_reaches_the_engine_job():
    bridge = LegacyPosterBridge()
    job = bridge._promotion_jobs([manual.to_product(COMPLETE["two"])], "")[0]
    assert (job["tipo"], job["promocao"], job["clube"], job["limite"]) == (2, "3,49", "2,99", "12 UN")
    assert job["campanha"] == "FIM DE SEMANA" and job["unidade_exibicao"] == "À LATA" and job["validade"] == "25/12 A 27/12/2026"
    club = bridge._promotion_jobs([manual.to_product(COMPLETE["club"])], "")[0]
    assert club["tipo"] == 3 and club["clube"] == "5,94"
    sale = bridge._promotion_jobs([manual.to_product(COMPLETE["sale"])], "")[0]
    assert sale["tipo"] == 0 and sale["promocao"] == "14,89" and not sale["validade"]
    wholesale = bridge._wholesale_jobs([manual.to_product(COMPLETE["wholesale"])])[0]
    assert (wholesale["varejo"], wholesale["atacado"], wholesale["total"]) == ("5,83", "3,69", "44,28")


def test_same_final_check_as_the_other_posters():
    for poster in COMPLETE.values():
        report = PosterBatchPreflight().evaluate([manual.to_product(poster)], poster.spec.kind)
        assert not [issue for issue in report.issues if issue.severity == PosterBatchPreflight.CRITICAL], poster.model


@pytest.mark.parametrize("text,value", [("5,99", "5.99"), ("R$ 5,9", "5.9"), ("1.299,00", "1299.00"), ("12", "12"), ("5.99", "5.99"),
                                        ("0", None), ("0,00", None), ("-3", None), ("abc", None), ("", None), ("5,999", None)])
def test_price_typed_by_hand(text, value):
    assert manual.money(text) == (None if value is None else Decimal(value))


def test_missing_fields_are_named_for_each_model():
    assert set(manual.problems(manual.ManualPoster("one"))) == {"name", "price", "campaign", "validity"}
    assert set(manual.problems(manual.ManualPoster("two"))) == {"name", "price", "second", "campaign", "validity"}
    assert set(manual.problems(manual.ManualPoster("wholesale", quantity="0"))) == {"name", "price", "second", "quantity"}
    assert set(manual.problems(manual.ManualPoster("sale"))) == {"name", "price"}
    assert manual.label_of(manual.BY_ID["wholesale"], "price") == "Preço de varejo"


def test_doubts_do_not_block_but_are_said():
    poster = manual.ManualPoster("two", "Arroz 5kg", "oferta", "20,00", "21,00", validity="01/12 A 05/12/2026")
    notes = manual.cautions(poster, date(2026, 12, 22))
    assert len(notes) == 2 and "não é menor" in notes[0] and "terminou" in notes[1]
    assert manual.cautions(COMPLETE["one"], date(2026, 12, 22)) == []


def test_quick_dates_on_a_tuesday_and_on_the_weekend():
    tuesday = dict(manual.quick_dates(date(2026, 12, 22)))
    assert tuesday == {"Hoje": "22/12/2026", "Amanhã": "23/12/2026", "Até domingo": "22/12 A 27/12/2026",
                       "Fim de semana": "25/12 A 27/12/2026", "7 dias": "22/12 A 28/12/2026"}
    sunday = dict(manual.quick_dates(date(2026, 12, 27)))
    assert sunday["Fim de semana"] == sunday["Até domingo"] == "27/12/2026"
    from srstudio.posters.validity import validity_end
    assert validity_end(tuesday["Até domingo"]) == date(2026, 12, 27)


def test_product_from_the_sheet_fills_the_poster():
    two = Product(original_name="ARROZ 5KG", code="10", price="24.90", app_price="22.90", unit="UN", campaign="NATAL", validity="22/12 A 24/12/2026", cpf_limit="2 UN")
    poster = manual.from_product(two, wholesale=False)
    assert (poster.model, poster.price, poster.second, poster.campaign, poster.limit) == ("two", "24,90", "22,90", "NATAL", "2 UN")
    bulk = manual.from_product(Product(original_name="SABAO", retail_price="5.83", wholesale_price="3.69", quantity="12"), wholesale=True)
    assert (bulk.model, bulk.price, bulk.second, bulk.quantity) == ("wholesale", "5,83", "3,69", "12")
    only_club = manual.from_product(Product(original_name="OLEO", price="5.94", metadata={"promotion_type": 3}), wholesale=False)
    assert (only_club.model, only_club.price) == ("club", "5,94")


def test_preview_uses_the_real_model_and_follows_each_letter():
    base = manual.preview(COMPLETE["one"], 300)
    assert base.width == 300 and abs(base.height / 300 - 275.17 / 190.5) < .01
    changed = manual.preview(manual.ManualPoster("one", "Café Cajubá moído na hora 500g", "ofertas de natal", "14,98", validity="22/12 A 24/12/2026"), 300)
    assert changed.tobytes() != base.tobytes()
    with_limit = manual.preview(manual.ManualPoster("one", "Picanha", "ofertas", "59,90", validity="24/12/2026", limit="3 KG"), 300)
    x, y = round(300 * 40 / 190.5), round(300 * 158 / 190.5)  # a faixa preta do limite
    assert with_limit.getpixel((x, y))[0] < 60 and base.getpixel((x, y))[0] > 200
    assert manual.preview(manual.ManualPoster("wholesale"), 200).width == 200  # vazio também desenha, com o exemplo


def test_name_breaks_in_two_lines_like_the_powerpoint_engine():
    assert live_preview.balanced("WHISKY JOHNNIE WALKER RED LABEL 1L") == ("WHISKY JOHNNIE", "WALKER RED LABEL 1L")
    assert live_preview.balanced("ALHO") == ("ALHO",)


class _NoOffice:
    def stage_many(self, *_args):
        raise AssertionError("sem PowerPoint não deveria tentar")


def test_pdf_has_every_poster_in_order_with_its_copies(tmp_path, monkeypatch):
    from srstudio.core.office import PdfReader

    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: False))
    posters = [COMPLETE["wholesale"], manual.ManualPoster.from_dict({**{k: getattr(COMPLETE["one"], k) for k in COMPLETE["one"].__dataclass_fields__}, "copies": 3}), COMPLETE["club"]]
    target = tmp_path / "saida" / "cartazes.pdf"
    warnings = manual.make_pdf(posters, target, staging=_NoOffice())
    pages = PdfReader(str(target)).pages
    assert len(pages) == 5
    widths = [round(float(page.mediabox.width) / 72 * 25.4) for page in pages]
    assert widths == [150, 190, 190, 190, 150]
    assert len(warnings) == 1 and "PowerPoint" in warnings[0]
    assert [item.name for item in target.parent.iterdir()] == ["cartazes.pdf"]


def test_pdf_goes_through_the_official_engine_when_there_is_powerpoint(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: True))
    calls = []

    class Office:
        def stage_many(self, products, kind):
            calls.append((kind, [product.name for product in products]))

        def promote_pdf(self, products, kind, target):
            Image.new("RGB", (100, 140), "white").save(target, "PDF")

    assert manual.make_pdf([COMPLETE["one"], COMPLETE["wholesale"], COMPLETE["two"]], tmp_path / "a.pdf", staging=Office()) == []
    assert [kind for kind, _names in calls] == [PosterKind.PROMOTION, PosterKind.WHOLESALE] and len(calls[0][1]) == 2


def test_incomplete_poster_never_becomes_a_pdf(tmp_path):
    with pytest.raises(ValueError, match="Preço|preço"):
        manual.make_pdf([manual.ManualPoster("sale", "Arroz")], tmp_path / "a.pdf", staging=_NoOffice())
    assert not (tmp_path / "a.pdf").exists()


def test_last_posters_are_remembered_once_each(tmp_path):
    book = manual.ManualBook(tmp_path / "cartaz.json")
    book.remember([COMPLETE["one"], COMPLETE["two"]])
    book.remember([manual.ManualPoster("one", "café cajubá moído na hora 500g", "x", "12,99", validity="24/12/2026")])
    again = manual.ManualBook(tmp_path / "cartaz.json")
    assert [(item.model, item.price) for item in again.items] == [("one", "12,99"), ("two", "3,49")]
    (tmp_path / "cartaz.json").write_text("quebrado", encoding="utf-8")
    assert manual.ManualBook(tmp_path / "cartaz.json").items == []


def test_manual_poster_is_in_the_menu_next_to_promotions_and_wholesale():
    professional = (SRC / "app" / "professional.py").read_text(encoding="utf-8")
    assert 'if section == "CRIAR":' in professional and "pack_configure(after=last)" in professional
    assert '"<Alt-Key-3>"' in professional
    from srstudio.app import shell_look
    from srstudio.app.design import NAV_SECTIONS, PAGE_META
    assert ("CRIAR", ("Montador", "Cartaz manual", "Verduras", "Scanntech", "Clube SR")) in NAV_SECTIONS and "Cartaz manual" in PAGE_META  # Montador: Beta 2.0; Scanntech: Beta 2.02
    assert shell_look.ICONS["Cartaz manual"] and shell_look.TONES["Cartaz manual"]
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert '"Cartaz manual": "posters"' in turbo


# ---- Pedidos do celular --------------------------------------------------------
def _order(name: str = "ARROZ") -> PosterRequest:
    return PosterRequest.parse({"id": str(uuid4()), "kind": "promotion", "unit": "UN", "name": name, "requester": "Ana", "price": "9,99"})


def _filled(tmp_path):
    store = RequestStore(tmp_path / "requests.sqlite3")
    orders = {state: _order(state) for state in ("pending", "approved", "rejected", "printing", "sent")}
    for order in orders.values():
        store.submit(order)
    for state in ("approved", "printing", "sent"):
        store.approve(orders[state].id)
    for state in ("printing", "sent"):
        store.reserve_print(orders[state].id)
    store.finish_print(orders["sent"].id, sent=True)
    store.reject(orders["rejected"].id)
    assert {row["id"]: row["status"] for row in store.list()} == {order.id: state for state, order in orders.items()}
    return store, orders


def test_clearing_keeps_what_is_still_to_do(tmp_path):
    store, orders = _filled(tmp_path)
    assert store.clear() == 2
    assert {row["status"] for row in store.list()} == {"pending", "approved", "printing"}
    assert store.clear() == 0


def test_clearing_everything_refuses_the_open_ones_and_never_touches_the_printer(tmp_path):
    store, orders = _filled(tmp_path)
    assert store.clear(everything=True) == 4
    assert [(row["id"], row["status"]) for row in store.list()] == [(orders["printing"].id, "printing")]
    status, created = store.submit(orders["pending"])  # o celular manda de novo o mesmo pedido
    assert (status, created) == ("rejected", False), "o pedido limpo não volta para a fila"
    assert not [row for row in store.list() if row["id"] == orders["pending"].id]
    with store._connect() as db:
        assert db.execute("SELECT note FROM requests WHERE id = ?", (orders["pending"].id,)).fetchone()["note"] == CLEARED_NOTE
    assert not store.approve(orders["pending"].id)


def test_cleared_order_does_not_come_back_from_the_internet_queue(tmp_path):
    store = RequestStore(tmp_path / "requests.sqlite3")
    order = _order()
    raw = {"id": order.id, "form": order.form, "created_at": "2026-12-22T10:00:00-03:00"}
    store.receive_synced(raw)
    store.clear(everything=True)
    assert store.receive_synced(raw) == order.id  # confirmado de novo para o servidor, sem reaparecer
    assert store.list() == []
    new = _order("FEIJAO")
    store.submit(new)
    assert [row["id"] for row in store.list()] == [new.id]


def test_waiting_orders_for_the_notice(tmp_path):
    store, orders = _filled(tmp_path)
    assert store.waiting() == [(orders["pending"].id, "pending", "Ana")]


def test_older_queue_file_gets_the_new_table(tmp_path):
    import sqlite3

    path = tmp_path / "requests.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE requests (id TEXT PRIMARY KEY, form TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', note TEXT NOT NULL DEFAULT '')")
        db.execute("INSERT INTO requests (id, form, created_at, status) VALUES ('a', '{}', '2026-12-01T10:00:00-03:00', 'sent')")
    store = RequestStore(path)
    assert len(store.list()) == 1 and store.clear() == 1 and store.list() == []


# ---- Central -------------------------------------------------------------------
def _project() -> StudioProject:
    items = [Product(id="1", code="100", original_name="AÇÚCAR CRISTAL 5KG", price="19.90", validity="18/12 A 20/12/2026"),
             Product(id="2", code="200", ean="789", original_name="CAFÉ PILÃO 500G", price="14.99", app_price="13.99", validity="20/12 A 22/12/2026", cpf_limit="3 UN"),
             Product(id="3", code="300", original_name="ARROZ TIO JOÃO 5KG"),
             Product(id="4", code="400", original_name="SABONETE PROTEX 85G", retail_price="5.83", wholesale_price="3.69", quantity="12")]
    return StudioProject(products=items, settings={"poster_queues": {"promotion": ["1", "2", "3"], "wholesale": ["4"]}})


def test_central_lists_only_what_needs_attention():
    project, today = _project(), date(2026, 12, 22)
    items = day_panel.day_items(promotions=day_panel.queue(project, "promotion"), wholesale=day_panel.queue(project, "wholesale"), today=today, pending=2,
                                approved=1, report_ready=False, report_reason="A janela terminou.", missing_photos=["A", "B", "C", "D"], phone="Sem internet",
                                printer="", errors=1)
    keys = [item.key for item in items]
    assert keys[:2] == ["ended", "unpriced"], "o que é urgente vem primeiro"
    assert set(keys) == {"ended", "unpriced", "phone_requests", "ending", "report", "photos", "phone", "printer", "errors"}
    texts = {item.key: item for item in items}
    assert "AÇÚCAR" in texts["ended"].detail and texts["ending"].title == "1 oferta termina hoje"
    assert texts["photos"].detail.startswith("A, B, C e mais 1") and "2 aguardando aprovação" in texts["phone_requests"].detail
    good = [Product(original_name="ARROZ", price="10", validity="22/12 A 28/12/2026")]
    assert day_panel.day_items(promotions=good, wholesale=[], today=today, report_ready=True, missing_photos=[], printer="Elgin") == []


def test_price_lookup_by_words_accent_code_and_barcode():
    project = _project()
    assert [row.product.id for row in day_panel.search_prices(project, "acucar 5kg")] == ["1"]
    assert [row.product.id for row in day_panel.search_prices(project, "5kg")] == ["1", "3"]
    assert day_panel.search_prices(project, "789")[0].product.id == "2"
    bulk = day_panel.search_prices(project, "protex")[0]
    assert bulk.wholesale and bulk.origin == "Atacado" and bulk.condition == "a partir de 12 UN" and str(bulk.second) == "3.69"
    cafe = day_panel.search_prices(project, "café")[0]
    assert "limite 3 UN" in cafe.condition and not cafe.wholesale
    assert day_panel.search_prices(project, "  ") == []


def test_errors_of_today_are_counted(tmp_path):
    log = tmp_path / "erros.log"
    log.write_text("\n[2026-12-21 10:00:00] janela\nx\n[2026-12-22 09:00:00] janela\ny\n[2026-12-22 11:00:00] tarefa\nz\n", encoding="utf-8")
    assert day_panel.errors_today(log, date(2026, 12, 22)) == 2
    assert day_panel.errors_today(tmp_path / "nada.log", date(2026, 12, 22)) == 0


def test_last_posters_know_when_the_pdf_was_replaced(tmp_path):
    pdf = tmp_path / "impressao" / "Plaquinhas.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF")
    now = datetime.now().astimezone()
    made.record(tmp_path, pdf, ["ARROZ", "ARROZ", "FEIJAO"], 3, now=now)
    made.record(tmp_path, tmp_path / "sumiu.pdf", ["CAFE"], 1, now=now - timedelta(hours=2))
    (tmp_path / made.FOLDER / "9999_quebrada.json").write_text("{", encoding="utf-8")
    first, second = made.recent(tmp_path)
    assert (first.title, first.count, first.names, first.available) == ("Cartaz manual", 3, ("ARROZ", "FEIJAO"), True)
    assert not second.available
    later = now.timestamp() + 3600
    os.utime(pdf, (later, later))  # outro lote passou por cima do mesmo arquivo
    assert not made.recent(tmp_path)[0].available


def test_only_direct_print_copies_are_pruned(tmp_path):
    for number in range(6):
        path = tmp_path / f"{number}.pdf"
        path.write_bytes(b"x")
        os.utime(path, (1000 + number, 1000 + number))
    (tmp_path / "nota.txt").write_text("x", encoding="utf-8")
    assert made.prune_manual(tmp_path, keep=4) == 2
    assert sorted(path.name for path in tmp_path.iterdir()) == ["2.pdf", "3.pdf", "4.pdf", "5.pdf", "nota.txt"]


# ---- Som e preferências -----------------------------------------------------------
def test_each_sound_is_a_short_clean_wav():
    from srstudio.app import sounds

    for melody in sounds.MELODIES:
        with wave.open(io.BytesIO(sounds.tune(melody, .24))) as file:
            assert file.getnchannels() == 1 and file.getnframes() / file.getframerate() < .8
            frames = memoryview(file.readframes(file.getnframes())).cast("h")
        assert 6000 < max(abs(value) for value in frames) < 9000
        assert abs(frames[0]) < 50 and abs(frames[-1]) < 50, "sem estalo no começo e no fim"


def test_sound_respects_the_level_and_does_not_pile_up(tmp_path):
    from srstudio.app import sounds

    played, now = [], [100.0]
    ring = sounds.Sounder(tmp_path, "normal", play=lambda path: played.append(path.name) or True, clock=lambda: now[0])
    assert ring.ring("success") and not ring.ring("danger")
    now[0] += 2
    assert ring.ring("danger") and ring.ring("request", now=True)
    assert [name.split("-")[0] for name in played] == ["good", "alert", "request"]
    ring.level = "off"
    now[0] += 2
    assert not ring.ring("danger", now=True)


def test_notification_rings_and_stays_as_chosen(monkeypatch):
    from srstudio.app import notices

    rung, shown = [], []
    monkeypatch.setattr(notices, "_behind", lambda _master: "#EEF2FE")
    monkeypatch.setattr(notices, "toast_drawing", lambda *_args, **_options: None)
    monkeypatch.setattr(notices, "_Toast", lambda _manager, _drawn, duration, *_rest: shown.append(duration))
    manager = notices.ToastManager(object())
    monkeypatch.setattr(manager, "_add", lambda _toast: None)
    manager.show("Sem som ainda", "success")
    manager.sounder = type("Ring", (), {"ring": lambda _self, tone: rung.append(tone)})()
    manager.stay = 2.0
    manager.show("Pronto", "success", 3000)
    manager.show("Pedido", "info", 1000, sound="request")
    assert rung == ["success", "request"] and shown == [3200, 6000, 2000]


def test_changing_one_setting_keeps_the_others(tmp_path):
    store, other = SettingsStore(tmp_path / "settings.json"), SettingsStore(tmp_path / "settings.json")
    store.update(notification_sound="low", autosave_every=60)
    other.update(theme="dark")  # o Estúdio de Encartes trocou o tema
    saved = store.load()
    assert (saved.notification_sound, saved.autosave_every, saved.theme) == ("low", 60, "dark")
    (tmp_path / "settings.json").write_text(json.dumps({"theme": "dark", "autosave_seconds": 45}), encoding="utf-8")
    assert store.load().autosave_every == 30, "quem já usava continua com 30 segundos"
    bridge = (SRC / "graphics2" / "host_bridge.py").read_text(encoding="utf-8")
    assert "_ui_theme_store.update(theme=chosen)" in bridge


def test_cache_size_counts_only_ready_posters(tmp_path):
    folder = tmp_path / "poster-staging" / "promotion"
    folder.mkdir(parents=True)
    (folder / "a.png").write_bytes(b"x" * 1000)
    (tmp_path / "outra").mkdir()
    (tmp_path / "outra" / "b.png").write_bytes(b"x" * 500)
    assert poster_cache_size(tmp_path) == 1000


# ---- Janela e perfil ---------------------------------------------------------------
def test_every_way_of_opening_shows_the_window_maximized():
    professional = (SRC / "app" / "professional.py").read_text(encoding="utf-8")
    assert "app.present()" in professional and "app.deiconify()" not in professional
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    entered = turbo[turbo.index("def entered("):turbo.index("def left(")]
    assert "show_maximized(self)" in entered and "self.start_page()" in entered
    host = (SRC / "graphics2" / "qt_host.py").read_text(encoding="utf-8")
    assert '"visibility": QWindow.Visibility.Maximized' in host


def test_top_bar_has_one_person_and_manage_users_only_with_permission():
    workspace = (SRC / "app" / "workspace.py").read_text(encoding="utf-8")
    assert '"Administrador"' not in workspace and "PersonChip(right, self._person_menu)" in workspace
    turbo = (SRC / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert "_person_button" not in turbo
    options = turbo[turbo.index("def _profile_options"):turbo.index("def _may_open")]
    assert options.index('if access.can("users"):') < options.index('"Gerenciar usuários"')
    from srstudio.app.profile_view import initials
    assert [initials(name) for name in ("Lucas", "Lucas Amaral Vidal", "", "123")] == ["L", "LV", "SR", "1"]


def test_approving_writes_the_product_name_in_the_log(tmp_path, monkeypatch):
    """A linha do banco não é um dicionário: aprovar e recusar davam erro antes de anotar."""
    from types import SimpleNamespace

    from srstudio.app import mobile_requests_view as view

    store = RequestStore(tmp_path / "requests.sqlite3")
    order = _order("ARROZ 5KG")
    store.submit(order)
    written = []
    monkeypatch.setattr(view, "note", lambda action, detail: written.append((action, detail)))
    window = SimpleNamespace(rows={row["id"]: row for row in store.list()})
    view.MobileRequestsWindow._note(window, "poster_approved", order.id)
    view.MobileRequestsWindow._note(window, "poster_approved", "sumiu")
    assert written == [("poster_approved", "ARROZ 5KG"), ("poster_approved", "sumiu")]
