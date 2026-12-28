"""Quem está usando, o que essa pessoa pode e o registro do que foi feito.

Os níveis e as contas moram no servidor da loja, e é ele que barra o aplicativo. No PC, pedir usuário e PIN é
opcional: organiza quem faz o quê em um computador dividido, mas quem manda no Windows pode contornar. Sem essa
opção ligada, o SR Studio funciona como sempre, com tudo liberado.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

LEVELS: dict[str, tuple[str, str]] = {
    "operator": ("Operador", "Só pede cartazes"),
    "publisher": ("Divulgação", "Pede cartazes, vê e compartilha os encartes"),
    "designer": ("Encartes", "Também cria encartes"),
    "manager": ("Gestor", "Também muda preço, aprova encartes e vê o registro"),
    "owner": ("Dono", "Pode tudo, inclusive cuidar das contas"),
}
PERMISSIONS: dict[str, str] = {
    "posters": "Pedir cartazes", "flyers_view": "Ver e compartilhar encartes", "flyers_make": "Criar encartes", "prices": "Mudar preço",
    "approve": "Aprovar encartes", "log": "Ver o registro", "users": "Cuidar das contas",
}
_ORDER = list(LEVELS)
_FIRST = {"posters": "operator", "flyers_view": "publisher", "flyers_make": "designer", "prices": "manager", "approve": "manager", "log": "manager", "users": "owner"}
ACTIONS = {
    "login": "Entrou", "poster_request": "Pediu cartaz", "poster_approved": "Aprovou cartaz", "poster_rejected": "Recusou cartaz", "poster_printed": "Imprimiu cartaz",
    "price_changed": "Mudou preço", "sheet_imported": "Importou planilha", "flyer_exported": "Exportou encarte", "flyer_shared": "Mandou encarte para o app",
    "flyer_approved": "Aprovou encarte", "flyer_returned": "Devolveu encarte", "flyer_requested": "Pediu encarte", "user_created": "Criou conta",
    "user_changed": "Mudou conta", "pin_changed": "Trocou a própria senha", "pc_added": "Autorizou um PC", "pc_removed": "Removeu um PC", "pc_main": "Mudou o PC principal", "user_disabled": "Desativou conta", "settings": "Mudou ajuste", "photo_sent": "Mandou foto de produto",
}
PERSON_ENV = "SR_STUDIO_PERSON"
_KEPT_NOTES = 500


def permissions_of(role: str, grants: dict[str, bool] | None = None) -> dict[str, bool]:
    """A mesma regra do servidor (``sr_relay_permissions``)."""
    rank = _ORDER.index(role) if role in _ORDER else -1
    made = {key: rank >= _ORDER.index(first) for key, first in _FIRST.items()}
    made.update({key: value for key, value in (grants or {}).items() if key in made and isinstance(value, bool)})
    return made


@dataclass(frozen=True, slots=True)
class Person:
    username: str
    display_name: str
    role: str
    permissions: dict[str, bool] = field(default_factory=dict)
    given_pin: bool = False  # ainda usa a senha que outra pessoa criou (Beta 1.23)

    @property
    def level(self) -> str:
        return LEVELS.get(self.role, (self.role, ""))[0]

    @classmethod
    def from_answer(cls, data: dict[str, Any]) -> Person:
        role = str(data.get("role") or "")
        given = data.get("permissions")
        return cls(str(data["username"]), str(data.get("display_name") or data["username"]), role,
                   {key: bool(given.get(key)) for key in PERMISSIONS} if isinstance(given, dict) else permissions_of(role), data.get("given_pin") is True)


# --------------------------------------------------------------------------
# Quem está usando agora
# --------------------------------------------------------------------------
def current() -> Person | None:
    """``None``: este PC não pede usuário. O estúdio de encartes recebe pela variável de ambiente."""
    raw = os.environ.get(PERSON_ENV)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return Person.from_answer(data) if data.get("username") else None
    except (ValueError, AttributeError, KeyError):
        return None


def use(person: Person | None) -> None:
    if person is None:
        os.environ.pop(PERSON_ENV, None)
        return
    os.environ[PERSON_ENV] = json.dumps({"username": person.username, "display_name": person.display_name, "role": person.role, "permissions": person.permissions}, ensure_ascii=False)


def can(permission: str) -> bool:
    person = current()
    return person is None or bool(person.permissions.get(permission))


def refusal(permission: str) -> str:
    person = current()
    who = f"{person.display_name} ({person.level})" if person else "Este acesso"
    return f"{who} não tem permissão para “{PERMISSIONS[permission].lower()}”. Peça a quem cuida das contas."


# --------------------------------------------------------------------------
# Entrar no PC
# --------------------------------------------------------------------------
def home() -> Path:
    return Path.home() / ".srstudio5"


class Door:
    """Guarda se este PC pede usuário e quem já entrou aqui, para funcionar também sem internet."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or home() / "acesso.json"
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = found if isinstance(found, dict) else {}
        except (OSError, ValueError):
            self.data = {}

    @property
    def asks(self) -> bool:
        return bool(self.data.get("asks"))

    @property
    def last(self) -> str:
        return str(self.data.get("last") or "")

    def set_asks(self, value: bool) -> None:
        self.data["asks"] = bool(value)
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, self.path)

    @staticmethod
    def _seal(pin: str, salt: str) -> str:
        return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex()

    def remember(self, person: Person, pin: str) -> None:
        salt = secrets.token_hex(16)
        self.data.setdefault("known", {})[person.username] = {
            "display_name": person.display_name, "role": person.role, "permissions": person.permissions, "salt": salt, "seal": self._seal(pin, salt)}
        self.data["last"] = person.username
        self._save()

    def forget(self, username: str) -> None:
        if (self.data.get("known") or {}).pop(username, None) is not None:
            self._save()

    def offline(self, username: str, pin: str) -> Person:
        kept = (self.data.get("known") or {}).get(username)
        if not kept:
            raise ValueError("Sem internet só entra quem já usou este PC.")
        if not secrets.compare_digest(self._seal(pin, kept["salt"]), kept["seal"]):
            raise ValueError("Usuário ou PIN inválidos.")
        self.data["last"] = username
        self._save()
        return Person.from_answer({**kept, "username": username})

    def change_pin(self, person: Person, current_pin: str, new_pin: str, again: str, ask) -> None:
        """Troca a senha no servidor da loja e atualiza a conferência deste PC (para entrar sem internet)."""
        if not (new_pin.isascii() and new_pin.isdecimal() and 4 <= len(new_pin) <= 72):
            raise ValueError("Use só números, com 4 ou mais.")
        if new_pin != again:
            raise ValueError("As duas senhas novas estão diferentes.")
        if new_pin == current_pin:
            raise ValueError("Escolha uma senha diferente da atual.")
        ask({"username": person.username, "password": current_pin, "new_password": new_pin})
        self.remember(person, new_pin)

    def enter(self, username: str, pin: str, ask) -> Person:
        """``ask(dados)`` fala com o servidor: levanta ``ValueError`` se ele recusar e ``ConnectionError`` se não responder."""
        username = username.strip().lower()
        if not username or not pin:
            raise ValueError("Informe usuário e PIN.")
        try:
            answer = ask({"username": username, "password": pin})
        except ConnectionError:
            return self.offline(username, pin)
        except ValueError:
            self.forget(username)  # PIN trocado ou conta desativada: a cópia daqui não vale mais
            raise
        person = Person.from_answer(answer)
        self.remember(person, pin)
        return person


