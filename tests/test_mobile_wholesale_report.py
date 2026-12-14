from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from srstudio.app import mobile_requests_view as view
from srstudio.posters.report_freshness import WholesaleReportStatus, new_report_error, wholesale_report_status


ZONE = timezone(timedelta(hours=-3))
IMPORTED = datetime(2026, 12, 14, 9, 30, tzinfo=ZONE)


def metadata(issued=IMPORTED, *, source="atacado.pdf"):
    return {
        "source_file": source,
        "report_date": issued.strftime("%d/%m/%Y %H:%M:%S"),
        "imported_at": IMPORTED.isoformat(),
    }


def test_report_expires_two_hours_after_import_even_if_emitted_earlier():
    report = metadata(IMPORTED - timedelta(hours=1, minutes=45))
    boundary = IMPORTED + timedelta(hours=2)
    assert wholesale_report_status(report, now=boundary - timedelta(seconds=1)).ready
    expired = wholesale_report_status(report, now=boundary)
    assert not expired.ready
    assert expired.expires_at == boundary


def test_only_recent_ciss_pdf_with_emission_and_import_times_releases_wholesale():
    assert not wholesale_report_status({}, now=IMPORTED).ready
    assert not wholesale_report_status(metadata(source="atacado.xlsx"), now=IMPORTED).ready
    assert not wholesale_report_status(metadata(), now=IMPORTED - timedelta(seconds=1)).ready
    assert new_report_error(metadata(IMPORTED + timedelta(seconds=1)), now=IMPORTED)
    assert new_report_error(metadata(IMPORTED - timedelta(hours=2)), now=IMPORTED)
    assert new_report_error({**metadata(), "report_date": ""}, now=IMPORTED)


def test_existing_ciss_import_uses_utc_timestamp_from_history():
    report = metadata()
    del report["imported_at"]
    original_timestamp = "2026-12-14 12:30:00"
    assert wholesale_report_status(report, original_timestamp, IMPORTED).ready
    assert not wholesale_report_status(report, original_timestamp, IMPORTED + timedelta(hours=2)).ready


def test_expired_report_blocks_approval_only_for_wholesale(monkeypatch):
    window = view.MobileRequestsWindow.__new__(view.MobileRequestsWindow)
    window.receiver = SimpleNamespace(store=Mock())
    window._selection = lambda: "id"
    window._refresh_now = Mock()
    window.report_status = lambda: WholesaleReportStatus("Relatório vencido")
    warning = Mock()
    monkeypatch.setattr(view.messagebox, "showwarning", warning)

    window.rows = {"id": {"form": '{"kind":"wholesale"}'}}
    window._approve()
    window.receiver.store.approve.assert_not_called()
    warning.assert_called_once()
    window.rows = {"id": {"form": '{"kind":"promotion"}'}}
    window._approve()
    window.receiver.store.approve.assert_called_once_with("id")


def test_report_is_checked_again_after_print_confirmation(monkeypatch, tmp_path):
    window = view.MobileRequestsWindow.__new__(view.MobileRequestsWindow)
    target = tmp_path / "cartaz.pdf"
    target.touch()
    window._pdf_path = lambda _id: target
    window._selection = lambda: "id"
    window.rows = {"id": {"form": '{"kind":"wholesale"}'}}
    window.receiver = SimpleNamespace(store=Mock())
    window.report_status = Mock(side_effect=[WholesaleReportStatus(""), WholesaleReportStatus("Relatório vencido")])
    startfile = Mock()
    monkeypatch.setattr(view, "os", SimpleNamespace(name="nt", startfile=startfile))
    monkeypatch.setattr(view.messagebox, "askyesno", Mock(return_value=True))
    monkeypatch.setattr(view.messagebox, "showwarning", Mock())
    window._print()
    window.receiver.store.reserve_print.assert_not_called()
    startfile.assert_not_called()
