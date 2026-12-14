"""Validade do relatório 782 para solicitações Android de Atacado."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


REPORT_WINDOW = timedelta(hours=2)
REPORT_FORMAT = "%d/%m/%Y %H:%M:%S"


@dataclass(frozen=True)
class WholesaleReportStatus:
    reason: str
    imported_at: datetime | None = None
    expires_at: datetime | None = None

    @property
    def ready(self) -> bool:
        return self.reason == ""


def _issued_at(metadata: dict, local_zone) -> datetime | None:
    if Path(str(metadata.get("source_file") or "")).suffix.lower() != ".pdf":
        return None
    try:
        issued = datetime.strptime(str(metadata.get("report_date") or ""), REPORT_FORMAT)
    except ValueError:
        return None
    return issued.replace(tzinfo=local_zone)


def new_report_error(metadata: dict, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    issued = _issued_at(metadata, now.tzinfo)
    if issued is None:
        return "Importe o PDF do relatório 782 com data e hora de emissão."
    if not timedelta(0) <= now - issued < REPORT_WINDOW:
        return "Gere um novo relatório 782 no CISS e importe o PDF. A emissão deve estar dentro das últimas duas horas."
    return ""


def wholesale_report_status(
    metadata: dict, legacy_imported_at: str = "", now: datetime | None = None,
) -> WholesaleReportStatus:
    now = now or datetime.now().astimezone()
    current = now.astimezone(timezone.utc)
    try:
        imported = datetime.fromisoformat(str(metadata.get("imported_at") or legacy_imported_at))
    except ValueError:
        return WholesaleReportStatus("Importe um relatório 782 atualizado para liberar o Atacado.")
    # SQLite's CURRENT_TIMESTAMP, used by versions before this import marker, is UTC.
    if imported.tzinfo is None:
        imported = imported.replace(tzinfo=timezone.utc)
    if imported > current:
        return WholesaleReportStatus("Confira a data e hora do Windows e importe um relatório 782 atualizado.")
    if reason := new_report_error(metadata, imported.astimezone(now.tzinfo)):
        return WholesaleReportStatus(reason)
    expires = imported + REPORT_WINDOW
    if current >= expires:
        return WholesaleReportStatus("A janela de duas horas terminou. Importe um relatório 782 atualizado.", imported, expires)
    return WholesaleReportStatus("", imported, expires)
