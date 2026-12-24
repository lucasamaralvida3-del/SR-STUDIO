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
import subprocess
import urllib.request
from collections.abc import Callable
from pathlib import Path

from srstudio.core.windows_text import CONSOLE_TEXT

NAME = re.compile(r"^SR_Studio_Beta[^\\/]*\.exe$", re.IGNORECASE)
MAX_BYTES = 20 * 1024 * 1024
ALLOWED_PREFIX = "https://github.com/lucasamaralvida3-del/SR-STUDIO/releases/download/"

FIND_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$roots = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'),
  (Join-Path $env:USERPROFILE 'Downloads'), [Environment]::GetFolderPath('MyDocuments'),
  [Environment]::GetFolderPath('StartMenu'), [Environment]::GetFolderPath('CommonStartMenu'),
  (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'))
$found = @{}
$shell = New-Object -ComObject WScript.Shell
foreach($root in $roots) {
  if(-not $root -or -not (Test-Path -LiteralPath $root)) { continue }
  Get-ChildItem -LiteralPath $root -Recurse -Depth 3 -File | ForEach-Object {
    $target = $null
    if($_.Extension -ieq '.lnk') {
      try { $t = $shell.CreateShortcut($_.FullName).TargetPath; if($t -and ((Split-Path $t -Leaf) -like 'SR_Studio_Beta*.exe')) { $target = $t } } catch {}
    } elseif($_.Name -like 'SR_Studio_Beta*.exe') { $target = $_.FullName }
    if($target -and (Test-Path -LiteralPath $target)) { $found[$target] = [string](Get-Item -LiteralPath $target).VersionInfo.FileVersion }
  }
}
@($found.GetEnumerator() | ForEach-Object { [pscustomobject]@{ path = $_.Key; version = $_.Value } }) | ConvertTo-Json -Compress
"""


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
        answer = (search or _powershell_search)() or "[]"
        found = json.loads(answer)
    except (OSError, ValueError, subprocess.SubprocessError):
        found = []
    for item in found if isinstance(found, list) else [found]:
        if not isinstance(item, dict):
            continue
        path = Path(str(item.get("path") or ""))
        if NAME.match(path.name) and path.is_file():
            copies.setdefault(path, str(item.get("version") or ""))
    return copies


def _powershell_search() -> str:
    result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", FIND_SCRIPT],
                            capture_output=True, text=True, **CONSOLE_TEXT, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.strip()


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
