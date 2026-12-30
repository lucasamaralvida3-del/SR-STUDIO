from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import date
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

    def _raw(self) -> dict:
        try:
            for attempt in range(6):
                try:
                    text = self.path.read_text(encoding="utf-8")
                    break
                except PermissionError:  # o outro programa está gravando neste instante
                    if attempt == 5:
                        raise
                    time.sleep(.05)
            raw = json.loads(text)
        except FileNotFoundError:
            return {}
        except ValueError:  # arquivo cortado (queda de energia): guarda para conferência, em vez de gravar por cima
            try:
                self.path.replace(self.path.with_name("settings.danificado.json"))
            except OSError:
                pass
            return {}
        except OSError:
            return {}
        return raw if isinstance(raw, dict) else {}

    def load(self) -> StudioSettings:
        """Um valor estranho perde só ele mesmo; os outros ajustes continuam como a pessoa deixou."""
        found = StudioSettings()
        for key, value in self._raw().items():
            if key in StudioSettings.__dataclass_fields__ and type(value) is type(getattr(found, key)):
                setattr(found, key, value)
        if found.backup_last:
            try:
                date.fromisoformat(found.backup_last)
            except ValueError:
                found.backup_last = ""  # sem data que se leia, a cópia de hoje é feita de novo
        return found

    def update(self, **changes) -> StudioSettings:
        """Muda só o que foi pedido. O SR Studio e o Estúdio de Encartes gravam o mesmo arquivo:
        salvar a cópia inteira de um apagaria o que o outro acabou de mudar."""
        settings = self.load()
        for key, value in changes.items():
            setattr(settings, key, value)
        self.save(settings)
        return settings

    def save(self, settings: StudioSettings) -> None:
        known = asdict(settings)
        # Ajuste de uma versão mais nova do programa: não é nosso, mas não pode sumir.
        extra = {key: value for key, value in self._raw().items() if key not in known}
        handle, name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump({**extra, **known}, file, ensure_ascii=False, indent=2)
            for attempt in range(6):
                try:
                    os.replace(name, self.path)
                    break
                except PermissionError:  # no Windows, o outro programa pode estar lendo agora
                    if attempt == 5:
                        raise
                    time.sleep(.05)
        finally:
            Path(name).unlink(missing_ok=True)
