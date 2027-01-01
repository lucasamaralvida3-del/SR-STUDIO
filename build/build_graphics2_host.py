from __future__ import annotations

"""Build reprodutível do host Qt separado do SR Graphics Engine 2.

O Studio principal usa Tk. Este build empacota somente o host Qt Quick em um
bundle onedir para que o launcher opcional possa iniciar outro processo sem
carregar Qt dentro do processo Tk. O modo onedir evita extração temporária a
cada abertura e mantém DLLs/plugins Qt explícitos para diagnóstico/reparo.
"""

from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import json
import os
import platform
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ENTRY = ROOT / "build" / "graphics2_host_entry.py"
DEFAULT_DIST = ROOT / "dist" / "graphics2-host"
HOST_NAME = "SRGraphicsEngine2Host"
QT_RUNTIME_MODULES = (
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtQml",
    "PySide6.QtQuick",
)
QT_EXCLUDED_MODULES = (
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
)
# Partes do Qt que nenhuma tela do Estúdio importa. Os nomes valem para DLL (Qt6Nome*), módulo Python (QtNome*)
# e pasta QML; o teste ``--screens-probe`` abre todas as telas do pacote pronto e barra a publicação se faltar algo.
QT_UNUSED_FAMILIES = (
    "3D", "Quick3D", "Charts", "DataVisualization", "Graphs", "Location", "Positioning", "Pdf", "VirtualKeyboard",
    "RemoteObjects", "Scxml", "Sensors", "SpatialAudio", "TextToSpeech", "WebChannel", "WebSockets", "WebView",
    "SerialPort", "SerialBus", "Bluetooth", "Nfc", "HttpServer", "LabsStyleKit", "QuickTest",
)
QT_UNUSED_PLUGINS = ("assetimporters", "geometryloaders", "geoservices", "position", "renderers", "renderplugins", "sceneparsers", "sensors", "texttospeech")
# O OpenCV só recorta fotos aqui; ler e gravar vídeo é com o PyAV.
UNUSED_LIBRARIES = ("opencv_videoio_ffmpeg*.dll",)
QT_BUILD_ARTIFACT_PREFIXES = (
    "objects-Debug",
    "objects-RelWithDebInfo",
    "objects-Release",
    "objects-MinSizeRel",
)


@dataclass(slots=True, frozen=True)
class HostBuildManifest:
    schema: str
    engine_version: str
    platform: str
    architecture: str
    executable: str
    executable_sha256: str
    files: int
    bytes: int
    pyinstaller: str
    runtime_manifest: str
    runtime_manifest_sha256: str


def pyinstaller_args(
    *,
    dist_root: Path,
    work_root: Path,
    spec_root: Path,
    console: bool = False,
) -> list[str]:
    # Deliberadamente NÃO usamos ``--collect-all PySide6``. Esse modo inclui
    # módulos sem relação com o editor (por exemplo QtWebEngine) e fazia o host
    # ultrapassar 700 MB. Os hooks oficiais do PyInstaller ainda podem copiar
    # plugins/QML WebEngine através de QtQml; essa sobra é removida após COLLECT
    # e antes da geração do catálogo SHA-256, com smoke real do editor como gate.
    args = [
        str(ENTRY),
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        HOST_NAME,
        "--distpath",
        str(dist_root),
        "--workpath",
        str(work_root),
        "--specpath",
        str(spec_root),
        "--paths",
        str(SRC),
        "--collect-data",
        "srstudio",
        "--collect-submodules",
        "srstudio.graphics2",
        "--collect-all",
        "withoutbg",
        "--collect-all",
        "onnxruntime",
        "--collect-all",  # gerador de vídeo (encarte animado)
        "av",
    ]
    # Motor de foto: --collect-data não leva bibliotecas em todos os sistemas.
    for library in sorted((SRC / "srstudio" / "graphics2" / "native").glob("*sr_foto*")):
        args.extend(["--add-binary", f"{library}{os.pathsep}srstudio/graphics2/native"])
    # Modelos que reconhecem o produto na foto (tools/fetch_cutout_model.py). Sem eles o Estúdio abre, mas não recorta.
    for model in sorted((SRC / "srstudio" / "graphics2" / "native").glob("*.onnx")):
        args.extend(["--add-data", f"{model}{os.pathsep}srstudio/graphics2/native"])
    for module in QT_RUNTIME_MODULES:
        args.extend(["--hidden-import", module])
    for module in QT_EXCLUDED_MODULES:
        args.extend(["--exclude-module", module])
    args.extend(
        [
            "--noupx",
            "--console" if console else "--windowed",
        ]
    )
    icon = ROOT / "staging" / "logo_update" / "source" / "SR_Studio.ico"
    if icon.is_file():
        args.extend(["--icon", str(icon)])
    return args


