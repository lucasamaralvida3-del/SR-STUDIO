"""Cartaz "Meio a meio": dois produtos na mesma folha, um em cima e outro embaixo (Beta 1.48).

O modelo é o MEIO_A_MEIO da loja, com a mesma letra, a linha do meio e os logos. O lote inteiro sai em uma sessão do
PowerPoint; sem PowerPoint, o SR Studio desenha as mesmas medidas.
"""
from __future__ import annotations

import io
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from srstudio.core.office import PdfReader, PdfWriter
from srstudio.posters import live_preview
from srstudio.posters.core import write_pdf
from srstudio.posters.legacy_bridge import LegacyPosterBridge

_ROOT = Path(__file__).resolve().parents[1] / "assets" / "poster_templates" / "half"


@dataclass(frozen=True, slots=True)
class Half:
    name: str
    price: str  # já escrito: "14,78"
    unit: str = "KG"


Sheet = tuple[Half, Half]


def model() -> Path:
    return _ROOT / "MEIO_A_MEIO.pptx"


def lines(name: str) -> tuple[str, ...]:
    """Uma linha ou duas: a divisão em que a letra fica menos espremida ou esticada na faixa do nome."""
    single = " ".join(LegacyPosterBridge().engine.display_name(name).split()).upper()
    best, score = (single,), float("inf")
    for rows in dict.fromkeys(((single,), live_preview.balanced(single))):
        letter = (184.8 / max(1, max(map(len, rows)))) / (46.8 / len(rows))  # largura sobre altura de cada letra
        points = abs(math.log(letter / .85))
        if points < score:
            best, score = rows, points
    return best


def font_missing() -> bool:
    """A letra do modelo é a Algerian, a mesma do arquivo da loja. Sem ela neste computador, o cartaz sairia com outra."""
    return LegacyPosterBridge.windows_available() and live_preview.poster_font() is None


def _words(half: Half) -> dict[str, tuple[str, ...]]:
    return {"NOME": lines(half.name), "PRECO": (half.price,), "UNIDADE": (LegacyPosterBridge._legacy_unit(half.unit),)}


def texts(sheet: Sheet) -> dict[str | int, tuple[str, ...]]:
    return {f"SR_{place}_{box}": rows for place, half in zip(("CIMA", "BAIXO"), sheet, strict=True) for box, rows in _words(half).items()}


def preview(sheet: Sheet, width: int = 420):
    return live_preview.render(model(), texts(sheet), width)


def pairs(items: Iterable[Half], *, repeat: bool = False) -> list[Sheet]:
    """Dois produtos por folha, na ordem. Sobrou um, ele sai em cima e embaixo; com ``repeat`` todos saem assim."""
    items = list(items)
    if repeat:
        return [(item, item) for item in items]
    return [(items[index], items[index + 1] if index + 1 < len(items) else items[index]) for index in range(0, len(items), 2)]


def _with_powerpoint(sheets: list[Sheet], target: Path) -> None:
    with TemporaryDirectory(prefix="srstudio-meio-a-meio-") as folder:
        jobs, made = Path(folder) / "jobs.json", Path(folder) / "folhas.pdf"
        jobs.write_text(json.dumps([{key.removeprefix("SR_").lower(): "\n".join(rows) for key, rows in texts(sheet).items()} for sheet in sheets],
                                   ensure_ascii=False), encoding="utf-8-sig")
        LegacyPosterBridge._run_script(_ROOT / "MeioAMeio.ps1", ["-JobsJson", str(jobs), "-OutputPdf", str(made), "-Model", str(model())],
                                       seconds=120 + 8 * len(sheets))
        if not made.is_file() or len(PdfReader(str(made)).pages) != len(sheets):
            raise RuntimeError("O PowerPoint não devolveu todas as folhas.")
        target.write_bytes(made.read_bytes())


def _drawn(sheets: list[Sheet], target: Path) -> None:
    width = round(live_preview.read_slide(model()).width / 914400 * 300)
    writer, made = PdfWriter(), {}
    for sheet in sheets:  # uma folha por vez: cada uma ocupa 26 MB aberta, e duzentas juntas acabavam com a memória do computador
        if sheet not in made:
            page = io.BytesIO()
            preview(sheet, width).save(page, "PDF", resolution=300)
            made[sheet] = PdfReader(page).pages[0]
        writer.add_page(made[sheet])
    write_pdf(writer, target)


def make_pdf(sheets: Iterable[Sheet], target: str | Path) -> str:
    """Um PDF, uma página por folha. Devolve por que saiu pelo desenho do SR Studio, ou vazio quando saiu pelo PowerPoint."""
    sheets, target = list(sheets), Path(target)
    if not sheets:
        raise ValueError("Escolha pelo menos um produto.")
    if not LegacyPosterBridge.windows_available():
        reason = "O PowerPoint não está disponível neste computador."
    else:
        try:
            _with_powerpoint(sheets, target)
            return ""
        except Exception as exc:  # noqa: BLE001 - qualquer falha do Office cai no desenho do SR Studio
            reason = str(exc).strip().splitlines()[0][:160] if str(exc).strip() else "falha no PowerPoint"
    _drawn(sheets, target)
    return reason


def picture(sheet: Sheet, width: int = 900):
    """A folha como o PowerPoint monta, para conferir antes de imprimir."""
    import pypdfium2 as pdfium

    if not LegacyPosterBridge.windows_available():
        raise RuntimeError("O PowerPoint não está disponível neste computador.")
    with TemporaryDirectory(prefix="srstudio-meio-a-meio-") as folder:
        pdf = Path(folder) / "folha.pdf"
        _with_powerpoint([sheet], pdf)
        document = pdfium.PdfDocument(str(pdf))
        try:
            page = document[0]
            return page.render(scale=width / page.get_width()).to_pil().convert("RGB")
        finally:
            document.close()


__all__ = ["Half", "Sheet", "font_missing", "lines", "make_pdf", "model", "pairs", "picture", "preview", "texts"]
