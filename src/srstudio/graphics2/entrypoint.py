from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import tempfile
import uuid

import srstudio
from srstudio.diagnostics.crash_guard import CrashGuard

from . import ENGINE_VERSION
from . import item_slot_host as qt_host

LOGGER_NAME = "srstudio.graphics2"


def _writable_directory(candidate: Path) -> Path:
    candidate.mkdir(parents=True, exist_ok=True)
    probe = candidate / f".srstudio-write-probe-{uuid.uuid4().hex}"
    try:
        probe.write_bytes(b"")
    finally:
        probe.unlink(missing_ok=True)
    return candidate


def diagnostics_root() -> Path:
    configured = str(os.environ.get("SR_STUDIO_G2_DIAGNOSTICS_ROOT") or "").strip()
    preferred = Path(configured).expanduser() if configured else Path.home() / ".srstudio5" / "diagnostics-g2"
    fallback = Path(tempfile.gettempdir()) / "SRStudio" / "diagnostics-g2"
    last_error: OSError | None = None
    for candidate in (preferred, fallback):
        try:
            return _writable_directory(candidate)
        except OSError as exc:
            last_error = exc
    raise OSError(f"Não foi possível obter diretório gravável de diagnóstico G2: {last_error}")


def configure_logging(root: Path | None = None) -> tuple[logging.Logger, Path]:
    target_root = _writable_directory((root or diagnostics_root()).resolve())
    log_path = target_root / "graphics2.log"
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    marker = str(log_path)
    if not any(getattr(handler, "_srstudio_log_path", "") == marker for handler in logger.handlers):
        handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler._srstudio_log_path = marker  # type: ignore[attr-defined]
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
    logging.captureWarnings(True)
    return logger, log_path


def version_string() -> str:
    release_label = str(getattr(srstudio, "__release_label__", "") or "").strip()
    distribution = str(getattr(srstudio, "__distribution_version__", "") or "").strip()
    details = [f"SR Studio {srstudio.__version__}", f"Graphics Engine 2 {ENGINE_VERSION}"]
    if release_label:
        details.append(release_label)
    if distribution:
        details.append(distribution)
    return " | ".join(details)


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw in (["--version"], ["-V"]):
        print(version_string())
        return 0
    if raw[:1] == ["--video-probe"]:
        from .video_gpu import probe_main

        return probe_main(raw[1:])
    if raw == ["--photo-probe"]:  # o instalador confere se o motor de foto abre
        from .photo_engine import available

        return 0 if available() else 3
    if raw == ["--cutout-probe"]:  # o pacote confere se o recorte reconhece um produto de verdade
        from .product_cutout import probe

        return 0 if probe() else 3
    if raw[:1] == ["--mobile-job"]:  # pedido do celular, sem janela
        from .mobile_job import main as mobile_job

        return mobile_job(raw[1:])
    if "--release-smoke" in raw:
        raw.remove("--release-smoke")
        from .release_smoke import main as smoke_main

        return smoke_main(raw)

    from srstudio.core import steady_files
    from srstudio.diagnostics.error_log import watch_threads
    steady_files.install()
    watch_threads(Path.home() / ".srstudio5" / "logs")  # tarefa em segundo plano que falha também deixa registro
    logger, log_path = configure_logging()
    action = "startup"
    source = ""
    module = "srstudio.graphics2.entrypoint"
    guard = CrashGuard(
        diagnostics_root(),
        version=f"srstudio={srstudio.__version__}; graphics2={ENGINE_VERSION}",
    )
    guard.install(lambda: source, lambda: action, lambda: module)

    try:
        args = qt_host.build_parser().parse_args(raw)
        source = str(args.source or "")
        logger.info(
            "startup version=%s engine=%s source=%s graphics_api=%s frozen=%s",
            srstudio.__version__,
            ENGINE_VERSION,
            source or "<new>",
            args.graphics_api,
            bool(getattr(sys, "frozen", False)),
        )
        if args.probe_graphics_api:
            action = "graphics-api-probe"
            module = "srstudio.graphics2.qt_host.probe_graphics_api"
            probe = qt_host.probe_graphics_api(args.graphics_api)
            print(f"SR Graphics Engine 2 GPU: solicitado={probe.requested} | resolvido={probe.resolved}")
            logger.info("graphics probe requested=%s resolved=%s", probe.requested, probe.resolved)
            return 0

        action = "load-project"
        module = "srstudio.graphics2.qt_host.load_launch_context"
        context = qt_host.load_launch_context(args.source, project_name=args.project_name)
        action = "qt-editor"
        module = "srstudio.graphics2.qt_host.launch_qt_quick_editor"
        return qt_host.launch_qt_quick_editor(
            context.document,
            graphics_api=args.graphics_api,
            launch_context=context,
        )
    except Exception as exc:
        logger.exception("fatal action=%s source=%s module=%s", action, source or "<new>", module)
        guard.capture(
            type(exc),
            exc,
            exc.__traceback__,
            source,
            action=action,
            module=module,
        )
        print(
            f"SR Graphics Engine 2: ERRO: {exc} | diagnóstico: {log_path}",
            file=sys.stderr,
        )
        return 2
    finally:
        guard.uninstall()


if __name__ == "__main__":
    raise SystemExit(main())