def prune_qt_build_artifacts(bundle_dir: str | Path) -> tuple[Path, ...]:
    """Remove artefatos de compilação Qt que não pertencem ao runtime."""

    root = Path(bundle_dir).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    candidates = sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_dir() and path.name.startswith(QT_BUILD_ARTIFACT_PREFIXES)
        ),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    removed: list[Path] = []
    for path in candidates:
        if not path.exists():
            continue
        shutil.rmtree(path)
        removed.append(path)
    return tuple(removed)


def prune_unused_qt_components(bundle_dir: str | Path) -> tuple[Path, ...]:
    """Remove somente o componente Qt WebEngine, que o editor G2 não importa.

    ``hook-PySide6.QtQml`` pode copiar a árvore QML completa e puxar WebEngine
    indiretamente. A poda acontece depois do COLLECT e antes do manifesto de
    runtime. O release smoke subsequente carrega o ``GraphicsEditor.qml`` real;
    portanto uma dependência QML necessária removida aqui quebra o gate.
    """

    root = Path(bundle_dir).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    marker = "webengine"
    removed: list[Path] = []

    # Remova diretórios inteiros primeiro (por exemplo qml/QtWebEngine), do mais
    # profundo para o mais raso. Isso evita deixar plugins/resources órfãos.
    directories = sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_dir() and marker in path.relative_to(root).as_posix().casefold()
        ),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for path in directories:
        if not path.exists():
            continue
        shutil.rmtree(path)
        removed.append(path)

    # Em seguida remova executáveis, DLLs, PAKs, traduções e wrappers Python
    # cujo próprio caminho identifica explicitamente WebEngine.
    files = sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file() and marker in path.relative_to(root).as_posix().casefold()
        ),
        key=lambda path: path.as_posix().casefold(),
    )
    for path in files:
        if not path.exists():
            continue
        path.unlink()
        removed.append(path)

    return tuple(removed)


def _unused_qt_name(name: str) -> bool:
    """``Qt6Charts.dll``, ``Qt6ChartsQml.dll``, ``QtCharts.pyd``, ``Qt63DCore.dll`` e pastas ``QtCharts``."""

    stem = name.split(".")[0]
    for prefix in ("Qt6", "Qt"):
        if stem.startswith(prefix):
            return any(stem[len(prefix):].startswith(family) for family in QT_UNUSED_FAMILIES)
    return False


def prune_unused_parts(bundle_dir: str | Path) -> tuple[tuple[str, int], ...]:
    """Tira do pacote as famílias do Qt e as bibliotecas sem uso. Devolve o que saiu e o tamanho."""

    root = Path(bundle_dir).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)
    doomed: set[Path] = set()
    for qt in (path for path in root.rglob("PySide6") if path.is_dir()):
        doomed |= {path for path in qt.iterdir() if path.is_file() and _unused_qt_name(path.name)}
        for qml in (path for path in qt.rglob("qml") if path.is_dir()):
            doomed |= {path for path in qml.iterdir() if path.is_dir() and _unused_qt_name(path.name)}
            doomed |= {qml / "QtQuick" / name for name in ("VirtualKeyboard", "Pdf", "Scene2D", "Scene3D") if (qml / "QtQuick" / name).is_dir()}
        for plugins in (path for path in qt.rglob("plugins") if path.is_dir()):
            doomed |= {plugins / name for name in QT_UNUSED_PLUGINS if (plugins / name).is_dir()}
            doomed |= set(plugins.glob("platforminputcontexts/*virtualkeyboard*")) | set(plugins.glob("imageformats/qpdf*"))
    for pattern in UNUSED_LIBRARIES:
        doomed |= set(root.rglob(pattern))
    removed: list[tuple[str, int]] = []
    for path in sorted(doomed):
        size = path.stat().st_size if path.is_file() else sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
        shutil.rmtree(path) if path.is_dir() else path.unlink()
        removed.append((path.relative_to(root).as_posix(), size))
    return tuple(removed)


def reject_unexpected_qt_payload(bundle_dir: str | Path) -> None:
    """Falha se qualquer payload WebEngine sobreviver à poda do host G2."""

    root = Path(bundle_dir).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)
    found = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if "webengine" in path.relative_to(root).as_posix().casefold()
    )
    if found:
        raise RuntimeError(
            "Payload Qt WebEngine não utilizado permaneceu no Graphics2Host: " + ", ".join(found[:20])
        )


