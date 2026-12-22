from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from srstudio.core.office import PdfReader, PdfWriter

from srstudio.mobile.requests import PosterRequest
from srstudio.posters import PosterTemplateLibrary, SRPrintPosterService
from srstudio.posters.legacy_bridge import legacy_template
from srstudio.posters.preflight import PosterBatchPreflight


def prepare_pdf(request: PosterRequest, target: Path) -> list[str]:
    items = request.products_with_copies()
    products = [product for product, _ in items]
    kind = request.kind
    report = PosterBatchPreflight().evaluate(products, kind)
    if not report.ready:
        raise ValueError("\n".join(i.message for i in report.issues if i.severity == PosterBatchPreflight.CRITICAL))
    warnings = [i.message for i in report.issues if i.severity == PosterBatchPreflight.WARNING]
    template = legacy_template(kind) or PosterTemplateLibrary.for_kind(kind)[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    service = SRPrintPosterService()
    with TemporaryDirectory(dir=target.parent) as folder:
        directory = Path(folder)
        final_pdf = directory / target.name
        writer = PdfWriter()
        # Render each product only once. Smaller batches also bound the renderer's image memory.
        for offset in range(0, len(items), 12):
            batch = items[offset:offset + 12]
            pdf = directory / f"parte-{offset}.pdf"
            result = service.generate_pdf([product for product, _ in batch], template, pdf)
            if result.generated != len(batch) or result.skipped or not pdf.is_file():
                raise RuntimeError("\n".join(result.warnings) or "O gerador não produziu todos os cartazes solicitados.")
            pages = PdfReader(pdf).pages
            if len(pages) != len(batch):
                raise RuntimeError("O PDF gerado não corresponde aos produtos solicitados.")
            for page, (_, copies) in zip(pages, batch, strict=True):
                for _ in range(copies):
                    writer.add_page(page)
            warnings.extend(result.warnings)
        with final_pdf.open("wb") as output:
            writer.write(output)
        final_pdf.replace(target)
    return list(dict.fromkeys(warnings))
