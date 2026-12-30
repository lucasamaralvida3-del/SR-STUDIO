#!/usr/bin/env python3
"""Acha, nas publicações anteriores, o motor de foto já compilado e testado com exatamente a mesma fonte.

Compilar leva de cinco a sete minutos e a fonte quase nunca muda. O nome do arquivo guardado leva a impressão digital da fonte:
mudou uma letra em ``native/foto`` ou no modo de compilar, não acha nada, e a publicação compila e testa de novo.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("native/foto", "tools/build_photo_engine.py", "src/srstudio/graphics2/photo_engine.py")


def name() -> str:
    tree = subprocess.run(["git", "ls-tree", "-r", "HEAD", *SOURCES], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    assert "native/foto/src/lib.rs" in tree and "build_photo_engine.py" in tree and "photo_engine.py" in tree, "Fonte do motor de foto não encontrada"
    return f"motor-de-foto-{hashlib.sha256(tree.encode()).hexdigest()[:16]}"


def run_of(answer: dict, wanted: str) -> str:
    """A execução mais nova que guardou o motor: só deste repositório e só de um ramo de publicação."""
    found = [item for item in answer.get("artifacts", []) if item.get("name") == wanted and not item.get("expired") and (run := item.get("workflow_run") or {})
             and run.get("head_repository_id") == run.get("repository_id") and str(run.get("head_branch", "")).startswith("release/")]
    return str(max(found, key=lambda item: item["created_at"])["workflow_run"]["id"]) if found else ""


def main() -> int:
    wanted, run = name(), ""
    try:
        answer = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/artifacts?name={wanted}&per_page=100"], check=True, capture_output=True, text=True, encoding="utf-8").stdout
        run = run_of(json.loads(answer), wanted)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Sem consulta: {error}. Vai compilar.", file=sys.stderr)
    print(f"{wanted}: {'guardado na execução ' + run if run else 'vai compilar'}")
    if (output := os.environ.get("GITHUB_OUTPUT")):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"name={wanted}\nrun={run}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
