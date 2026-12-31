from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
import json
import os
import time

from .model import GraphicsDocument
from .project_session import COPIES
from .package import load_package, save_package


@dataclass(slots=True, frozen=True)
class RecoveryPoint:
    path: Path
    document_id: str
    document_name: str
    saved_at: datetime
    size: int


def source_autosave_root(source: str | Path | None) -> Path:
    """Pasta de autosave de um arquivo. O SR Studio e o estúdio precisam chegar na mesma."""
    identity = "untitled" if source is None else str(Path(source).expanduser().resolve()).casefold()
    return default_autosave_root() / sha256(identity.encode("utf-8")).hexdigest()[:20]


def newer_autosave(source: str | Path, document_id: str) -> Path | None:
    """Última gravação automática, se for mais nova que o arquivo. Só olha os nomes: não abre nada.

    Vale a de qualquer endereço: até a 1.31, quem salvava o encarte em outra pasta tinha o resto do trabalho guardado lá.
    """
    pattern = f"*/{_safe_id(document_id)}/*.srscene"
    try:
        saved = Path(source).stat().st_mtime
        found = [(path.stat().st_mtime, path.name, path) for path in default_autosave_root().glob(pattern)]
    except OSError:
        return None
    newest = max(found, default=None)
    return newest[2] if newest is not None and newest[0] > saved + 1 else None


def newer_autosaves(source: str | Path, document_id: str) -> list[Path]:
    """Todas as gravações automáticas mais novas que o arquivo, da mais nova para a mais velha."""
    newest = newer_autosave(source, document_id)
    if newest is None:
        return []
    saved = Path(source).stat().st_mtime
    others = [(path.stat().st_mtime, path.name, path) for path in newest.parent.glob("*.srscene") if path != newest]
    return [newest, *(path for when, _name, path in sorted(others, reverse=True) if when > saved + 1)]


def rescue(source: str | Path, wanted: Callable[[GraphicsDocument], bool], cache: str | Path) -> GraphicsDocument | None:
    """O arquivo do encarte não abre: a gravação automática mais nova que abre, ou a cópia de segurança ao lado."""
    package = Path(source)
    found = [*source_autosave_root(package).glob("*/*.srscene"), *(package.with_name(package.stem + tail) for tail in COPIES[:2])]
    dated = []
    for path in found:
        try:
            dated.append((path.stat().st_mtime, path.name, path))
        except OSError:
            continue
    for _when, _name, path in sorted(dated, reverse=True):
        try:
            document = load_package(path, extract_assets_to=Path(cache) / "resgate")
        except Exception:  # noqa: BLE001 - esta também estragou: tenta a anterior
            continue
        if wanted(document):
            return document
    return None


def default_autosave_root() -> Path:
    """Diretório estável e exclusivo do autosave/recovery do editor G2."""

    configured = str(os.environ.get("SR_STUDIO_G2_AUTOSAVE_ROOT") or "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".srstudio5" / "autosave-g2"


_READ: dict[str, tuple[tuple[int, int, int], tuple[str, str] | None]] = {}  # ponto salvo já conferido: vale enquanto o arquivo não mudar


def _stamp(stat: os.stat_result) -> tuple[int, int, int]:
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


def _point(path: Path) -> RecoveryPoint | None:
    """Abre e confere o ponto salvo uma vez só. Cada gravação relia as oito gerações duas vezes, e a tela engasgava enquanto isso."""
    try:
        stat = path.stat()
        stamp, known = _stamp(stat), _READ.get(str(path))
        if known is None or known[0] != stamp:
            try:
                document = load_package(path)
                known = (stamp, (document.id, document.name))
            except (ValueError, KeyError):
                # Preserve o arquivo para diagnóstico, mas não conte uma geração
                # corrompida como recovery válido.
                known = (stamp, None)
            if len(_READ) > 500:
                _READ.clear()
            _READ[str(path)] = known
    except OSError:  # preso por outro programa: tenta de novo na próxima
        return None
    if known[1] is None:
        return None
    return RecoveryPoint(path, *known[1], datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc), stat.st_size)


def _newest(folders: Iterable[Path]) -> RecoveryPoint | None:
    """O ponto mais novo que abre, sem abrir os mais velhos que ele."""
    dated = []
    for path in (path for folder in folders for path in folder.glob("*.srscene")):
        try:
            dated.append((datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc), path.name, path))
        except OSError:
            continue
    return next((point for *_when, path in sorted(dated, reverse=True) if (point := _point(path)) is not None), None)


