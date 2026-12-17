"""Encartes que já saíram: o estúdio anota e a agenda do SR Studio lê."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

_LIMIT = 200


def log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base).expanduser() / "SRStudio" / "encartes-prontos.json"


def read_log(path: Path | None = None) -> list[dict[str, Any]]:
    try:
        found = json.loads((path or log_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [row for row in found if isinstance(row, dict)] if isinstance(found, list) else []


def record(document, kind: str, folder: str | Path, *, when: datetime | None = None, path: Path | None = None) -> None:
    """Uma linha por campanha e validade; exportar de novo só atualiza a hora."""
    path = path or log_path()
    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    for page in document.pages:
        if not any(slot.product_id for slot in page.slots.values()):
            continue
        date = " ".join(str(page.metadata.get("campaign_date_display") or "").split())
        key = (str(page.metadata.get("campaign_id") or ""), date, str(page.metadata.get("campaign_city") or ""))
        row = groups.setdefault(key, {"campaign_id": key[0], "date": date, "city": key[2], "name": str(page.name or ""), "pages": 0, "products": 0})
        row["pages"] += 1
        row["products"] += sum(bool(slot.product_id) for slot in page.slots.values())
    if not groups:
        return
    stamp = (when or datetime.now()).isoformat(timespec="seconds")
    new = [{**row, "kind": kind, "folder": str(folder), "at": stamp} for row in groups.values()]
    old = [row for row in read_log(path)
           if (str(row.get("campaign_id") or ""), str(row.get("date") or ""), str(row.get("city") or "")) not in groups]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps([*new, *old][:_LIMIT], ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)
