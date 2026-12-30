"""Cópia de segurança do que a loja montou no SR Studio, em uma pasta que a pessoa escolhe.

Uma cópia por dia: os dados (produtos, histórico, modelos, ajustes) em um ``.zip`` com a data, e as fotos e os
encartes em pastas ao lado, onde só entra o que é novo. A conexão com a loja e o acesso das contas não vão: são chaves, e a pasta pode
ser um pendrive ou uma nuvem. A volta acontece na próxima abertura, antes de o programa usar os arquivos.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path, PurePosixPath

FOLDER = "SR Studio - copia de seguranca"
KEEP = 15  # cópias de dados guardadas
FORMAT = "SR_COPIA_1"
PENDING = "voltar-copia.json"
PHOTOS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
DATABASES = {".sqlite3", ".db"}
SECRET = {"cloud.json", "acesso.json", "ciss.json", "clube.json", "leitor.json", "scanntech.json"}  # conexão da loja, acesso das contas e acesso do dia ao CISS
FLYERS = "graphics2-bridge"  # onde o SR Studio guarda os encartes
FLYER_DAYS, FLYER_KEEP = 60, 180  # copia os mexidos há até dois meses; na pasta da cópia, ficam seis
JUNK = (".tmp", ".parte", "-wal", "-shm", "-journal", ".lock")


@dataclass(frozen=True)
class Source:
    root: Path
    items: tuple[str, ...]  # arquivos e pastas que entram; o resto é cópia pronta que o programa refaz


def sources() -> dict[str, Source]:
    home = Path.home()
    roaming = Path(os.environ.get("APPDATA") or home / ".config")
    local = Path(os.environ.get("LOCALAPPDATA") or home / ".local" / "share")
    return {
        "programa": Source(home / ".srstudio5", (
            "products.sqlite3", "atacado-history.sqlite3", "colunas.json", "recent-projects.json", "cartaz-manual.json", "verduras.json", "layout-corpus.json", "lista-aprendida.json", "listas",
            "android-requests", "registro", "autosave", "templates", "modelos", "assets", "images", "planilhas")),
        "estudio": Source(roaming / "SRStudio", ("estilos", "fotos-editadas", "fotos-sem-fundo", "section-campaigns.json", "product-highlights.json")),
        "fotos-do-estudio": Source(local / "SRStudio", ("ProductImages", "encartes-prontos.json")),
        "ajustes": Source(Path(os.environ.get("LOCALAPPDATA") or home) / "SR Studio 5", ("settings.json",)),
    }


@dataclass
class Report:
    archive: Path
    files: int = 0
    photos: int = 0
    flyers: int = 0
    skipped: list[str] = field(default_factory=list)


def _files(source: Source) -> Iterator[tuple[Path, str]]:
    for item in source.items:
        start = source.root / item
        found = [start] if start.is_file() else sorted(start.rglob("*")) if start.is_dir() and not start.is_symlink() else []
        for path in found:
            if path.is_file() and not path.is_symlink() and path.name not in SECRET and not path.name.endswith(JUNK):
                yield path, path.relative_to(source.root).as_posix()


def _snapshot(path: Path, folder: Path) -> Path:
    """Banco aberto pelo programa: copia pelo próprio SQLite, sem pegar uma gravação pela metade."""
    handle, name = tempfile.mkstemp(suffix=".sqlite3", dir=folder)
    os.close(handle)
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=20)) as live, closing(sqlite3.connect(name)) as copy:
        live.backup(copy)
    return Path(name)


def make(target: str | Path, *, today: date | None = None, name: str = "") -> Report:
    """Faz a cópia de hoje. Outra no mesmo dia toma o lugar da anterior só depois de pronta."""
    chosen = Path(target)
    if not chosen.is_dir():
        raise FileNotFoundError(f"A pasta da cópia não está disponível: {chosen}")
    if any(chosen.resolve().is_relative_to(source.root.resolve()) for source in sources().values()):
        raise ValueError("Escolha uma pasta fora dos dados do SR Studio.")
    base = chosen if chosen.name == FOLDER else chosen / FOLDER
    data, photos = base / "dados", base / "fotos"
    data.mkdir(parents=True, exist_ok=True)
    archive = data / f"{name or f'{today or date.today():%Y-%m-%d}'}.zip"
    report, working = Report(archive), archive.with_suffix(".parte")
    found = sources()
    try:
        with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(working, "w", zipfile.ZIP_DEFLATED) as pack:
            for key, source in found.items():
                for path, inside in _files(source):
                    try:
                        if path.suffix.lower() in PHOTOS:
                            report.photos += _keep_photo(path, photos / key / inside)
                            continue
                        pack.write(_snapshot(path, Path(scratch)) if path.suffix.lower() in DATABASES else path, f"{key}/{inside}")
                        report.files += 1
                    except (PermissionError, sqlite3.DatabaseError):
                        report.skipped.append(f"{key}/{inside}")  # um arquivo preso não derruba a cópia dos outros
            pack.writestr("copia.json", json.dumps({
                "format": FORMAT, "made_at": datetime.now().astimezone().isoformat(timespec="seconds"), "files": report.files,
                "skipped": report.skipped, "roots": {key: str(source.root) for key, source in found.items()}}, ensure_ascii=False, indent=2))
        with zipfile.ZipFile(working) as pack:
            if pack.testzip() is not None:
                raise OSError("A cópia saiu com defeito e foi descartada.")
        working.replace(archive)
    finally:
        working.unlink(missing_ok=True)
    for old in copies(chosen)[KEEP:]:
        old.unlink(missing_ok=True)
    if not name:  # antes de voltar uma cópia, os encartes dela não podem ser trocados pelos de agora
        _keep_flyers(base / "encartes", report)
    return report


def _keep_flyers(folder: Path, report: Report) -> None:
    """Os encartes ficam ao lado dos dados, um arquivo por encarte com as fotos dentro, e só entra o que mudou."""
    from srstudio.graphics2.autosave import source_autosave_root
    from srstudio.graphics2.project_session import COPIES
    now = time.time()
    for package in sorted((sources()["programa"].root / FLYERS).glob("*.srscene")):
        if package.name.endswith(COPIES):
            continue
        try:
            # O estúdio grava sozinho: o trabalho de hoje pode estar só no salvamento automático.
            ready = [path for path in source_autosave_root(package).glob("*/*.srscene") if path.stat().st_size]
            newest = max((package, *ready), key=lambda path: path.stat().st_mtime)
            if now - newest.stat().st_mtime < FLYER_DAYS * 86400:
                report.flyers += _keep_photo(newest, folder / package.name)
        except OSError:
            report.skipped.append(f"encartes/{package.name}")
    for old in folder.glob("*.srscene"):
        try:
            if now - old.stat().st_mtime > FLYER_KEEP * 86400:
                old.unlink()
        except OSError:
            continue


def _keep_photo(path: Path, target: Path) -> bool:
    now = path.stat()
    if target.is_file():
        kept = target.stat()
        if kept.st_size == now.st_size and abs(kept.st_mtime - now.st_mtime) < 3:  # pendrive FAT arredonda o horário
            return False
    target.parent.mkdir(parents=True, exist_ok=True)
    working = target.with_name(target.name + ".parte")
    try:
        shutil.copy2(path, working)
        working.replace(target)
    finally:
        working.unlink(missing_ok=True)
    return True


def copies(target: str | Path) -> list[Path]:
    """As cópias do dia, da mais nova para a mais antiga."""
    chosen = Path(target)
    base = chosen if chosen.name == FOLDER else chosen / FOLDER
    found = []
    for path in (base / "dados").glob("*.zip"):
        try:
            date.fromisoformat(path.stem)
        except ValueError:
            continue
        found.append(path)
    return sorted(found, key=lambda path: path.stem, reverse=True)


def due(target: str, last: str, *, today: date | None = None) -> bool:
    return bool(target) and last != f"{today or date.today():%Y-%m-%d}"


# --------------------------------------------------------------------------
# Volta
# --------------------------------------------------------------------------
def _read(archive: Path) -> dict:
    """Confere se é uma cópia nossa e se nenhum nome aponta para fora das pastas do programa."""
    allowed = sources()
    try:
        with zipfile.ZipFile(archive) as pack:
            about = json.loads(pack.read("copia.json"))
            names = [name for name in pack.namelist() if name != "copia.json"]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise ValueError("Este arquivo não é uma cópia de segurança do SR Studio.") from exc
    if not isinstance(about, dict) or about.get("format") != FORMAT:
        raise ValueError("Este arquivo não é uma cópia de segurança do SR Studio.")
    for name in names:
        parts = PurePosixPath(name).parts
        if (len(parts) < 2 or "\\" in name or ":" in name or ".." in parts or parts[0] not in allowed or parts[1] not in allowed[parts[0]].items
                or parts[-1] in SECRET):
            raise ValueError("A cópia tem um arquivo que não é do SR Studio e não foi usada.")
    return {**about, "names": names}


def describe(archive: str | Path) -> str:
    about = _read(Path(archive))
    made = datetime.fromisoformat(str(about["made_at"]))
    return f"{made:%d/%m/%Y às %H:%M}, {len(about['names'])} arquivos de dados"


def ask_to_restore(archive: str | Path, *, home: Path | None = None) -> None:
    """Deixa a volta marcada para a próxima abertura."""
    _read(Path(archive))
    note = (home or Path.home() / ".srstudio5") / PENDING
    note.write_text(json.dumps({"archive": str(Path(archive).resolve())}, ensure_ascii=False), encoding="utf-8")


def restore_pending(*, home: Path | None = None) -> str:
    """Chamado na abertura, antes de qualquer arquivo ser usado. Devolve o recado para mostrar, ou vazio."""
    note = (home or Path.home() / ".srstudio5") / PENDING
    if not note.is_file():
        return ""
    try:
        archive = Path(json.loads(note.read_text(encoding="utf-8"))["archive"])
    except (OSError, ValueError, KeyError, TypeError):
        note.unlink(missing_ok=True)
        return ""
    note.unlink(missing_ok=True)  # uma tentativa só: uma cópia ruim não pode prender a abertura
    try:
        count = restore(archive)
    except (OSError, ValueError, sqlite3.Error) as exc:
        return f"A cópia não voltou: {exc} Nada foi perdido; os dados de antes continuam."
    return f"Cópia de {archive.stem} de volta: {count} arquivos."


def restore(archive: Path) -> int:
    """Põe os arquivos da cópia no lugar. Antes, guarda como estava agora em ``antes-de-voltar.zip``, ao lado."""
    about = _read(archive)
    allowed, base = sources(), archive.parent.parent
    make(base if base.name == FOLDER else archive.parent, name="antes-de-voltar")
    undo: list[tuple[Path, Path | None]] = []
    count = 0
    with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(archive) as pack:
        try:
            for number, name in enumerate(about["names"]):
                key, inside = name.split("/", 1)
                target = allowed[key].root / inside
                fresh = Path(scratch) / f"{number}.novo"
                fresh.write_bytes(_moved(pack.read(name), about.get("roots") or {}, allowed) if target.suffix.lower() == ".json" else pack.read(name))
                target.parent.mkdir(parents=True, exist_ok=True)
                kept = Path(scratch) / f"{number}.velho" if target.is_file() else None
                if kept is not None:
                    shutil.copy2(target, kept)
                undo.append((target, kept))
                if target.suffix.lower() in DATABASES:  # o diário do banco antigo não pode ser aplicado no que voltou
                    for tail in ("-wal", "-shm", "-journal"):
                        target.with_name(target.name + tail).unlink(missing_ok=True)
                staged = target.with_name(target.name + ".parte")
                shutil.copy2(fresh, staged)
                staged.replace(target)
                count += 1
        except OSError:
            for target, kept in reversed(undo):  # tudo ou nada
                if kept is not None:
                    shutil.copy2(kept, target)
                else:
                    target.unlink(missing_ok=True)
            raise
    for key, source in allowed.items():
        kept_photos = base / "fotos" / key
        for photo in sorted(kept_photos.rglob("*")) if kept_photos.is_dir() else []:
            parts = photo.relative_to(kept_photos).parts
            target = source.root.joinpath(*parts)
            if photo.is_file() and not photo.is_symlink() and photo.suffix.lower() in PHOTOS and parts[0] in source.items and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(photo, target)
                count += 1
    for flyer in sorted((base / "encartes").glob("*.srscene")):
        target = allowed["programa"].root / FLYERS / flyer.name
        if flyer.is_file() and not flyer.is_symlink() and not target.exists():  # o encarte que já está no computador fica como está
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(flyer, target)
            count += 1
    return count


def _moved(raw: bytes, old: dict, allowed: dict[str, Source]) -> bytes:
    """Em outro computador a pasta do usuário tem outro nome: os endereços guardados acompanham."""
    text = raw.decode("utf-8", errors="surrogateescape")
    for key, source in allowed.items():
        before, after = str(old.get(key) or ""), str(source.root)
        if before and before != after:
            text = text.replace(json.dumps(before, ensure_ascii=False)[1:-1], json.dumps(after, ensure_ascii=False)[1:-1])
    return text.encode("utf-8", errors="surrogateescape")


__all__ = ["FOLDER", "KEEP", "PENDING", "Report", "ask_to_restore", "copies", "describe", "due", "make", "restore", "restore_pending", "sources"]
