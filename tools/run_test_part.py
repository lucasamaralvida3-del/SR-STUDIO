#!/usr/bin/env python3
"""Divide a bateria de testes em partes iguais no tempo, para várias máquinas rodarem juntas.

Uso: ``run_test_part.py 2 4`` roda a segunda de quatro partes. Todo arquivo de teste fica em uma parte, e só em uma:
arquivo novo, sem tempo medido, entra sozinho. ``--measure junit.xml`` atualiza os tempos.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
TIMES = Path(__file__).with_name("test_times.json")
UNKNOWN = 3.0  # segundos de um arquivo ainda sem medida


def files() -> list[str]:
    """Os mesmos arquivos que o pytest acha sozinho em ``tests``."""
    return sorted({path.relative_to(ROOT).as_posix() for pattern in ("test_*.py", "*_test.py") for path in (ROOT / "tests").rglob(pattern)})


def split(names: list[str], times: dict[str, float], parts: int) -> list[list[str]]:
    """Os mais demorados primeiro, sempre na parte mais vazia. O resultado é sempre o mesmo."""
    found: list[list[str]] = [[] for _ in range(parts)]
    load = [0.0] * parts
    for name in sorted(names, key=lambda item: (-times.get(item, UNKNOWN), item)):
        place = load.index(min(load))
        found[place].append(name)
        load[place] += times.get(name, UNKNOWN) + .2
    return [sorted(part) for part in found]


def measured() -> dict[str, float]:
    return json.loads(TIMES.read_text(encoding="utf-8")) if TIMES.is_file() else {}


def measure(report: Path) -> dict[str, float]:
    total: dict[str, float] = {}
    known = {name[:-3].replace("/", "."): name for name in files()}
    for case in ElementTree.parse(report).iter("testcase"):
        if (name := known.get(".".join(case.get("classname", "").split(".")[:2]))):
            total[name] = total.get(name, 0) + float(case.get("time", 0))
    return {name: round(seconds, 1) for name, seconds in sorted(total.items())}


def main() -> int:
    if sys.argv[1] == "--measure":
        TIMES.write_text(json.dumps(measure(Path(sys.argv[2])), indent=0) + "\n", encoding="utf-8")
        return 0
    part, parts = int(sys.argv[1]), int(sys.argv[2])
    mine = split(files(), measured(), parts)[part - 1]
    print(f"Parte {part} de {parts}: {len(mine)} de {len(files())} arquivos", flush=True)
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "--durations=5", *mine, *sys.argv[3:]], cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
