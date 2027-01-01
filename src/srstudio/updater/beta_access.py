"""Mantém o SR_Studio_Beta.exe (a tela de atualização que abre o canal Beta) sempre na versão nova.

O programinha que a pessoa baixou uma vez não se atualiza sozinho. Então o SR Studio do canal Beta,
depois que abre, procura esse programinha (onde ele mesmo anotou que está, nos atalhos e nas pastas
de costume), baixa o novo do lançamento Beta publicado, confere o tamanho e o SHA-256 do manifesto e
troca o arquivo. O antigo fica ao lado como ``.old`` até a próxima vez.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import urllib.request
from collections.abc import Callable
from pathlib import Path

NAME = re.compile(r"^SR_Studio_Beta[^\\/]*\.exe$", re.IGNORECASE)
MAX_BYTES = 20 * 1024 * 1024
ALLOWED_PREFIX = "https://github.com/lucasamaralvida3-del/SR-STUDIO/releases/download/"

FOLDERS = (0x10, 0x19, 0x05, 0x0B, 0x16)  # Área de Trabalho, a de todos, Documentos, Menu Iniciar, o de todos


def sr_home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "SRStudio"


def version_tuple(text: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", str(text or ""))
    return tuple(int(n) for n in numbers[:4]) or (0,)


def is_beta_pc(home: Path) -> bool:
    try:
        config = json.loads((home / "Config" / "launcher.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    return str(config.get("channel") or "").lower() == "beta"


def wanted(home: Path) -> dict | None:
    """O SR_Studio_Beta.exe que o lançamento Beta atual traz (do manifesto que o Launcher guardou)."""
    try:
        manifest = json.loads((home / "Cache" / "last_manifest.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    access = manifest.get("beta_access") if isinstance(manifest, dict) else None
    if str((manifest or {}).get("channel") or "").lower() != "beta" or not isinstance(access, dict):
        return None
    url, digest = str(access.get("url") or ""), str(access.get("sha256") or "").lower()
    size = int(access.get("size") or 0)
    if not url.startswith(ALLOWED_PREFIX) or not re.fullmatch(r"[0-9a-f]{64}", digest) or not 0 < size <= MAX_BYTES:
        return None
    return {"url": url, "sha256": digest, "size": size, "version": str(access.get("version") or "")}


def find_copies(home: Path, search: Callable[[], str] | None = None) -> dict[Path, str]:
    """Onde estão os SR_Studio_Beta.exe desta pessoa e de que versão cada um é."""
    copies: dict[Path, str] = {}
    try:
        noted = json.loads((home / "Config" / "beta_access.json").read_text(encoding="utf-8-sig"))
        path = Path(str(noted.get("path") or ""))
        if NAME.match(path.name) and path.is_file():
            copies[path] = str(noted.get("version") or "")
    except (OSError, ValueError, AttributeError):
        pass
    try:
        answer = (search or _search)() or "[]"
        found = json.loads(answer)
    except (OSError, ValueError):
        found = []
    for item in found if isinstance(found, list) else [found]:
        if not isinstance(item, dict):
            continue
        path = Path(str(item.get("path") or ""))
        if NAME.match(path.name) and path.is_file():
            copies.setdefault(path, str(item.get("version") or ""))
    return copies


def _search() -> str:
    """Procura nas pastas de costume. Antes isto era um PowerShell escondido a cada abertura: é o que um vírus faz, e o antivírus desconfiava."""
    found: dict[str, str] = {}
    for root in _usual_folders():
        for path in _files(root, 3):
            lower = path.name.lower()
            target = shortcut_target(path) if lower.endswith(".lnk") else path if NAME.match(path.name) else None
            if target is not None and NAME.match(target.name) and target.is_file():
                found[str(target)] = file_version(target)
    return json.dumps([{"path": path, "version": version} for path, version in found.items()])


def _usual_folders() -> list[Path]:
    home = Path.home()
    folders = [home / "Downloads", Path(os.environ.get("APPDATA") or home) / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"]
    if os.name == "nt":
        import ctypes
        for number in FOLDERS:
            text = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, number, None, 0, text) == 0 and text.value:
                folders.append(Path(text.value))
    return [folder for folder in folders if folder.is_dir()]


def _files(root: Path, depth: int):
    for folder, names, files in os.walk(root):
        if len(Path(folder).relative_to(root).parts) >= depth:
            names[:] = []
        for name in files:
            if name.lower().endswith((".lnk", ".exe")):
                yield Path(folder) / name


def shortcut_target(path: Path) -> Path | None:
    """Para onde o atalho aponta, lido do próprio arquivo (formato MS-SHLLINK)."""
    try:
        data = path.read_bytes()[:65536]
        if data[:4] != b"\x4c\x00\x00\x00":
            return None
        flags = struct.unpack_from("<I", data, 0x14)[0]
        at = 0x4C
        if flags & 1:  # lista de itens do Windows, que não interessa aqui
            at += 2 + struct.unpack_from("<H", data, at)[0]
        if not flags & 2:
            return None
        header = struct.unpack_from("<I", data, at + 4)[0]
        if header >= 0x24:
            start = at + struct.unpack_from("<I", data, at + 0x1C)[0]
            if start > at:
                end = start
                while data[end:end + 2] not in (b"\x00\x00", b""):
                    end += 2
                return Path(data[start:end].decode("utf-16-le"))
        start = struct.unpack_from("<I", data, at + 0x10)[0]
        if not start:
            return None
        return Path(data[at + start:data.index(b"\x00", at + start)].decode("mbcs" if os.name == "nt" else "cp1252"))
    except (OSError, ValueError, struct.error):
        return None


def file_version(path: Path) -> str:
    """A versão escrita dentro do programa (``VS_FIXEDFILEINFO``)."""
    try:
        data = path.read_bytes() if path.stat().st_size <= MAX_BYTES else b""
    except OSError:
        return ""
    at = data.find(b"\xbd\x04\xef\xfe")
    if at < 0 or len(data) < at + 16:
        return ""
    high, low = struct.unpack_from("<II", data, at + 8)
    return f"{high >> 16}.{high & 0xFFFF}.{low >> 16}.{low & 0xFFFF}"


def _download(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "SR-Studio"})
    with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 - endereço conferido em wanted()
        data = answer.read(limit + 1)
    return data


def replace_copy(path: Path, data: bytes) -> None:
    """Troca o arquivo: o novo entra no lugar e o antigo fica como .old (dá para trocar mesmo aberto)."""
    fresh = path.with_name(path.name + ".new")
    old = path.with_name(path.name + ".old")
    fresh.write_bytes(data)
    try:
        if old.exists():
            old.unlink()
    except OSError:
        pass
    try:
        path.replace(old)
    except OSError:
        fresh.unlink(missing_ok=True)
        raise
    fresh.replace(path)


def keep_current(home: Path | None = None, *, search: Callable[[], str] | None = None,
                 download: Callable[[str, int], bytes] = _download) -> list[Path]:
    """Atualiza cada SR_Studio_Beta.exe antigo deste PC. Devolve os que foram trocados."""
    home = home or sr_home()
    if not is_beta_pc(home):
        return []
    target = wanted(home)
    if target is None:
        return []
    copies = find_copies(home, search)
    for path in copies:
        old = path.with_name(path.name + ".old")
        try:  # sobra da troca anterior
            if old.exists():
                old.unlink()
        except OSError:
            pass
    stale = [path for path, version in copies.items() if version_tuple(version) < version_tuple(target["version"])]
    if not stale:
        return []
    data = download(target["url"], target["size"])
    if len(data) != target["size"] or hashlib.sha256(data).hexdigest() != target["sha256"] or not data.startswith(b"MZ"):
        raise ValueError("O SR_Studio_Beta.exe baixado não confere com o publicado; nada foi trocado.")
    replaced = []
    for path in stale:
        try:
            replace_copy(path, data)
        except OSError:
            continue
        replaced.append(path)
    return replaced
