"""Beta 2.07: a publicação divide os testes em máquinas, mas nenhum pode ficar de fora."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import find_photo_engine  # noqa: E402
import run_test_part  # noqa: E402

WORKFLOW = (ROOT / ".github" / "workflows" / "beta-208-release.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize("parts", [1, 2, 4, 7])
def test_every_file_runs_in_one_part_and_only_one(parts):
    names = run_test_part.files()
    split = run_test_part.split(names, run_test_part.measured(), parts)
    assert sorted(name for part in split for name in part) == names and all(split) and len(names) > 370


def test_the_files_are_the_ones_pytest_finds():
    found = {path.relative_to(ROOT).as_posix() for path in (ROOT / "tests").rglob("*.py") if path.name.startswith("test_") or path.stem.endswith("_test")}
    assert found == set(run_test_part.files()) and "tests/test_publicacao_rapida_207.py" in found


def test_a_new_file_enters_alone_and_the_split_is_always_the_same():
    names, times = ["a", "b", "c", "new"], {"a": 100.0, "b": 60.0, "c": 50.0}
    assert run_test_part.split(names, times, 2) == run_test_part.split(names[::-1], times, 2) == [["a", "new"], ["b", "c"]]


def test_the_workflow_runs_all_the_parts_and_publishes_only_after_everything():
    assert "part: [1, 2, 3, 4]" in WORKFLOW and "run_test_part.py ${{ matrix.part }} 4" in WORKFLOW
    assert "needs: [testes, conferir, package]" in WORKFLOW and "continue-on-error: true" not in WORKFLOW.split("  testes:")[1].split("  conferir:")[0]


def test_the_engine_is_only_reused_from_a_release_of_this_repository():
    def made(run: int, **more) -> dict:
        info = {"id": run, "repository_id": 1, "head_repository_id": 1, "head_branch": "release/g2beta208", **more.pop("info", {})}
        return {"name": "motor-de-foto-x", "expired": False, "created_at": f"2026-12-{run:02}", "workflow_run": info, **more}

    find = find_photo_engine.run_of
    assert find({"artifacts": [made(10), made(12), made(11)]}, "motor-de-foto-x") == "12"
    bad = [made(20, expired=True), made(21, name="outro"), made(22, info={"head_repository_id": 9}), made(23, info={"head_branch": "dev/x"})]
    assert find({"artifacts": bad}, "motor-de-foto-x") == "" and find({}, "motor-de-foto-x") == ""


@pytest.mark.skipif(subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True).returncode != 0, reason="precisa do git")
def test_the_engine_name_follows_the_source():
    assert find_photo_engine.name() == find_photo_engine.name() and find_photo_engine.name().startswith("motor-de-foto-")


def test_o_nome_da_versao_e_o_do_ramo_publicado():
    """Copiar o arquivo da versão anterior e esquecer um número fazia o programa novo dizer que era o antigo."""
    import re

    number = re.search(r"branches: \[release/g2beta(\d)(\d\d)-", WORKFLOW)
    whole, name = "".join(number.groups()), "Beta " + ".".join(number.groups())
    assert WORKFLOW.startswith(f"name: {name} ")
    assert f'__version_name__ = "{name}"' in WORKFLOW and f'__release_label__ = "{name} - ' in WORKFLOW
    assert f'__distribution_version__ = "5.0.0-hybrid.g2beta.{whole}"' in WORKFLOW and f"Publicar {name}" in WORKFLOW
