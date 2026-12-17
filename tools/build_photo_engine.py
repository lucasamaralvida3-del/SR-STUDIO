#!/usr/bin/env python3
"""Compila o motor de foto (native/foto) e põe a biblioteca onde o estúdio procura. Precisa do Rust."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE, TARGET = ROOT / "native" / "foto", ROOT / "src" / "srstudio" / "graphics2" / "native"
RUST = "1.95.0"


def main() -> int:
    run = lambda *words, **more: subprocess.run([words[0], f"+{RUST}", *words[1:]], cwd=SOURCE, check=True, **more)  # noqa: E731
    subprocess.run(["rustup", "toolchain", "install", RUST, "--profile", "minimal"], check=True)
    run("cargo", "test", "--release", "--locked")
    run("cargo", "build", "--release", "--locked")
    sys.path.insert(0, str(ROOT / "src"))
    from srstudio.graphics2 import photo_engine
    built = SOURCE / "target" / "release" / photo_engine.NAMES.get(sys.platform, "libsr_foto.so")
    shutil.copy2(built, TARGET / built.name)
    parts = run("cargo", "tree", "--locked", "-e", "normal", "--prefix", "none", "-f", "{p}: {l}", capture_output=True, text=True).stdout
    names = sorted({line.replace(" (*)", "").split(" (http")[0] + " | " + line.rsplit(": ", 1)[-1].replace(" (*)", "") for line in parts.splitlines() if ": " in line and "sr-foto" not in line})
    (TARGET / "COMPONENTES.txt").write_text("Componentes do motor de foto e suas licenças\n\n" + "\n".join(names) + "\n", encoding="utf-8")
    assert photo_engine.available(), "A biblioteca foi compilada, mas não abriu."
    print(f"{built.name}: {built.stat().st_size // 1024} KB, {len(names)} componentes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