def build(
    output: str | Path = DEFAULT_DIST,
    *,
    clean: bool = True,
    console: bool = False,
) -> HostBuildManifest:
    if os.name != "nt":
        raise RuntimeError("O host de distribuição Windows deve ser compilado no Windows.")
    if not ENTRY.is_file():
        raise FileNotFoundError(ENTRY)

    try:
        import PyInstaller
        import PyInstaller.__main__
    except Exception as exc:
        raise RuntimeError("Instale o extra de build: pip install -e '.[graphics2-build]'.") from exc

    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    from srstudio.graphics2 import ENGINE_VERSION
    from srstudio.graphics2.host_runtime import write_runtime_manifest

    output_root = Path(output).resolve()
    dist_root = output_root
    work_root = ROOT / ".build" / "graphics2-host" / "work"
    spec_root = ROOT / ".build" / "graphics2-host" / "spec"
    bundle = dist_root / HOST_NAME

    if clean:
        shutil.rmtree(bundle, ignore_errors=True)
        shutil.rmtree(work_root, ignore_errors=True)
        shutil.rmtree(spec_root, ignore_errors=True)
    dist_root.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)
    spec_root.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(ROOT / "build"))
    from version_file import write_version_file
    import srstudio

    identity = write_version_file(
        work_root.parent / "versao.txt",
        description="SR Studio - Estúdio de encartes",
        filename=f"{HOST_NAME}.exe",
        version_name=srstudio.__version_name__ or srstudio.__version__,
    )
    PyInstaller.__main__.run(
        [
            *pyinstaller_args(dist_root=dist_root, work_root=work_root, spec_root=spec_root, console=console),
            "--version-file",
            str(identity),
        ]
    )

    executable = bundle / f"{HOST_NAME}.exe"
    if not executable.is_file():
        raise RuntimeError(f"PyInstaller não gerou o executável esperado: {executable}")

    build_artifacts = prune_qt_build_artifacts(bundle)
    if build_artifacts:
        print(f"Qt build artifacts removidos: {len(build_artifacts)}")
    unused_components = prune_unused_qt_components(bundle)
    if unused_components:
        print(f"Qt WebEngine não utilizado removido: {len(unused_components)} item(ns)")
    reject_unexpected_qt_payload(bundle)
    unused = prune_unused_parts(bundle)
    print(f"Partes sem uso removidas: {len(unused)} item(ns), {sum(size for _, size in unused) / 1e6:.1f} MB")

    # O manifesto de runtime vive dentro do próprio bundle e cataloga todas as
    # DLLs/plugins/QML APÓS a poda. O manifesto externo referencia esse catálogo.
    runtime_manifest_path = write_runtime_manifest(
        bundle,
        engine_version=ENGINE_VERSION,
        executable=executable.name,
    )
    files = [item for item in bundle.rglob("*") if item.is_file()]
    total_bytes = sum(item.stat().st_size for item in files)
    manifest = HostBuildManifest(
        schema="srstudio/graphics2-host-build-2",
        engine_version=ENGINE_VERSION,
        platform=platform.system(),
        architecture=platform.machine(),
        executable=str(executable.relative_to(dist_root)).replace("\\", "/"),
        executable_sha256=_sha256_file(executable),
        files=len(files),
        bytes=total_bytes,
        pyinstaller=str(getattr(PyInstaller, "__version__", "unknown")),
        runtime_manifest=str(runtime_manifest_path.relative_to(dist_root)).replace("\\", "/"),
        runtime_manifest_sha256=_sha256_file(runtime_manifest_path),
    )
    manifest_path = dist_root / "graphics2-host-manifest.json"
    manifest_path.write_text(json.dumps(asdict(manifest), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Graphics Engine 2 host: {executable}")
    print(f"Manifest: {manifest_path}")
    print(f"Runtime integrity: {runtime_manifest_path}")
    print(f"Bundle: {manifest.files} arquivo(s) · {manifest.bytes} bytes")
    return manifest


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Empacota o host Qt do SR Graphics Engine 2 para Windows.")
    parser.add_argument("--output", type=Path, default=DEFAULT_DIST)
    parser.add_argument("--no-clean", action="store_true")
    parser.add_argument("--console", action="store_true", help="Mantém console para diagnóstico do bundle.")
    parser.add_argument("--print-args", action="store_true", help="Mostra os argumentos PyInstaller e não compila.")
    args = parser.parse_args(argv)
    if args.print_args:
        for item in pyinstaller_args(
            dist_root=args.output.resolve(),
            work_root=(ROOT / ".build" / "graphics2-host" / "work"),
            spec_root=(ROOT / ".build" / "graphics2-host" / "spec"),
            console=args.console,
        ):
            print(item)
        return 0
    try:
        build(args.output, clean=not args.no_clean, console=args.console)
    except Exception as exc:
        print(f"Graphics Engine 2 host build: ERRO: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
