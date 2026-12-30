from __future__ import annotations

"""Beta 1.27: o pacote não leva duas cópias do Qt nem partes que nenhuma tela usa."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import ast
import re

import srstudio
from studio_qml import editor_source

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


def test_a_refused_phone_always_hears_the_reason(tmp_path):
    """O celular manda o pedido em duas partes; a recusa não pode sair com dados ainda por ler."""
    import socket
    from threading import Thread

    from srstudio.mobile.receiver import REQUEST_PATH, RequestServer
    from srstudio.mobile.requests import RequestStore

    server = RequestServer(("127.0.0.1", 0), RequestStore(tmp_path / "pedidos.sqlite3"), "codigo-certo")
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        for path, code, expected in ((REQUEST_PATH, "errado", b" 401 "), (REQUEST_PATH + "/x", "codigo-certo", b" 404 ")):
            with socket.create_connection(server.server_address, timeout=5) as phone:
                head = f"POST {path} HTTP/1.1\r\nHost: pc\r\nAuthorization: Bearer {code}\r\nContent-Type: application/json\r\nContent-Length: 4000\r\n\r\n"
                phone.sendall(head.encode())
                phone.settimeout(.3)
                try:
                    early = phone.recv(10)
                except TimeoutError:
                    early = b""
                assert early == b""  # ainda falta a segunda parte
                phone.settimeout(5)
                phone.sendall(b"x" * 4000)
                assert expected in phone.recv(4000).split(b"\r\n")[0] + b" "
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_editor_parts_receive_the_window_and_never_themselves():
    """`host: host` dentro de uma parte aponta para ela mesma, e propriedade repetida impede a tela de abrir."""
    folder = SRC / "srstudio/graphics2/qml"
    parts = {path.stem for path in folder.glob("*.qml") if "required property var host" in path.read_text(encoding="utf-8")}
    assert {"ExportDialog", "CheckPanel", "LifeButton", "TalkPopup"} <= parts
    for path in folder.glob("*.qml"):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"\bhost: host\b", source), path.name
        assert not re.search(r"\bhost: [\w.]+; host:", source), path.name
        for name, inside in re.findall(r"^[ \w:]*?\b([A-Z]\w+) \{((?:[^\n]*\n){3})", source, re.M):
            if name in parts and name != path.stem:
                assert "host:" in inside, f"{path.name}: {name} sem a janela"
    assert len(editor_source().splitlines()) < 5900
    # Na 1.40 a tela foi dividida em peças: nenhuma pode voltar a juntar tudo.
    sizes = {path.name: len(path.read_text(encoding="utf-8").splitlines()) for path in folder.glob("*.qml")}
    assert sizes.pop("GraphicsEditor.qml") < 2500 and max(sizes.values()) < 1300, sizes


def test_dark_studio_draws_its_own_buttons_and_light_stays_as_it_was(tmp_path, monkeypatch):
    from srstudio.graphics2.qt_host import choose_control_style
    from srstudio.settings.store import SettingsStore

    import os
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("QT_QUICK_CONTROLS_STYLE", "x")
    monkeypatch.delenv("QT_QUICK_CONTROLS_STYLE")
    choose_control_style()
    assert "QT_QUICK_CONTROLS_STYLE" not in os.environ
    SettingsStore().update(theme="dark")
    choose_control_style()
    assert os.environ["QT_QUICK_CONTROLS_STYLE"] == "Fusion"


def test_update_list_stays_small_enough_to_be_read_back():
    import json
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from promote_g2_beta68_launcher import manifest_text

    small = {"version": "a", "delta": {"delete": ["x"]}}
    assert manifest_text(small) == json.dumps(small, ensure_ascii=False, indent=2) + "\n"
    names = [f"SRStudio5/_internal/PySide6/qml/QtQuick/Controls/arquivo-{i:05d}.qml" for i in range(3800)]
    big = {"delta": {"delete": names, "steps": [{"removed": names}]}}
    text = manifest_text(big)
    assert json.loads(text) == big and len(text) < 700_000
    try:
        manifest_text({"delta": {"delete": names * 4}})
    except ValueError:
        pass
    else:
        raise AssertionError("Lista grande demais foi aceita")


def test_a_name_that_only_changed_its_capitals_is_not_deleted():
    """O atualizador recusa a mesma lista com o arquivo trocado e apagado, e aí baixa o pacote inteiro."""
    import sys
    from types import SimpleNamespace
    sys.path.insert(0, str(ROOT / "tools"))
    from promote_g2_beta68_launcher import _delta_plan

    item = SimpleNamespace(compress_size=10)
    old = {"a/vcruntime140.dll": (item, "1"), "a/sai.dll": (item, "2"), "a/fica.dll": (item, "3")}
    new = {"a/VCRUNTIME140.dll": (item, "1"), "a/fica.dll": (item, "3")}
    _steps, changed, removed = _delta_plan({"version": "x1"}, {"version": "x2"}, old, new)
    assert changed == ["a/VCRUNTIME140.dll"] and removed == ["a/sai.dll"]


def test_the_barcode_reader_takes_its_own_library(tmp_path, monkeypatch):
    """Beta 2.0: o numpy traz uma DLL com o mesmo nome; o empacotador guardava só a dele e o leitor não abria."""
    from types import SimpleNamespace

    import pytest

    shell = _load("build_shell")
    package, libraries = tmp_path / "zxingcpp", tmp_path / "zxing_cpp.libs"
    package.mkdir()
    libraries.mkdir()
    (libraries / "msvcp140-abc.dll").write_bytes(b"MZ")
    monkeypatch.setattr(shell, "find_spec", lambda _name: SimpleNamespace(origin=str(package / "__init__.py")))
    assert shell.wheel_libraries("zxingcpp", "zxing_cpp.libs") == ["--add-binary", f"{libraries / 'msvcp140-abc.dll'}{shell.os.pathsep}zxing_cpp.libs"]
    monkeypatch.setattr(shell, "find_spec", lambda _name: None)
    with pytest.raises(RuntimeError, match="Falta instalar"):
        shell.wheel_libraries("zxingcpp", "zxing_cpp.libs")
