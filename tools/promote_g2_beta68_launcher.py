#!/usr/bin/env python3
"""Prepare a certified G2 Beta Windows release for the legacy launcher.

The caller must verify/upload the resulting ZIP before publishing the manifest.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

SOURCE_COMMIT = __import__("os").environ.get("GITHUB_SHA", "")
REPO = "lucasamaralvida3-del/SR-STUDIO"
RELEASES = {
    68: ("G2 Beta 68 - Agrupamento ampliado CISS", "Beta 68: reconhecimento ampliado de variantes CISS 782, sabores compostos, marcas compostas, abreviacoes e familias revisadas. Stable intacta."),
    69: (
        "G2 Beta 69 - Solicitações Android",
        "Recebimento de solicitações de cartazes de Promoção, Clube Exclusivo e Atacado pela rede local, com aprovação e impressão no PC.",
    ),
    70: (
        "G2 Beta 70 - Catálogo de cartazes Android",
        "Catálogo de planilhas importadas, promoções ativas pela validade e seleção da quantidade de cópias por cartaz no Android 1.1.",
    ),
    71: (
        "G2 Beta 71 - Fila HTTPS de cartazes",
        "O Android 1.2 envia pedidos pela internet. A fila HTTPS guarda os pedidos até o PC sincronizar para revisão, aprovação e impressão.",
    ),
    72: (
        "G2 Beta 72 - Painel de solicitações e relatório 782",
        "Novo painel de solicitações no PC e validação de duas horas do relatório 782 para pedidos de Atacado.",
    ),
    73: ("G2 Beta 73 - Compatibilidade Mobile e validação da fila", "Capacidades do protocolo local e validação de pedidos sincronizados para Android Mobile 2.0 Beta 4 e APK experimental 1.2."),
    74: ("G2 Beta 74 - Diagnóstico de pedidos na fila HTTPS", "Mostra protocolos e motivos de pedidos incompatíveis; pedidos válidos do mesmo lote continuam sincronizando."),
    75: ("G2 Beta 75 - Gerenciamento de usuários Mobile", "Criação, redefinição e desativação de contas móveis no PC via fila HTTPS."),
    76: ("G2 Beta 76 - PIN de 4 dígitos no Mobile", "Contas móveis no PC com PIN numérico a partir de quatro dígitos."),
}
REQUIRED = {
    "SR Studio 5.exe",
    "Graphics2Host/SRGraphicsEngine2Host.exe",
    "Graphics2Host/_internal/srstudio/graphics2/qml/GraphicsEditor.qml",
    "Graphics2Host/_internal/srstudio/graphics2/qml/SceneImage.qml",
    "Graphics2Host/_internal/srstudio/assets/campaigns/catalog.json",
}


def sha256_file(path: Path) -> str:
    result = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def safe_member(path: str) -> str:
    """Reject zip-slip, symlinks are rejected separately via mode bits."""
    value = path.replace("\\", "/")
    bits = PurePosixPath(value).parts
    if not value or value.startswith("/") or "\x00" in value or ":" in value or ".." in bits or "." in bits or "//" in value:
        raise ValueError(f"Unsafe release path: {path!r}")
    return value


def prepare(source: Path, target: Path, existing_manifest: Path, result_manifest: Path, *, beta: int = 68) -> dict:
    label, notes = RELEASES[beta]
    version = f"5.0.0-hybrid.g2beta.{beta}"
    tag = f"g2-beta-{beta}"
    asset = f"SR_STUDIO_G2_BETA_{beta}_LAUNCHER_BUNDLE.zip"
    url = f"https://github.com/{REPO}/releases/download/{tag}/{asset}"
    base = json.loads(existing_manifest.read_text(encoding="utf-8-sig"))
    if base.get("channel") != "beta" or base.get("version") != f"5.0.0-hybrid.g2beta.{beta - 1}":
        raise ValueError(f"Beta channel must currently point to Beta{beta - 1}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(source, "r") as previous, ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=3, allowZip64=True) as out:
        members = {safe_member(x.filename): x for x in previous.infolist() if not x.is_dir()}
        if not REQUIRED.issubset(members):
            raise ValueError(f"Required program files absent: {sorted(REQUIRED - set(members))}")
        if len(members) != sum(not x.is_dir() for x in previous.infolist()):
            raise ValueError("Duplicate archive names")
        # The built-in promotion gallery must truly be present in the Windows
        # launcher payload. Reject a build with missing/corrupt logos or thumbs.
        base_path = "Graphics2Host/_internal/srstudio/assets/campaigns/"
        catalog = json.loads(previous.read(base_path + "catalog.json"))
        if catalog.get("format") != "SRSTUDIO_BUILTIN_CAMPAIGN_ART_1":
            raise ValueError("Built-in artwork catalog missing or incompatible")
        assets = catalog.get("assets", [])
        if (len(assets) != 12 or
                sum(a.get("kind") == "background" for a in assets) != 4 or
                sum(a.get("kind") == "seal" for a in assets) != 8):
            raise ValueError("The release must ship 4 backgrounds and 8 promotional logos")
        for item in assets:
            for path_key, size_key, hash_key in (
                ("path", "size", "sha256"),
                ("thumbnail", "thumbnail_size", "thumbnail_sha256")):
                relative = safe_member(str(item[path_key]))
                full = base_path + relative
                if full not in members:
                    raise ValueError(f"Missing built-in campaign image: {full}")
                image = previous.read(full)
                if len(image) != item[size_key] or sha256(image).hexdigest() != item[hash_key]:
                    raise ValueError(f"Corrupt built-in campaign image: {full}")
        for name, member in members.items():
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Archive symlink not supported: {name}")
            with previous.open(member) as file_in, out.open("files/SRStudio5/" + name, "w", force_zip64=True) as file_out:
                shutil.copyfileobj(file_in, file_out, length=4 * 1024 * 1024)
        out.writestr("files/VERSAO.txt", f"G2 BETA {beta}\n")
        out.writestr("files/version.json", json.dumps({
            "version": version,
            "release": tag,
            "source_commit": SOURCE_COMMIT,
            "entrypoint": "SRStudio5/SR Studio 5.exe",
        }, ensure_ascii=False, indent=2) + "\n")
    with ZipFile(target, "r") as generated:
        actual = set(generated.namelist())
        if not all("files/SRStudio5/" + name in actual for name in REQUIRED):
            raise AssertionError("Launcher ZIP structure verification failed")
        if "files/version.json" not in actual or generated.testzip() is not None:
            raise AssertionError("Launcher ZIP content verification failed")
    size = target.stat().st_size
    digest = sha256_file(target)
    manifest = {
        "format": "SRSTUDIO_HYBRID_BUNDLE_1",
        "product": "SR Studio",
        "channel": "beta",
        "version": version,
        "product_version": "5.0.0",
        "release_label": label,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "min_launcher": base.get("min_launcher", "4.0.1-hybrid.base2.6"),
        "min_launcher_version": base.get("min_launcher_version", "4.0.1-hybrid.base2.6"),
        "bundle": {"url": url, "sha256": digest, "size": size, "member_prefix": "files/"},
        "url": url,
        "bundle_url": url,
        "sha256": digest,
        "size": size,
        "member_prefix": "files/",
        "previous_version": base["version"],
        "entrypoint": "SRStudio5/SR Studio 5.exe",
        "graphics2_test": True,
        "graphics2_primary": True,
        "launcher_path_safe": True,
        "source_commit": SOURCE_COMMIT,
        "public_asset_verified": True,
        "tag": tag,
        "asset": asset,
        "notes": notes,
    }
    result_manifest.parent.mkdir(parents=True, exist_ok=True)
    result_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared launcher bundle: {size} bytes, sha256={digest}")
    return manifest


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--beta", type=int, choices=sorted(RELEASES), default=68)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--bundle-output", type=Path, required=True)
    p.add_argument("--existing-manifest", type=Path, required=True)
    p.add_argument("--manifest-output", type=Path, required=True)
    args = p.parse_args()
    prepare(args.input, args.bundle_output, args.existing_manifest, args.manifest_output, beta=args.beta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
