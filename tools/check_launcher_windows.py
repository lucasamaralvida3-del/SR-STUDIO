#!/usr/bin/env python3
"""Prova o atualizador no Windows PowerShell 5.1, com um servidor local no lugar do GitHub.

    casos                      pacotes pequenos: pular versões, arquivo alterado, download corrompido, Estável
    real <pasta> <de> <para>   pacotes publicados: instala a versão antiga e confere a nova arquivo por arquivo
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
PUBLISHED = ROOT / "launcher" / "published"
NEW_LAUNCHER = PUBLISHED / "SRStudioLauncher-base2.6.1.ps1"
NEW_BOOTSTRAP = PUBLISHED / "SRStudioBootstrap.ps1"
ENTRY = "SRStudio5/SR Studio 5.exe"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def on_main(path: str) -> bytes:
    return subprocess.run(["git", "show", f"origin/main:{path}"], cwd=ROOT, capture_output=True, check=True).stdout


class Quiet(http.server.SimpleHTTPRequestHandler):
    seen: list[str] = []

    def log_message(self, *_args) -> None:
        self.seen.append(self.path.split("?")[0])


class Server:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def put(self, path: str, data: bytes) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def publish_launcher(self) -> None:
        data = NEW_LAUNCHER.read_bytes()
        self.put(f"launcher/files/{NEW_LAUNCHER.name}", data)
        self.put("manifests/launcher.json", json.dumps({
            "format": "SRSTUDIO_LAUNCHER_MANIFEST_1", "version": "4.0.1-hybrid.base2.6.1", "files": [
                {"path": "SRStudioLauncher.ps1", "source": f"launcher/files/{NEW_LAUNCHER.name}", "sha256": sha(data), "size": len(data)}]}).encode())


class Computer:
    def __init__(self, root: Path, server: Server, channel: str, launcher: bytes, bootstrap: bytes) -> None:
        self.local, self.home = root, root / "SRStudio"
        self.app, self.config = self.home / "App", self.home / "Config"
        for folder in (self.app, self.config, self.home / "Launcher"):
            folder.mkdir(parents=True, exist_ok=True)
        self.launcher = self.home / "Launcher" / "SRStudioLauncher.ps1"
        self.launcher.write_bytes(launcher)
        self.bootstrap = self.home / "Launcher" / "SRStudioBootstrap.ps1"
        self.bootstrap.write_bytes(bootstrap)
        (self.config / "launcher.json").write_text(json.dumps({
            "channel": channel, "auto_update": True, "repair_on_start": True, "remote_manifest_base": server.url, "entrypoint": ENTRY,
            "allow_offline": False, "full_repair_every_days": 7, "download_retries": 1, "download_timeout_seconds": 600, "keep_backups": 1}))

    def install(self, version: str, channel: str, files: dict[str, bytes]) -> None:
        for name, data in files.items():
            target = self.app / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (self.config / "integrity.json").write_text(json.dumps({
            "version": version, "files": [{"path": k, "sha256": sha(v), "size": len(v)} for k, v in files.items()]}))
        (self.config / "installed.json").write_text(json.dumps({"version": version, "channel": channel}))

    def open(self) -> dict:
        # O PowerShell 7 do GitHub deixa os módulos dele no ambiente e o 5.1 não consegue usá-los.
        said = self.home / "powershell.txt"
        env = {**{k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}, "LOCALAPPDATA": str(self.local)}
        done = subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(self.bootstrap),
                                 "-NoLaunch"], env=env, stdout=said.open("w"), stderr=subprocess.STDOUT)
        end = time.monotonic() + 1500
        while done.poll() is None and time.monotonic() < end:
            # Ler o registro bem na hora em que o PowerShell escreve nele derruba o atualizador. Espera e olha pouco.
            for _ in range(40):
                if done.poll() is not None:
                    break
                time.sleep(.25)
            # Em erro o atualizador mostra uma janela e fica esperando um clique.
            if (self.home / "Logs" / "launcher.log").is_file() and "] ERROR: " in self.log():
                break
        if done.poll() is None:
            done.kill()
        if done.wait() != 0:
            raise SystemExit("O atualizador falhou:\n" + self.log("bootstrap")[-1500:] + self.log()[-3000:] + said.read_text(errors="replace")[-1500:])
        return json.loads((self.config / "installed.json").read_text(encoding="utf-8-sig"))

    def files(self) -> dict[str, str]:
        found = {}
        for path in self.app.rglob("*"):
            if path.is_file():
                with path.open("rb") as stream:
                    found[path.relative_to(self.app).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
        return found

    def log(self, name: str = "launcher") -> str:
        path = self.home / "Logs" / f"{name}.log"
        return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""


def bundle(path: Path, files: dict[str, bytes]) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr("files/" + name, data)
    return {"sha256": sha(path.read_bytes()), "size": path.stat().st_size, "member_prefix": "files/"}


def small_cases() -> None:
    from promote_g2_beta68_launcher import prepare_delta
    old_launcher, old_bootstrap = on_main("launcher/files/SRStudioLauncher.ps1"), on_main("launcher/files/SRStudioBootstrap.ps1")
    noise = os.urandom(400_000)
    name = "5.0.0-hybrid.g2beta.{}".format
    releases = {
        901: {ENTRY: b"exe 1", "SRStudio5/demo.txt": b"um", "SRStudio5/some.txt": b"sai", "SRStudio5/igual.bin": noise},
        902: {ENTRY: b"exe 2", "SRStudio5/demo.txt": b"dois", "SRStudio5/some.txt": b"sai", "SRStudio5/igual.bin": noise},
        903: {ENTRY: b"exe 3", "SRStudio5/demo.txt": b"dois", "SRStudio5/novo/foto.txt": b"foto", "SRStudio5/igual.bin": noise},
        904: {ENTRY: b"exe 4", "SRStudio5/demo.txt": b"dois", "SRStudio5/novo/foto.txt": b"foto", "SRStudio5/igual.bin": noise},
    }
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()  # sem o nome curto (RUNNER~1), que o PC de ninguém usa
        server = Server(root / "site")
        server.publish_launcher()
        before = None
        for number, files in releases.items():
            path = root / "site" / "beta" / f"{number}.zip"
            info = {**bundle(path, files), "url": f"{server.url}/beta/{number}.zip"}
            manifest = {"format": "SRSTUDIO_HYBRID_BUNDLE_1", "channel": "beta", "version": name(number), "tag": f"g2-beta-{number}",
                        "previous_version": name(number - 1), "bundle": info, "entrypoint": ENTRY}
            current = root / f"{number}.json"
            current.write_text(json.dumps(manifest), encoding="utf-8")
            if before:
                delta = root / "site" / "beta" / f"{number}-delta.zip"
                prepare_delta(root / "site" / "beta" / f"{before}.zip", path, root / f"{before}.json", current, delta)
                data = json.loads(current.read_text(encoding="utf-8"))
                data["delta"]["url"] = f"{server.url}/beta/{delta.name}"
                current.write_text(json.dumps(data), encoding="utf-8")
            before = number
        latest = json.loads((root / "904.json").read_text(encoding="utf-8"))
        assert latest["delta"]["from_versions"] == [name(903), name(902), name(901)], latest["delta"]["from_versions"]
        expected = {path: sha(data) for path, data in releases[904].items()}

        def run(title: str, installed: int, *, channel: str = "beta", launcher: bytes = old_launcher, bootstrap: bytes = NEW_BOOTSTRAP.read_bytes(),
                manifest: dict = latest, spoil=None, way: str, extra: tuple[str, ...] = ()) -> Computer:
            server.put(f"{channel}/manifest.json", json.dumps({**manifest, "channel": channel}).encode())
            pc = Computer(root / title.replace(" ", "_"), server, channel, launcher, bootstrap)
            pc.install(name(installed), channel, releases.get(installed) or releases[901])
            if spoil:
                spoil(pc)
            Quiet.seen.clear()
            state = pc.open()
            got = {k: v for k, v in pc.files().items() if k not in extra}
            assert got == expected, (title, got)
            assert state["version"] == name(904) and state["distribution"] == way, (title, state)
            zips = [path for path in Quiet.seen if path.endswith(".zip")]
            print(f"OK  {title}: {way}, baixou {zips}", flush=True)
            return pc

        # O erro de hoje, para constar: com o inicializador antigo o atualizador novo nunca chega.
        pc = run("inicializador antigo", 901, bootstrap=old_bootstrap, way="bundle", extra=("SRStudio5/some.txt",))
        assert pc.launcher.read_bytes() == old_launcher and "synchronization skipped" in pc.log("bootstrap"), pc.log("bootstrap")
        for number in (901, 902, 903):
            pc = run(f"beta vindo da {number}", number, way="delta")
            assert pc.launcher.read_bytes() == NEW_LAUNCHER.read_bytes()
            assert Quiet.seen.count("/beta/904.zip") == 0
            Quiet.seen.clear()
            pc.open()  # abrir de novo não baixa nada
            assert not [path for path in Quiet.seen if path.endswith(".zip")]
        run("atualizador antigo sem pular", 903, launcher=old_launcher, bootstrap=old_bootstrap, way="delta")
        run("versao fora da lista", 850, way="bundle", extra=("SRStudio5/some.txt",))
        run("arquivo alterado no PC", 901, way="bundle", extra=("SRStudio5/some.txt",),
            spoil=lambda pc: (pc.app / "SRStudio5/demo.txt").write_bytes(b"mexido"))
        broken = json.loads(json.dumps(latest))
        broken["delta"]["sha256"] = "0" * 64
        pc = run("download corrompido", 901, manifest=broken, way="bundle", extra=("SRStudio5/some.txt",))
        assert "falling back to full" in pc.log()

        # Estável: o atualizador instalado fica, e o pacote é sempre o completo.
        pc = run("estavel", 901, channel="stable", way="bundle", extra=("SRStudio5/some.txt",))
        assert pc.launcher.read_bytes() == old_launcher
        before_log = [line.split("] ", 1)[1] for line in pc.log().splitlines()]
        pc = run("estavel com atualizador novo", 901, channel="stable", launcher=NEW_LAUNCHER.read_bytes(), way="bundle", extra=("SRStudio5/some.txt",))
        after_log = [line.split("] ", 1)[1].replace("base2.6.1", "base2.6") for line in pc.log().splitlines()]
        assert before_log == after_log, (before_log, after_log)
        print("OK  Estavel faz os mesmos passos com o atualizador antigo e com o novo")


def real_case(folder: Path, start: int, target: int) -> None:
    """Monta o pacote acumulado com as etapas publicadas e aplica sobre a versão antiga de verdade."""
    from promote_g2_beta68_launcher import _bundle_members, prepare_delta
    name = "SR_STUDIO_G2_BETA_{}_LAUNCHER_BUNDLE.zip".format
    server = Server(folder)
    server.publish_launcher()
    before, after = (json.loads((folder / f"{n}.json").read_text(encoding="utf-8-sig")) for n in (target - 1, target))
    after.pop("delta", None)
    if not (before.get("delta") or {}).get("steps"):
        before.pop("delta", None)
    (folder / "antes.json").write_text(json.dumps(before), encoding="utf-8")
    (folder / "depois.json").write_text(json.dumps(after), encoding="utf-8")
    delta = folder / "acumulado.zip"
    after = prepare_delta(folder / name(target - 1), folder / name(target), folder / "antes.json", folder / "depois.json", delta)
    print("Pacote acumulado:", delta.stat().st_size >> 20, "MB; serve para", after["delta"]["from_versions"])
    after["delta"]["url"] = f"{server.url}/acumulado.zip"
    after["bundle"]["url"] = f"{server.url}/{name(target)}"
    with ZipFile(folder / name(target)) as archive:
        expected = {path: digest for path, (_item, digest) in _bundle_members(archive).items()}
    pc = Computer(folder / "pc", server, "beta", on_main("launcher/files/SRStudioLauncher.ps1"), NEW_BOOTSTRAP.read_bytes())
    old = json.loads((folder / f"{start}.json").read_text(encoding="utf-8-sig"))
    old.pop("delta", None)
    old["bundle"]["url"] = f"{server.url}/{name(start)}"
    server.put("beta/manifest.json", json.dumps(old).encode())
    assert pc.open()["version"].endswith(f".{start}")
    server.put("beta/manifest.json", json.dumps(after).encode())
    Quiet.seen.clear()
    began = time.monotonic()
    state = pc.open()
    took = time.monotonic() - began
    assert state["version"].endswith(f".{target}") and state["distribution"] == "delta", (state, pc.log()[-2000:])
    assert f"/{name(target)}" not in Quiet.seen
    # O Windows não distingue maiúsculas no nome: o arquivo trocado mantém o nome que já tinha.
    got = {path.casefold(): digest for path, digest in pc.files().items()}
    wrong = [path for path, digest in expected.items() if got.get(path.casefold()) != digest]
    extra = sorted(set(got) - {path.casefold() for path in expected})
    assert not wrong and not extra, (wrong[:10], extra[:10])
    print(f"OK  {start} -> {target}: {len(expected)} arquivos iguais aos do pacote completo, baixando {delta.stat().st_size >> 20} MB, em {took:.0f} s")
    print("Lista de atualização:", len(json.dumps(after, ensure_ascii=False, separators=(",", ":"))) >> 10, "KB;", len(after["delta"]["delete"]), "arquivos saem do PC")
    if target >= 127:  # o programa que ficou no PC depois da atualização tem de abrir todas as partes
        report = folder / "programa.json"
        code = subprocess.run([str(pc.app / ENTRY), "--self-check", str(report)], timeout=300, check=False).returncode
        assert code == 0, report.read_text(encoding="utf-8") if report.is_file() else code
        print("OK  programa atualizado passou na própria conferência")
    print(pc.log()[-600:])


if __name__ == "__main__":
    if sys.argv[1] == "casos":
        small_cases()
    else:
        real_case(Path(sys.argv[2]).resolve(), int(sys.argv[3]), int(sys.argv[4]))
