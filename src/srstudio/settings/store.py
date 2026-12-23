from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class StudioSettings:
    theme: str = "light"
    autosave_seconds: int = 45
    history_limit: int = 300
    default_export_profile: str = "print-high"
    beta_features: bool = True
    show_safe_area: bool = True
    snap_to_guides: bool = True
    snap_distance: int = 8
    image_cache_mb: int = 512
    diagnostics_level: str = "normal"
    # Beta 1.20: cada uma destas aparece em Configurações e muda o programa de verdade.
    autosave_every: int = 30
    notification_sound: str = "normal"
    notification_time: str = "normal"
    start_page: str = "Início"
    opening_animation: bool = True
    pdf_folder: str = ""
    manual_campaign: str = "OFERTA ESPECIAL"
    # Beta 1.25: cópia de segurança por dia. ``backup_last`` é a data da última que deu certo.
    backup_folder: str = ""
    backup_last: str = ""
    # Beta 1.30: toda foto de produto que entra perde o fundo sozinha.
    auto_cutout: bool = True


class SettingsStore:
    def __init__(self, path: str | Path | None = None) -> None:
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "SR Studio 5"
        self.path = Path(path) if path else root / "settings.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> StudioSettings:
        if not self.path.exists():
            return StudioSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            allowed = StudioSettings.__dataclass_fields__.keys()
            return StudioSettings(**{k: v for k, v in raw.items() if k in allowed})
        except Exception:
            return StudioSettings()

    def update(self, **changes) -> StudioSettings:
        """Muda só o que foi pedido. O SR Studio e o Estúdio de Encartes gravam o mesmo arquivo:
        salvar a cópia inteira de um apagaria o que o outro acabou de mudar."""
        settings = self.load()
        for key, value in changes.items():
            setattr(settings, key, value)
        self.save(settings)
        return settings

    def save(self, settings: StudioSettings) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)
