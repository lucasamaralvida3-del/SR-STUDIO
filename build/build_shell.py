from __future__ import annotations

"""Empacota o programa principal (Tk) e junta o Estúdio, que é um processo à parte.

O Estúdio leva o Qt, o vídeo e o recorte de fotos. O programa principal não usa nada disso: antes ele carregava uma
segunda cópia, com o navegador do Qt junto, e quase metade do download era repetição.
"""

from importlib.util import find_spec
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "SR Studio 5"
ENTRY = ROOT / "src/srstudio/app/turbo_posters.py"
ONLY_IN_STUDIO = ("PySide6", "shiboken6", "av", "cv2", "onnxruntime", "withoutbg", "huggingface_hub", "hf_xet")
ASSETS = ("brand", "poster_templates", "fonts")


def wheel_libraries(module: str, folder: str) -> list[str]:
    """As DLLs que um pacote traz na pasta vizinha dele: o PyInstaller não leva todas sozinho (o leitor de código de barras abria só aqui)."""
    spec = find_spec(module)
    if spec is None or not spec.origin:
        raise RuntimeError(f"Falta instalar {module}.")
    found = sorted((Path(spec.origin).parents[1] / folder).glob("*.dll"))
    return [part for dll in found for part in ("--add-binary", f"{dll}{os.pathsep}{folder}")]


def pyinstaller_args() -> list[str]:
    args = [str(ENTRY), "--noconfirm", "--clean", "--windowed", "--name", NAME, "--paths", str(ROOT / "src"),
            "--collect-all", "pypdfium2", "--collect-all", "pypdfium2_raw", "--icon", str(ROOT / "src/srstudio/assets/brand/SR_Studio.ico"),
            "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / ".build/shell/work"), "--specpath", str(ROOT / ".build/shell/spec")]
    # A conferência do pacote abre cada parte do programa; o que só é importado dentro de uma função também vai junto.
    for package in ("app", "core", "diagnostics", "importers", "mobile", "posters", "products", "projects", "settings", "updater", "validation", "workflows"):
        args += ["--collect-submodules", f"srstudio.{package}"]
    for name in ASSETS:
        args += ["--add-data", f"{ROOT / 'src/srstudio/assets' / name}{os.pathsep}srstudio/assets/{name}"]
    args += wheel_libraries("zxingcpp", "zxing_cpp.libs")
    for name in ONLY_IN_STUDIO:
        args += ["--exclude-module", name]
    return args


def identity_args(target: Path, description: str, filename: str) -> list[str]:
    """Nome, empresa e versão dentro do programa (build/version_file.py)."""
    sys.path[:0] = [str(ROOT / "build"), str(ROOT / "src")]
    from version_file import write_version_file
    import srstudio

    name = srstudio.__version_name__ or srstudio.__version__
    return ["--version-file", str(write_version_file(target, description=description, filename=filename, version_name=name))]


def check_identity(exe: Path) -> None:
    """Lê de volta do programa pronto: sem a identificação a publicação para aqui."""
    from PyInstaller.utils.win32.versioninfo import read_version_info_from_executable

    info = str(read_version_info_from_executable(str(exe)) or "")
    missing = [word for word in ("Supermercado Rodrigues", exe.name) if word not in info]
    if missing:
        raise RuntimeError(f"{exe.name} saiu sem identificação: falta {', '.join(missing)}.")
    print(f"IDENTIFICADO|{exe.name}")


def sizes(folder: Path, top: int = 14) -> list[tuple[str, float]]:
    totals = {}
    for item in folder.iterdir():
        totals[item.name] = item.stat().st_size if item.is_file() else sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
    return [(name, round(size / 1e6, 1)) for name, size in sorted(totals.items(), key=lambda row: -row[1])[:top]]


def reject_studio_parts(app: Path) -> None:
    """O programa principal não pode voltar a crescer sem ninguém perceber."""
    left = [name for name in ONLY_IN_STUDIO if any((app / "_internal" / name).rglob("*.*"))] if (app / "_internal").is_dir() else []
    if left:
        raise RuntimeError("Partes só do Estúdio voltaram para o programa principal: " + ", ".join(left))


def check_program(exe: Path, *args: str, timeout: int) -> int:
    return subprocess.run([str(exe), *args], timeout=timeout, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Empacota o SR Studio (programa principal e Estúdio) para Windows.")
    parser.add_argument("--studio", type=Path, default=ROOT / "dist/graphics2-host/SRGraphicsEngine2Host", help="Estúdio já montado")
    parser.add_argument("--report", type=Path, default=ROOT / "review/pacote")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("O pacote do Windows tem de ser montado no Windows.")
    import PyInstaller.__main__

    PyInstaller.__main__.run([*pyinstaller_args(), *identity_args(ROOT / ".build/shell/versao.txt", "SR Studio", f"{NAME}.exe")])
    app = ROOT / "dist" / NAME
    check_identity(app / f"{NAME}.exe")
    check_identity(app.parent / "graphics2-host/SRGraphicsEngine2Host/SRGraphicsEngine2Host.exe")
    reject_studio_parts(app)
    shutil.copytree(args.studio, app / "Graphics2Host", dirs_exist_ok=True)
    args.report.mkdir(parents=True, exist_ok=True)

    report = args.report / "programa.json"
    code = check_program(app / f"{NAME}.exe", "--self-check", str(report), timeout=300)
    print(report.read_text(encoding="utf-8") if report.is_file() else "sem relatório")
    if code != 0:
        raise RuntimeError(f"O programa principal não passou na própria conferência ({code}).")
    studio = args.report / "estudio"
    code = check_program(app / "Graphics2Host/SRGraphicsEngine2Host.exe", "--release-smoke", "--output-dir", str(studio), timeout=600)
    if code != 0:
        reason = (studio / "erro.txt").read_text(encoding="utf-8") if (studio / "erro.txt").is_file() else "sem relatório"
        raise RuntimeError(f"O Estúdio empacotado não abriu todas as telas ({code}): {reason}")
    result = json.loads((studio / "release-smoke.json").read_text(encoding="utf-8"))
    print(f"Estúdio: {len(result['screens'])} telas abertas, recorte de foto pronto.")
    total = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) / 1e6
    print(f"TAMANHO|instalado MB|{total:.0f}")
    for label, folder in (("programa", app / "_internal"), ("estudio", app / "Graphics2Host/_internal"), ("qt", app / "Graphics2Host/_internal/PySide6")):
        print(f"TAMANHO|{label}|{sizes(folder)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
