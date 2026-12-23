from __future__ import annotations

"""Beta 1.27: o pacote não leva duas cópias do Qt nem partes que nenhuma tela usa."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import ast
import re

import srstudio

ROOT = Path(srstudio.__file__).resolve().parents[2]
SRC = ROOT / "src"


def _load(name: str):
    spec = spec_from_file_location(name, ROOT / "build" / f"{name}.py")
    module = module_from_spec(spec)
    import sys
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _touch(path: Path, size: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def test_unused_parts_leave_and_used_parts_stay(tmp_path):
    host = _load("build_graphics2_host")
    qt = tmp_path / "_internal/PySide6"
    gone = [_touch(qt / name) for name in ("Qt6Charts.dll", "Qt6ChartsQml.dll", "Qt63DCore.dll", "Qt6Quick3DPhysics.dll", "Qt6Pdf.dll", "Qt6VirtualKeyboard.dll",
                                           "qml/QtCharts/qmldir", "qml/QtQuick3D/a/b.qml", "qml/QtQuick/VirtualKeyboard/x.dll", "plugins/imageformats/qpdf.dll")]
    gone.append(_touch(tmp_path / "_internal/cv2/opencv_videoio_ffmpeg510_64.dll", 500))
    kept = [_touch(qt / name) for name in ("Qt6Core.dll", "Qt6Quick.dll", "Qt6QuickControls2.dll", "Qt6QuickLayouts.dll", "Qt6QuickDialogs2.dll", "Qt6QmlModels.dll", "QtQuick.pyd",
                                           "Qt6Network.dll", "Qt6OpenGL.dll", "Qt6Svg.dll", "qml/QtQuick/Controls/qmldir", "qml/QtQuick/Dialogs/qmldir", "qml/QtQuick/Layouts/qmldir",
                                           "plugins/imageformats/qwebp.dll", "plugins/platforms/qwindows.dll", "opengl32sw.dll")]
    kept.append(_touch(tmp_path / "_internal/cv2/cv2.pyd"))

    removed = host.prune_unused_parts(tmp_path)

    assert not any(path.exists() for path in gone)
    assert all(path.exists() for path in kept)
    assert sum(size for _, size in removed) == 10 * (len(gone) - 1) + 500


def test_no_screen_imports_a_part_that_leaves():
    host = _load("build_graphics2_host")
    asked = {line.split()[1] for screen in (SRC / "srstudio/graphics2/qml").rglob("*.qml") for line in screen.read_text(encoding="utf-8").splitlines() if re.match(r"import Qt", line)}
    asked |= {f"Qt{name}" for path in SRC.rglob("*.py") for name in re.findall(r"PySide6\.Qt(\w+)", path.read_text(encoding="utf-8"))}
    assert "QtQuick.Controls" in asked
    assert [name for name in asked if host._unused_qt_name(name)] == []
    assert not {"QtQuick.VirtualKeyboard", "QtQuick.Pdf", "QtQuick.Scene2D", "QtQuick.Scene3D"} & asked


def test_main_program_excludes_what_only_the_studio_uses():
    shell = _load("build_shell")
    args = shell.pyinstaller_args()
    pairs = list(zip(args, args[1:]))
    assert all(("--exclude-module", name) in pairs for name in ("PySide6", "av", "cv2", "onnxruntime", "withoutbg"))
    # Fora do pacote do Estúdio, ninguém importa essas bibliotecas direto.
    for path in (SRC / "srstudio").rglob("*.py"):
        if "graphics2" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [item.name for item in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
            assert not {name.split(".")[0] for name in names} & set(shell.ONLY_IN_STUDIO), path


def test_program_refuses_to_grow_back(tmp_path):
    shell = _load("build_shell")
    shell.reject_studio_parts(tmp_path)
    _touch(tmp_path / "_internal/PySide6/Qt6WebEngineCore.dll")
    try:
        shell.reject_studio_parts(tmp_path)
    except RuntimeError as error:
        assert "PySide6" in str(error)
    else:
        raise AssertionError("O Qt voltou para o programa principal sem aviso")


def test_program_checks_itself_without_the_studio_libraries(tmp_path):
    from srstudio.app import self_check

    report = self_check.check()
    assert report["falhas"] == {} and report["ok"] is True
    assert report["respostas"]["campanhas"] >= 40 and report["modulos"] > 100
    assert self_check.main([str(tmp_path / "programa.json")]) == 0
    assert '"ok": true' in (tmp_path / "programa.json").read_text(encoding="utf-8")
