"""Quem já viu cada tutorial neste PC. O programa (Tk) e o Estúdio (Qt) usam o mesmo arquivo."""
from __future__ import annotations

import json
import os
from pathlib import Path

from srstudio import access


class SeenTutorial:
    """``key``: "seen" é o tutorial do programa; "studio", o do Estúdio de Encartes."""

    def __init__(self, door: access.Door, path: Path | None = None, *, key: str = "seen") -> None:
        self.path, self.key = path or door.path.with_name("tutorial.json"), key
        found = self._read().get(key)
        if found is None:
            # Primeira vez desta versão: quem já entrava neste PC não está começando agora.
            self.people = set(door.data.get("known") or {})
            self._save()
        else:
            self.people = found

    def pending(self, username: str) -> bool:
        return bool(username) and username not in self.people

    def done(self, username: str) -> None:
        if self.pending(username):
            self.people.add(username)
            self._save()

    def _read(self) -> dict[str, set[str]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(key): {str(item) for item in people} for key, people in data.items() if isinstance(people, list)}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save(self) -> None:
        try:
            # O outro programa pode ter gravado enquanto este estava aberto: junta em vez de apagar.
            data = self._read()
            data[self.key] = self.people = self.people | data.get(self.key, set())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(f"tutorial-{os.getpid()}.tmp")
            temporary.write_text(json.dumps({key: sorted(people) for key, people in data.items()}, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            pass  # sem gravar, o tutorial aparece de novo; não pode impedir a pessoa de trabalhar


__all__ = ["SeenTutorial"]
