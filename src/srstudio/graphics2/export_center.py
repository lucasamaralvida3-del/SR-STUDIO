"""Exportação de todas as páginas de uma vez, com nome de arquivo que se entende."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from .model import GraphicsDocument

# Largura final de uma página 1080 x 1350.
QUALITIES: dict[str, dict[str, Any]] = {
    "social": {"label": "Redes sociais", "dpi": 192, "jpeg": 92},
    "alta": {"label": "Alta", "dpi": 300, "jpeg": 96},
    "maxima": {"label": "Máxima", "dpi": 600, "jpeg": 98},
}
_MAX_PIXELS = 95_000_000
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.IGNORECASE)


def quality(name: str) -> dict[str, Any]:
    return QUALITIES.get(str(name), QUALITIES["alta"])


def page_dpi(page, name: str) -> int:
    """O dpi da qualidade pedida, reduzido só se a página for grande demais para a memória."""
    from .qt_renderer import _page_size_mm
    dpi = int(quality(name)["dpi"])
    width, height = (side / 25.4 for side in _page_size_mm(page))
    pixels = width * height * dpi * dpi
    return dpi if pixels <= _MAX_PIXELS else max(72, int(dpi * (_MAX_PIXELS / pixels) ** .5))


def clean_name(text: object, fallback: str = "Encarte") -> str:
    name = _FORBIDDEN.sub("-", " ".join(str(text or "").split())).strip(" .-")[:80].strip(" .-")
    return fallback if not name or _RESERVED.match(name) else name


def flyer_title(document: GraphicsDocument, indices: Iterable[int] | None = None) -> str:
    """"Quinta Filé 17-12-2026 Santa Juliana"; com várias campanhas, "Encartes 17-12-2026 ..."."""
    from .reference_flyers import CITIES
    pages = document.pages if indices is None else [document.pages[i] for i in indices]
    names = {re.sub(r"[\s·]*(- )?\d+$", "", str(page.name or "")).strip(" ·-") for page in pages}
    dates = {" ".join(str(page.metadata.get("campaign_date_display") or "").split()) for page in pages} - {""}
    cities = {CITIES[key].title() for page in pages if (key := str(page.metadata.get("campaign_city") or "")) in CITIES}
    parts = [names.pop() if len(names) == 1 and names != {"Página"} and names != {""} else "Encartes"]
    parts += [dates.pop().replace("/", "-")] if len(dates) == 1 else []
    parts += [cities.pop()] if len(cities) == 1 else []
    return clean_name(" ".join(parts))


def page_file_names(document: GraphicsDocument, indices: Iterable[int], extension: str) -> list[str]:
    """Numerados na ordem das páginas, para o celular mostrar na mesma sequência."""
    return [f"{order:02d} {clean_name(str(document.pages[index].name or '').replace('·', ' '))}{extension}"
            for order, index in enumerate(indices, 1)]


def new_folder(parent: Path, title: str) -> Path:
    """Sempre uma pasta nova: nunca mistura com um encarte antigo nem grava por cima."""
    for number in range(1, 1000):
        folder = parent / (title if number == 1 else f"{title} ({number})")
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            continue
        return folder
    raise FileExistsError(f"Já existem muitas pastas com o nome {title}.")


def export_images(document: GraphicsDocument, parent: Path, *, image_format: str = "png", quality_name: str = "alta",
                  indices: Iterable[int] | None = None,
                  progress: Callable[[int, int, str], None] | None = None) -> tuple[Path, list[Any]]:
    """Grava as páginas em uma pasta nova dentro de ``parent``. Falhou no meio: não deixa pasta pela metade."""
    from .export_output import export_jpeg, export_png
    image_format = "jpeg" if str(image_format).lower() in {"jpg", "jpeg"} else "png"
    chosen = list(range(len(document.pages))) if indices is None else [int(i) for i in indices]
    if not chosen:
        raise ValueError("Nenhuma página para exportar.")
    names = page_file_names(document, chosen, ".jpg" if image_format == "jpeg" else ".png")
    folder = new_folder(parent, flyer_title(document, chosen))
    reports = []
    try:
        for order, (index, name) in enumerate(zip(chosen, names, strict=True), 1):
            if progress is not None:
                progress(order, len(chosen), name)
            dpi = page_dpi(document.pages[index], quality_name)
            if image_format == "jpeg":
                reports.append(export_jpeg(document, folder / name, page_index=index, dpi=dpi, quality=int(quality(quality_name)["jpeg"])))
            else:
                reports.append(export_png(document, folder / name, page_index=index, dpi=dpi))
    except BaseException:
        for name in names:
            (folder / name).unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
        raise
    return folder, reports
