from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from srstudio.mobile.requests import PosterRequest
from srstudio.posters import PosterTemplateLibrary, SRPrintPosterService
from srstudio.posters.legacy_bridge import legacy_template
from srstudio.posters.preflight import PosterBatchPreflight


def prepare_pdf(request: PosterRequest, target: Path) -> list[str]:
    product = request.product()
    kind = request.kind
    report = PosterBatchPreflight().evaluate([product], kind)
    if not report.ready:
        raise ValueError("\n".join(i.message for i in report.issues if i.severity == PosterBatchPreflight.CRITICAL))
    warnings = [i.message for i in report.issues if i.severity == PosterBatchPreflight.WARNING]
    template = legacy_template(kind) or PosterTemplateLibrary.for_kind(kind)[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as folder:
        pdf = Path(folder) / target.name
        result = SRPrintPosterService().generate_pdf([product], template, pdf)
        if result.generated != 1 or result.skipped or not pdf.is_file():
            raise RuntimeError("\n".join(result.warnings) or "O gerador não produziu o cartaz solicitado.")
        pdf.replace(target)
    return [*warnings, *result.warnings]
