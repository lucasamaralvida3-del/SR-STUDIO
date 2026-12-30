from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .library import ImageLibrary

DEFAULT_MANIFEST_URL = os.environ.get(
    "SR_STUDIO_IMAGE_BANK_URL",
    "https://raw.githubusercontent.com/lucasamaralvida3-del/SR-STUDIO/sr-studio-5-professional/image-bank/manifest.json",
)


@dataclass(slots=True)
class CloudBankStatus:
    state: str = "idle"
    local_version: int = 0
    remote_version: int = 0
    downloaded: int = 0
    reused: int = 0
    removed: int = 0
    total: int = 0
    bytes_downloaded: int = 0
    message: str = "Banco de imagens pronto"
    error: str = ""
    updated_at: str = ""
    details: list[str] = field(default_factory=list)


class ImageBankCloudSync:
    """Read-only official image bank sync with offline cache and SHA-256 validation."""

    def __init__(
        self,
        library: ImageLibrary,
        root: str | Path,
        manifest_url: str = DEFAULT_MANIFEST_URL,
        timeout: float = 12.0,
    ) -> None:
        self.library = library
        self.root = Path(root)
        self.official_dir = self.root / "official"
        self.cache_dir = self.root / "cache"
        self.state_path = self.root / "cloud-state.json"
        self.manifest_cache = self.cache_dir / "manifest.json"
        self.manifest_url = manifest_url
        self.timeout = timeout
        self.official_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._running = threading.Lock()
        self._seals: dict[str, list] = {}

    def sync(self, on_progress: Callable[[CloudBankStatus], None] | None = None) -> CloudBankStatus:
        """Nunca levanta erro: sem internet ou com falha no meio, o banco local continua valendo."""
        with self._running:  # a abertura do programa e o botão não sincronizam ao mesmo tempo
            try:
                return self._sync(on_progress)
            except Exception as exc:  # noqa: BLE001 - a tela mostra o motivo e segue com o banco local
                status = CloudBankStatus(state="offline", local_version=self.local_version(), error=str(exc),
                                         message="Banco de imagens · atualização interrompida, usando o banco local")
                self._emit(status, on_progress)
                return status

    def _sync(self, on_progress: Callable[[CloudBankStatus], None] | None = None) -> CloudBankStatus:
        local = self._state()
        self._seals = dict(local.get("verified") or {})
        status = CloudBankStatus(
            state="checking",
            local_version=int(local.get("version", 0) or 0),
            message="Banco de imagens · verificando atualizações...",
        )
        self._emit(status, on_progress)
        try:
            manifest = self._resolve_manifest(self.manifest_url)
            self._validate_manifest(manifest)
        except Exception as exc:
            status.state = "offline"
            status.error = str(exc)
            status.message = "Banco de imagens offline · usando cache local"
            status.updated_at = str(local.get("updated_at", ""))
            self._emit(status, on_progress)
            return status

        remote_version = int(manifest.get("bank_version", 0) or 0)
        assets = [item for item in manifest.get("assets", []) if item.get("status", "approved") == "approved"]
        status.remote_version = remote_version
        status.total = len(assets)
        remote_ids = {str(item["id"]) for item in assets}
        if remote_version <= status.local_version and self._official_files_valid(assets):
            self._deactivate_missing(remote_ids)
            status.state = "current"
            status.reused = len(assets)
            status.message = f"Banco de imagens atualizado · {len(assets)} imagens oficiais"
            self._write_manifest_cache(manifest)
            if self._seals != (local.get("verified") or {}):
                self._save_state({**local, "verified": self._seals})
            self._emit(status, on_progress)
            return status

        status.state = "syncing"
        if status.local_version == 0 and manifest.get("base_bundle"):
            try:
                status.message = "Banco de imagens · baixando pacote inicial..."
                self._emit(status, on_progress)
                bundle_bytes = self._install_base_bundle(dict(manifest["base_bundle"]))
                status.bytes_downloaded += bundle_bytes
                status.details.append("Pacote-base instalado")
            except Exception as exc:
                # Base bundle is an optimization only; incremental download remains authoritative.
                status.details.append(f"Pacote-base ignorado: {exc}")

        ready: list[tuple[Path, dict]] = []
        problems: list[str] = []
        for index, item in enumerate(assets, start=1):
            destination = self._official_path(item)
            expected = str(item["sha256"]).lower()
            if self._is_intact(destination, expected):
                status.reused += 1
            else:
                status.message = f"Banco de imagens · baixando {index}/{len(assets)}"
                self._emit(status, on_progress)
                try:
                    size = self._download(str(item["url"]), destination, expected)
                except (OSError, ValueError) as exc:
                    problems.append(f"{destination.name}: {exc}")
                    if len(problems) >= 5 and not status.downloaded:
                        break  # sem internet: não insiste em centenas de arquivos
                    continue
                self._seal(destination, expected)
                status.downloaded += 1
                status.bytes_downloaded += size
            ready.append((destination, item))

        # Em grupos: uma gravação por grupo, e a tela usa o banco entre um e outro.
        known = {str(asset.metadata.get("cloud_asset_id") or ""): asset for asset in self.library.all() if asset.source == "cloud"}
        for start in range(0, len(ready), 25):
            with self.library.batch():
                for destination, item in ready[start:start + 25]:
                    if not self._is_registered(known.get(str(item["id"])), item):
                        self._register_official(destination, item)

        if problems:
            # A versão não avança: na próxima vez baixa só o que faltou.
            self._save_state({**local, "verified": self._seals})
            status.state = "partial"
            status.error = problems[0]
            status.details.extend(problems[:10])
            status.message = f"Banco de imagens · {len(problems)} foto(s) não baixaram; tentarei de novo depois"
            self._emit(status, on_progress)
            return status

        for file in self.official_dir.iterdir():
            if file.is_file() and file.stem not in remote_ids:
                file.unlink(missing_ok=True)
                status.removed += 1
        self._deactivate_missing(remote_ids)

        now = datetime.now(timezone.utc).isoformat()
        self._write_manifest_cache(manifest)
        self._save_state({"version": remote_version, "updated_at": now, "asset_count": len(assets), "verified": self._seals})
        status.state = "updated"
        status.local_version = remote_version
        status.updated_at = now
        status.message = f"Banco SR atualizado · {len(assets)} imagens · {status.downloaded} nova(s)"
        self._emit(status, on_progress)
        return status

    def check(self) -> CloudBankStatus:
        return self.sync()

    def local_version(self) -> int:
        return int(self._state().get("version", 0) or 0)

    def _resolve_manifest(self, url: str) -> dict:
        first = self._fetch_json(url)
        redirect = str(first.get("redirect_manifest_url") or "").strip()
        if not redirect:
            return first
        if not redirect.startswith("https://"):
            raise ValueError("Redirecionamento do Banco SR deve usar HTTPS")
        redirected = self._fetch_json(redirect)
        redirected["_bootstrap_url"] = url
        redirected["_resolved_manifest_url"] = redirect
        return redirected

    def _install_base_bundle(self, bundle: dict) -> int:
        url = str(bundle.get("url") or "")
        expected = str(bundle.get("sha256") or "").lower()
        if not url or not expected:
            raise ValueError("Pacote-base incompleto")
        target = self.cache_dir / "image-bank-base.zip"
        size = self._download(url, target, expected)
        with zipfile.ZipFile(target) as archive:
            for info in archive.infolist():
                name = info.filename.replace("\\", "/")
                if info.is_dir() or not name.startswith("assets/"):
                    continue
                relative = Path(name).relative_to("assets")
                if relative.is_absolute() or ".." in relative.parts or len(relative.parts) != 1:
                    raise ValueError("Caminho inseguro no pacote-base")
                destination = self.official_dir / relative.name
                with archive.open(info) as source, destination.open("wb") as output:
                    shutil.copyfileobj(source, output)
        return size

    def _register_official(self, path: Path, item: dict) -> None:
        asset = self.library.import_image(
            path,
            product_key=str(item.get("product_key") or item.get("product_name") or ""),
            product_name=str(item.get("product_name") or item.get("product_key") or ""),
            aliases=tuple(item.get("aliases") or ()),
            tags=tuple(item.get("tags") or ("oficial", "cloud")),
            kind="product",
            confidence=1.0,
            review_status="accepted",
            source_kind="cloud",
            source_file="SR Image Cloud",
            preferred=bool(item.get("preferred", False)),
            metadata={
                "official": True,
                "official_active": True,
                "cloud_asset_id": str(item.get("id") or ""),
                "cloud_version": int(item.get("version", 1) or 1),
                "ean": str(item.get("ean") or ""),
                "category": str(item.get("category") or ""),
                "remote_sha256": str(item.get("sha256") or ""),
            },
        )
        if item.get("preferred") and not asset.preferred:
            self.library.set_preferred(asset.id, True)

    def _deactivate_missing(self, remote_ids: set[str]) -> None:
        with self.library.batch():
            for asset in self.library.all():
                if asset.source != "cloud":
                    continue
                cloud_id = str(asset.metadata.get("cloud_asset_id") or "")
                if cloud_id and cloud_id not in remote_ids and asset.review_status != "rejected":
                    self.library.update_metadata(
                        asset.id,
                        review_status="rejected",
                        preferred=False,
                        metadata={**asset.metadata, "official_active": False},
                    )

    def _download(self, url: str, destination: Path, expected_sha: str) -> int:
        request = urllib.request.Request(url, headers={"User-Agent": "SR-Studio/5 ImageBankSync"})
        handle, name = tempfile.mkstemp(dir=self.cache_dir, suffix=".download")
        temp_path = Path(name)
        try:  # desde o começo: a internet que cai no meio não pode deixar pedaços na pasta
            with os.fdopen(handle, "wb") as temp, urllib.request.urlopen(request, timeout=self.timeout) as response:
                shutil.copyfileobj(response, temp)
            actual = self._sha256(temp_path)
            if actual != expected_sha:
                raise ValueError(f"SHA-256 inválido para {destination.name}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp_path.replace(destination)
            return destination.stat().st_size
        finally:
            temp_path.unlink(missing_ok=True)

    def _official_files_valid(self, assets: list[dict]) -> bool:
        return all(self._is_intact(self._official_path(item), str(item["sha256"]).lower()) for item in assets)

    def _official_path(self, item: dict) -> Path:
        suffix = Path(str(item.get("filename") or item.get("url") or ".webp")).suffix.lower() or ".webp"
        return self.official_dir / f"{item['id']}{suffix}"

    def _seal(self, path: Path, digest: str) -> None:
        stat = path.stat()
        self._seals[path.name] = [stat.st_size, stat.st_mtime_ns, digest]

    def _is_intact(self, path: Path, expected: str) -> bool:
        """Confere o conteúdo uma vez; depois só se o arquivo mudou. Antes lia todas as fotos a cada abertura."""
        try:
            stat = path.stat()
        except OSError:
            return False
        if self._seals.get(path.name) == [stat.st_size, stat.st_mtime_ns, expected]:
            return True
        if self._sha256(path) != expected:
            return False
        self._seal(path, expected)
        return True

    @staticmethod
    def _is_registered(asset, item: dict) -> bool:
        return bool(asset is not None and asset.review_status == "accepted" and Path(asset.path).is_file()
                    and asset.metadata.get("official_active")
                    and asset.metadata.get("remote_sha256") == str(item.get("sha256") or "")
                    and asset.metadata.get("cloud_version") == int(item.get("version", 1) or 1)
                    and (asset.preferred or not item.get("preferred")))

    def _fetch_json(self, url: str) -> dict:
        request = urllib.request.Request(url, headers={"User-Agent": "SR-Studio/5 ImageBankSync"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8-sig"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Não foi possível consultar o Banco SR: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("Manifesto do Banco SR inválido")
        return payload

    @staticmethod
    def _validate_manifest(payload: dict) -> None:
        if payload.get("format") != "SR_IMAGE_BANK_1":
            raise ValueError("Formato do manifesto do Banco SR não reconhecido")
        if not isinstance(payload.get("assets", []), list):
            raise ValueError("Lista de imagens do Banco SR inválida")
        bundle = payload.get("base_bundle")
        if bundle is not None and not isinstance(bundle, dict):
            raise ValueError("Pacote-base do Banco SR inválido")
        for item in payload.get("assets", []):
            if item.get("status", "approved") != "approved":
                continue
            for key in ("id", "url", "sha256"):
                if not item.get(key):
                    raise ValueError(f"Imagem oficial sem campo obrigatório: {key}")

    def _state(self) -> dict:
        if not self.state_path.is_file():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            int(data.get("version", 0) or 0)
            return data
        except (OSError, ValueError, TypeError, AttributeError):  # arquivo estragado: confere tudo de novo na próxima sincronização
            return {}

    def _save_state(self, payload: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        temp = self.state_path.with_suffix(".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.state_path)

    def _write_manifest_cache(self, payload: dict) -> None:
        self.manifest_cache.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest().lower()

    @staticmethod
    def _emit(status: CloudBankStatus, callback: Callable[[CloudBankStatus], None] | None) -> None:
        if callback is not None:
            callback(status)