class AutosaveManager:
    """Autosave explícito, validado e recuperável; não cria threads ocultas.

    Mantém compatibilidade com o contrato integrado anterior (`latest_any` e
    configuração de embed no construtor), mas adota o hardening do CHAT 3:
    recovery portátil por padrão, verificação pós-gravação, validação de
    identidade ao recuperar e retenção baseada somente em gerações válidas.
    """

    MAX_BYTES = 400 * 1048576

    def __init__(
        self,
        root: str | Path,
        *,
        generations: int = 8,
        embed_local_assets: bool = True,
    ) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.generations = max(2, int(generations))
        self.embed_local_assets = bool(embed_local_assets)
        self._lock = RLock()

    def save(
        self,
        document: GraphicsDocument,
        *,
        embed_local_assets: bool | None = None,
    ) -> Path:
        with self._lock:
            folder = self.root / _safe_id(document.id)
            folder.mkdir(parents=True, exist_ok=True)
            moment = datetime.now(timezone.utc)
            stamp_format = "%Y%m%dT%H%M%S.%fZ"
            # A coarse Windows clock can return the SAME microsecond for
            # consecutive saves. Never replace the previous recovery file.
            # Read the latest filename too, so restarting a manager or pruning
            # older generations cannot make an earlier name reusable.
            for existing in sorted(folder.glob("*.srscene"), reverse=True):
                try:
                    previous = datetime.strptime(existing.stem, stamp_format).replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                moment = max(moment, previous + timedelta(microseconds=1))
                break
            while True:
                stamp = moment.strftime(stamp_format)
                path = folder / f"{stamp}.srscene"
                try:
                    path.touch(exist_ok=False)  # reserve against another writer
                    break
                except FileExistsError:
                    moment += timedelta(microseconds=1)
            embed = self.embed_local_assets if embed_local_assets is None else bool(embed_local_assets)
            save_package(document, path, embed_local_assets=embed)

            # Nunca promova uma geração como recovery válido sem reabri-la.
            verified = load_package(path)
            if verified.id != document.id:
                path.unlink(missing_ok=True)
                raise ValueError("Autosave validado pertence a outro documento")
            _READ[str(path)] = (_stamp(path.stat()), (verified.id, verified.name))  # acabou de ser conferido

            _atomic_json(
                folder / "autosave.json",
                {
                    "document_id": document.id,
                    "document_name": document.name,
                    "latest": path.name,
                    "saved_at": stamp,
                    "embed_local_assets": embed,
                },
            )
            self._prune(folder)
            return path

    def latest(self, document_id: str) -> RecoveryPoint | None:
        return _newest([self.root / _safe_id(document_id)])

    def latest_any(self) -> RecoveryPoint | None:
        return _newest([folder for folder in self.root.iterdir() if folder.is_dir()] if self.root.exists() else [])

    def recover(self, point: RecoveryPoint, *, extract_assets_to: str | Path | None = None) -> GraphicsDocument:
        with self._lock:
            document = load_package(point.path, extract_assets_to=extract_assets_to)
            if document.id != point.document_id:
                raise ValueError("Recovery point não pertence ao documento informado")
            return document

    def list_recovery_points(self, document_id: str | None = None) -> list[RecoveryPoint]:
        if document_id:
            return self._points(self.root / _safe_id(document_id))
        out: list[RecoveryPoint] = []
        if not self.root.exists():
            return out
        for folder in self.root.iterdir():
            if folder.is_dir():
                out.extend(self._points(folder))
        return sorted(out, key=lambda item: (item.saved_at, item.path.name), reverse=True)

    def _points(self, folder: Path) -> list[RecoveryPoint]:
        if not folder.is_dir():
            return []
        points = [point for path in folder.glob("*.srscene") if (point := _point(path)) is not None]
        # Windows can give successive atomic saves the same modification time.
        # UTC generation filenames break that tie in actual save order, so
        # pruning and recovery cannot prefer an older revision arbitrarily.
        return sorted(points, key=lambda item: (item.saved_at, item.path.name), reverse=True)

    def _prune(self, folder: Path) -> None:
        valid, total = self._points(folder), 0
        for index, point in enumerate(valid):
            total += point.size
            # Cada ponto leva as fotos junto: um encarte pesado guarda menos pontos, nunca menos de três.
            if index >= self.generations or (index >= 3 and total > self.MAX_BYTES):
                point.path.unlink(missing_ok=True)


def prune_idle(root: Path | None = None, packages: Path | None = None, now: float | None = None) -> int:
    """Encarte parado há dois dias fica só com o último ponto salvo; se o arquivo dele já é mais novo, nem esse.

    ``packages`` é a pasta dos encartes do SR Studio, onde também ficam cópias de segurança de cada troca.
    Devolve quantos bytes foram liberados. Na dúvida (arquivo que não abre, pasta em uso), não apaga.
    """
    root, now, freed = root or default_autosave_root(), now or time.time(), 0

    def drop(path: Path) -> None:
        nonlocal freed
        try:
            size = path.stat().st_size
            path.unlink()
            freed += size
        except OSError:
            pass

    def age(path: Path) -> float:
        try:
            return (now - path.stat().st_mtime) / 86400
        except OSError:
            return 0.0

    saved: dict[Path, float] = {}
    for package in packages.glob("*.srscene") if packages is not None and packages.is_dir() else ():
        if package.name.endswith(COPIES):
            if age(package) > 14:
                drop(package)
        else:
            saved[source_autosave_root(package).resolve()] = age(package)
    for folder in root.glob("*/*") if root.is_dir() else ():
        if not folder.is_dir() or folder.name == "recovered-assets":
            continue
        points = sorted(folder.glob("*.srscene"), key=lambda path: path.name, reverse=True)
        for leftover in folder.glob("*.tmp"):
            if age(leftover) > 1:
                drop(leftover)
        if not points or min(map(age, points)) < 2:
            continue
        kept = next((path for path in points if _opens(path)), None)
        if kept is None:
            continue
        file_age = saved.get(folder.parent.resolve())
        covered = file_age is not None and file_age <= age(kept) and age(kept) > 7
        for path in points:
            if path != kept or covered:
                drop(path)
    return freed


def _opens(path: Path) -> bool:
    try:
        return bool(load_package(path))
    except (OSError, ValueError, KeyError):
        return False


def _safe_id(value: str) -> str:
    return "".join(ch for ch in str(value) if ch.isalnum() or ch in "-_")[:96] or "project"


def _atomic_json(path: Path, data: dict) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
