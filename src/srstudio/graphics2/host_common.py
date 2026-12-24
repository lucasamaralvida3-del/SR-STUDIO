from __future__ import annotations

"""Apoio do ``qt_host``: abertura do projeto, conferências e o que as camadas da janela têm em comum."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any
import copy
import json

from srstudio.core.filenames import with_extension
from .autosave import source_autosave_root
from .command_router import GraphicsCommandRouter
from .model import GraphicsDocument
from .operations import GraphicsSession
from .quality import ProductionGateReport, inspect_production_gate

AUTOSAVE_DELAY_MS = 1500
GRAPHICS_API_CHOICES = ("auto", "d3d11", "d3d12", "vulkan", "opengl", "software")


@dataclass(slots=True)
class GraphicsLaunchContext:
    document: GraphicsDocument
    source: Path | None = None
    cache_dir: Path | None = None
    gate: ProductionGateReport | None = None
    import_audit: dict[str, Any] | None = None


def build_editor_diagnostics(
    document: GraphicsDocument,
    *,
    import_audit: dict[str, Any] | None = None,
    source: str | Path | None = None,
    graphics_api: str = "auto",
) -> dict[str, Any]:
    gate = inspect_production_gate(document, require_visual_fidelity=False)
    metadata = dict(document.metadata or {})
    audit = copy.deepcopy(import_audit if import_audit is not None else metadata.get("graphics2_import_audit") or {})
    visual = copy.deepcopy(metadata.get("visual_fidelity_last") or {})
    mapping = copy.deepcopy(metadata.get("pptx_mapping_audit") or {})
    pptx_fidelity = copy.deepcopy(metadata.get("pptx_fidelity") or {})
    semantic = copy.deepcopy(metadata.get("semantic_recovery_complete") or metadata.get("semantic_blocks") or {})
    return {
        "production_gate": gate.to_dict(),
        "import_audit": audit,
        "visual_fidelity": visual,
        "pptx_mapping": mapping,
        "pptx_fidelity": pptx_fidelity,
        "semantic_recovery": semantic,
        "graphics_api_requested": _normalize_graphics_api(graphics_api),
        "source": str(source or ""),
    }


def prepare_qml_payload(scene: dict[str, Any]) -> dict[str, Any]:
    """Entrega o SR Scene ao QML sem reescrever contratos de texto.

    O delegate de texto do GraphicsEditor separa diretamente ``nowrap`` de
    auto-fit. Manter esta função como ponto explícito de preparação evita
    mutações silenciosas no payload e preserva compatibilidade com os callers.
    """

    return scene


def _require_reference_prices(pages) -> None:
    """Impede publicar uma oferta do padrão original sem preço."""
    from types import SimpleNamespace

    from .reference_flyers import missing_price_products
    missing = missing_price_products(SimpleNamespace(pages=list(pages)))
    if missing:
        names = ", ".join(missing[:4]) + (f" e mais {len(missing) - 4}" if len(missing) > 4 else "")
        raise ValueError(f"Produto(s) sem preço: {names}. Corrija antes de exportar.")


class _Canceled(Exception):
    """A pessoa pediu para parar a gravação."""


def _snapshot_document(session: GraphicsSession) -> GraphicsDocument:
    return GraphicsDocument.from_dict(session.document.to_dict())


def _document_digest(document: GraphicsDocument) -> str:
    payload = json.dumps(document.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def _note_flyer(document: GraphicsDocument, kind: str) -> None:
    """Quem exportou ou mandou o quê, no registro da loja."""
    from srstudio.access import note
    names = list(dict.fromkeys(" ".join(str(page.name or "Encarte").split()) for page in document.pages if page.nodes))
    words = {"pdf": "PDF", "png": "imagem", "images": "imagens", "video": "vídeo", "psd": "PSD"}
    note("flyer_shared" if kind == "app" else "flyer_exported", ", ".join(names[:6]) + (f" e mais {len(names) - 6}" if len(names) > 6 else "")
         + (f" ({words[kind]})" if kind in words else ""))


def _remember_flyer(document: GraphicsDocument, kind: str, folder: str) -> None:
    """Anota para a agenda; uma falha aqui não estraga a exportação que já deu certo."""
    from .flyer_log import record
    try:
        record(document, kind, folder)
    except OSError:
        pass


def _autosave_root(source: str | Path | None) -> Path:
    root = source_autosave_root(source)
    root.mkdir(parents=True, exist_ok=True)
    return root


def import_into_open_editor(session: GraphicsSession, router: GraphicsCommandRouter,
                            source: str | Path):
    """Load a spreadsheet without replacing artwork or canonical Smart Slots.

    Template replacement remains explicit, preserving a preloaded catalog.
    Routes through the existing product-data runtime to keep scene operations
    and command responses identical to other editor callers.
    """
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo de importação não encontrado: {path}")
    suffix = path.suffix.lower()
    if suffix not in {".xlsx", ".xlsm", ".pptx"}:
        raise ValueError("Use uma planilha XLSX/XLSM ou um modelo PPTX.")
    action = "import_template_source" if suffix == ".pptx" else "import_product_catalog"
    return router.dispatch({"name": action, "path": str(path)})


def _qml_file_path(raw: str, suffix: str, QUrl) -> Path | None:
    text = str(raw or "").strip()
    if not text:
        return None
    url = QUrl(text)
    value = url.toLocalFile() if url.isLocalFile() else text
    if not value:
        return None
    path = Path(value).expanduser()
    if suffix and path.suffix.lower() != suffix.lower():
        path = with_extension(path, suffix)
    return path.resolve()


def _startup_status(context: GraphicsLaunchContext, gate: ProductionGateReport, requested_api: str) -> str:
    source = context.source.name if context.source else "Novo projeto"
    requested = "automático" if requested_api == "auto" else requested_api
    state = "pronto" if gate.ready else "em validação"
    return f"{source} · {state} · gate {gate.score}/100 · GPU {requested}"


def _normalize_graphics_api(value: str) -> str:
    name = str(value or "auto").strip().lower()
    aliases = {
        "direct3d11": "d3d11",
        "direct3d12": "d3d12",
        "d3d": "d3d11",
        "gl": "opengl",
        "default": "auto",
    }
    name = aliases.get(name, name)
    if name not in GRAPHICS_API_CHOICES:
        raise ValueError(f"Backend gráfico inválido: {value}. Opções: {', '.join(GRAPHICS_API_CHOICES)}")
    return name


@dataclass
class HostParts:
    """O que as camadas da janela usam em comum."""

    session: Any
    router: Any
    context: GraphicsLaunchContext
    gate: Any
    requested_api: str
    preview_provider: Any
    photo_sync: Any
    scene_updates: Any
    home: Any = None  # arquivo do projeto, quando foi o SR Studio que abriu
    player: Any = None  # criado depois da ponte, porque avisa por ela
