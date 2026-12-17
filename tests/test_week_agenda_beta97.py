"""Agenda da semana: o que já saiu, o que está no meio e o que falta."""
from __future__ import annotations

from datetime import date, datetime

from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.core.models import Product
from srstudio.graphics2 import flyer_log
from srstudio.workflows.week_plan import DEFAULT, PlannedFlyer, build_agenda, load_plan, next_one, plan_path, save_plan

TODAY = date(2026, 12, 16)  # quarta


def test_states_follow_exports_imports_and_the_calendar() -> None:
    log = [{"campaign_id": "terca-verde", "date": "15/12/2026", "name": "Terça Verde · 1", "pages": 3, "products": 24, "folder": "C:/x", "at": "2026-12-15T07:40:00"}]
    beef = Product(code="1", original_name="ACÉM", validity="17/12/2026", source="promotion_workbook",
                   metadata={"source_campaign_title": "OFERTA QUINTA FILÉ SANJU 17/12/2026"})
    items = build_agenda(list(DEFAULT), log, [beef], TODAY)
    assert [(item.flyer.name, item.state) for item in items] == [
        ("Terça Verde", "done"), ("Quarta Café com Pão", "today"), ("Quinta Filé", "started"), ("Fim de Semana", "todo")]
    assert items[0].detail == "24 produtos em 3 páginas, 15/12 às 07:40" and items[0].folder == "C:/x"
    assert next_one(items, TODAY).flyer.name == "Quarta Café com Pão"
    # O encarte da semana passada não conta para esta.
    old = [{**log[0], "date": "08/12/2026"}]
    assert build_agenda(list(DEFAULT), old, [], TODAY)[0].state == "late"


def test_a_period_counts_for_the_day_inside_it() -> None:
    log = [{"campaign_id": "", "date": "18 A 20/12/2026", "name": "Ofertas Fim de Semana · 1", "pages": 1, "products": 9, "folder": "", "at": ""}]
    assert build_agenda(list(DEFAULT), log, [], TODAY)[3].state == "done"


def test_plan_is_saved_and_a_damaged_file_goes_back_to_the_default(tmp_path) -> None:
    path = plan_path(tmp_path)
    save_plan(path, [PlannedFlyer("Sexta da Cerveja", 4)])
    assert [(item.name, item.weekday) for item in load_plan(path)] == [("Sexta da Cerveja", 4)]
    save_plan(path, [])
    assert load_plan(path) == []
    path.write_text("{", encoding="utf-8")
    assert len(load_plan(path)) == len(DEFAULT)


def test_exporting_again_updates_the_same_line(tmp_path) -> None:
    router = _flyer(tmp_path, 7)
    document = router.session.document
    flyer_log.record(document, "images", tmp_path / "a", when=datetime(2026, 12, 14, 8))
    flyer_log.record(document, "pdf", tmp_path / "b", when=datetime(2026, 12, 14, 9))
    rows = flyer_log.read_log()
    assert len(rows) == 1 and rows[0]["kind"] == "pdf" and rows[0]["products"] == 7 and rows[0]["date"] == "14 A 15/12/2026"