# --------------------------------------------------------------------------
# Registro
# --------------------------------------------------------------------------
def notes_folder() -> Path:
    return home() / "registro"


_last_moment = 0


def _moment() -> int:
    """Sempre maior que o anterior: o relógio do Windows repete o mesmo valor em anotações seguidas."""
    global _last_moment
    _last_moment = max(time.time_ns(), _last_moment + 1)
    return _last_moment


def note(action: str, detail: str = "", *, folder: Path | None = None) -> None:
    """Anota o que foi feito neste PC. Um arquivo por anotação: o SR Studio e o estúdio gravam ao mesmo tempo sem se atrapalhar."""
    if action not in ACTIONS:
        raise ValueError(f"Ação sem nome: {action}")
    person = current()
    folder = folder or notes_folder()
    row = {"action": action, "detail": " ".join(str(detail).split())[:300], "username": person.username if person else "",
           "display_name": person.display_name if person else "Este PC", "at": datetime.now().isoformat(timespec="seconds")}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{_moment():020d}-{uuid4().hex[:6]}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
    except OSError:
        pass  # o registro nunca atrapalha o trabalho


def fit_text(text: str, size: int) -> str:
    """Só o que o servidor aceita: ele conta como o JavaScript (um emoji vale dois). Uma linha recusada prendia todas as outras."""
    clean = "".join(char for char in text if char.isprintable())[:size]
    while len(clean.encode("utf-16-le", "replace")) // 2 > size:
        clean = clean[:-1]
    return clean.strip()


def send_notes(send, *, folder: Path | None = None) -> int:
    """Manda as anotações guardadas. ``send(linhas)`` levanta erro se não chegou; aí elas ficam para a próxima vez."""
    folder = folder or notes_folder()
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    for old in files[:-_KEPT_NOTES]:  # servidor antigo ou meses sem internet
        old.unlink(missing_ok=True)
    files = files[-_KEPT_NOTES:][:100]
    rows, ready = [], []
    for file in files:
        try:
            row = json.loads(file.read_text(encoding="utf-8"))
            rows.append({key: fit_text(str(row.get(key) or ""), size) for key, size in (("action", 30), ("detail", 300), ("username", 40), ("display_name", 80))})
            ready.append(file)
        except (OSError, ValueError, AttributeError):
            file.unlink(missing_ok=True)
    if not rows:
        return 0
    send(rows)
    for file in ready:
        file.unlink(missing_ok=True)
    return len(rows)


__all__ = ["ACTIONS", "LEVELS", "PERMISSIONS", "Door", "Person", "can", "current", "fit_text", "home", "note", "permissions_of", "refusal", "send_notes", "use"]
