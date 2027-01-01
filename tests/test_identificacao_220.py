"""Beta 2.20: o programa sai com nome, empresa e versão, e passa pelo antivírus antes de ser publicado."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build"))

import version_file  # noqa: E402


@pytest.mark.parametrize("name, numbers", [("Beta 2.20", (2, 20, 0, 0)), ("5.0.0-beta7.post57", (5, 0, 0, 7)), ("", (0, 0, 0, 0)), ("Beta 99999", (65535, 0, 0, 0))])
def test_version_numbers_fit_what_windows_accepts(name, numbers):
    assert version_file.version_numbers(name) == numbers


def test_identity_has_name_company_and_version(tmp_path):
    path = version_file.write_version_file(tmp_path / "a" / "versao.txt", description="SR Studio", filename="SR Studio 5.exe", version_name="Beta 2.20")
    text = path.read_text(encoding="utf-8")
    ast.parse(text)
    for piece in ("'CompanyName', 'Supermercado Rodrigues'", "'OriginalFilename', 'SR Studio 5.exe'", "'FileVersion', '2.20.0.0'", "'ProductVersion', 'Beta 2.20'"):
        assert piece in text


def test_both_programs_are_identified_and_read_back():
    shell, host = ((ROOT / "build" / name).read_text(encoding="utf-8") for name in ("build_shell.py", "build_graphics2_host.py"))
    assert "--version-file" in shell and "--version-file" in host and shell.count("    check_identity(") == 2


def test_nothing_is_published_without_the_antivirus():
    steps = (ROOT / ".github/workflows/beta-220-release.yml").read_text(encoding="utf-8")
    scan, refuse, close = steps.index("tools/scan_with_defender.ps1"), steps.index("nao liberou o pacote"), steps.index("Compress-Archive")
    assert scan < refuse < close
    script = (ROOT / "tools/scan_with_defender.ps1").read_text(encoding="utf-8")
    assert "-DisableRemediation" in script and script.index("$seen -notmatch $accused") < script.index("-File $target")
    assert "EICAR-STANDARD-ANTIVIRUS" not in script  # inteiro, o próprio repositório seria acusado
