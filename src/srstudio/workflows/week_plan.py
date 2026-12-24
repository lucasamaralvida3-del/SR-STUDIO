"""Agenda da semana: quais encartes existem, em que dia valem e em que pé estão."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from srstudio.images.association import strip_accents
from srstudio.mobile.catalog import validity_bounds

DAYS = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
# estado: (texto, tom)
STATES = {"done": ("Pronto", "success"), "started": ("Planilha importada", "primary"), "today": ("Fazer hoje", "warning"),
          "late": ("Passou", "neutral"), "todo": ("A fazer", "neutral")}


@dataclass(slots=True)
class PlannedFlyer:
    name: str
    weekday: int  # dia em que a oferta vale; 0 = segunda
    campaigns: list[str] = field(default_factory=list)


DEFAULT = (
    PlannedFlyer("Terça Verde", 1, ["terca-verde", "terca-verde-ano-novo", "terca-verde-hortifruti"]),
    PlannedFlyer("Quarta Café com Pão", 2, ["quarta-cafe", "quarta-cafe-ano-novo", "quarta-cafe-natal", "cafe-quentinho-chef"]),
    PlannedFlyer("Quinta Filé", 3, ["quinta-file", "quinta-file-ano-novo"]),
    PlannedFlyer("Fim de Semana", 4, ["ofertas-fim-de-semana", "ofertas-fim-de-semana-ano-novo", "fim-de-semana-natal", "fds-ofertao"]),
)


@dataclass(slots=True)
class AgendaItem:
    flyer: PlannedFlyer
    day: date
    state: str
    detail: str = ""
    folder: str = ""


def plan_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / "agenda-da-semana.json"


def load_plan(path: str | Path) -> list[PlannedFlyer]:
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))
        found = [PlannedFlyer(str(row["name"]).strip(), int(row["weekday"]), [str(c) for c in row.get("campaigns") or []]) for row in rows]
        return [item for item in found if item.name and 0 <= item.weekday <= 6]
    except (OSError, ValueError, KeyError, TypeError):
        return [PlannedFlyer(item.name, item.weekday, list(item.campaigns)) for item in DEFAULT]


def save_plan(path: str | Path, plan: list[PlannedFlyer]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps([asdict(item) for item in plan], ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)


def _words(text: str) -> set[str]:
    return {word for word in strip_accents(str(text or "")).upper().replace("·", " ").split()
            if len(word) > 2 and word not in {"OFERTA", "OFERTAS", "DAS", "DOS", "COM", "SANJU"}}


def _same(flyer: PlannedFlyer, name: str, campaign: str = "") -> bool:
    wanted = _words(flyer.name)
    return bool(campaign and campaign in flyer.campaigns) or bool(wanted) and wanted <= _words(name)


def _covers(text: str, day: date) -> bool:
    bounds = validity_bounds(text)
    return bounds is not None and bounds[0] <= day <= bounds[1]


def week_start(today: date) -> date:
    return today - timedelta(days=today.weekday())


def build_agenda(plan: list[PlannedFlyer], log: list[dict[str, Any]], products, today: date, start: date | None = None) -> list[AgendaItem]:
    """Compara o que foi combinado para a semana com o que já saiu e o que já foi importado."""
    start = start or week_start(today)
    found = []
    for flyer in sorted(plan, key=lambda item: item.weekday):
        day = start + timedelta(days=flyer.weekday)
        ready = next((row for row in log if _covers(str(row.get("date") or ""), day)
                      and _same(flyer, str(row.get("name") or ""), str(row.get("campaign_id") or ""))), None)
        if ready is not None:
            pages, count = int(ready.get("pages") or 0), int(ready.get("products") or 0)
            try:
                when = f"{datetime.fromisoformat(str(ready.get('at'))):%d/%m às %H:%M}"
            except ValueError:
                when = ""
            found.append(AgendaItem(flyer, day, "done", f"{count} produtos em {pages} página{'s' if pages != 1 else ''}" + (f", {when}" if when else ""),
                                    str(ready.get("folder") or "")))
            continue
        mine = [p for p in products if _covers(p.validity, day)
                and _same(flyer, f"{p.metadata.get('source_campaign_title') or ''} {p.campaign}")]
        if mine:
            found.append(AgendaItem(flyer, day, "started", f"{len(mine)} produtos esperando o encarte"))
        elif day < today:
            found.append(AgendaItem(flyer, day, "late", "Sem registro de encarte"))
        elif day - today <= timedelta(days=1):
            found.append(AgendaItem(flyer, day, "today", "Vale hoje" if day == today else "Vale amanhã"))
        else:
            found.append(AgendaItem(flyer, day, "todo", f"Vale em {(day - today).days} dias"))
    return found


def next_one(items: list[AgendaItem], today: date) -> AgendaItem | None:
    return next((item for item in items if item.state != "done" and item.day >= today), None)
