from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterable

from srstudio.core.models import Product, to_decimal
from srstudio.posters.core import (
    PosterBatchResult,
    PosterData,
    PosterEngine,
    PosterIssue,
    PosterKind,
    PosterTemplate,
    PrintPosterService,
)
from srstudio.posters.orthography import PosterOrthographyCorrector


class SRPosterData(PosterData):
    """Poster payload compatible with the proven Stable cartaz engines."""

    def fields(self) -> dict[str, str]:
        values = super().fields()
        values.update(
            {
                "nome": self.name,
                "produto": self.name,
                "promocao": self._money(self.main_price),
                "clube": self._money(self.club_price),
                "varejo": self._money(self.retail_price),
                "atacado": self._money(self.wholesale_price),
                "quantidade": self.quantity,
                "unidade": self.unit,
                "total": self.wholesale_total(),
                "quantidade_texto": self.quantity_text(short=True),
                "quantidade_2_texto": self.quantity_text(short=False),
                "validade": self.validity,
                "limite": self._limit_text(),
                "enunciado": self._campaign_text(),
            }
        )
        return values

    def wholesale_total(self) -> str:
        quantity = self._quantity_decimal()
        wholesale = to_decimal(self.wholesale_price)
        if quantity is None or wholesale is None:
            return ""
        total = (quantity * wholesale).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return self._money(total)

    def quantity_text(self, *, short: bool) -> str:
        quantity = str(self.quantity or "").strip()
        if not quantity:
            return ""
        unit = (self.unit or "UN").upper().strip()
        if unit == "KG":
            if short:
                return f"{quantity} KG SAI A:"
            return f"NA COMPRA A PARTIR DE {quantity} KG O KG SAI POR APENAS:"
        if unit in {"À LATA", "A LATA"}:
            if short:
                return f"{quantity} LATAS SAEM A:"
            return f"NA COMPRA A PARTIR DE {quantity} LATAS, O PREÇO À LATA SAI POR APENAS:"
        if unit in {"À GARRAFA", "A GARRAFA"}:
            if short:
                return f"{quantity} GARRAFAS SAEM A:"
            return f"NA COMPRA A PARTIR DE {quantity} GARRAFAS, O PREÇO À GARRAFA SAI POR APENAS:"
        if short:
            return f"{quantity} UN SAI A:"
        return f"NA COMPRA A PARTIR DE {quantity} A UNIDADE SAI POR APENAS:"

    def _quantity_decimal(self) -> Decimal | None:
        raw = str(self.quantity or "").strip()
        if not raw:
            return None
        return to_decimal(raw)

    @staticmethod
    def _money(value) -> str:
        amount = to_decimal(value)
        if amount is None:
            return ""
        return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}".replace(".", ",")


class SRPosterEngine(PosterEngine):
    """v5 commercial engine that preserves the Stable promotion/wholesale payload."""

    orthography = PosterOrthographyCorrector()

    @classmethod
    def display_name(cls, value: str) -> str:
        """Return print-safe product text without mutating the imported product."""
        return cls.orthography.correct(value)

    @staticmethod
    def unit_label(product: Product) -> str:
        unit = (product.unit or "UN").upper().strip()
        if unit == "KG":
            return "O KG"
        if unit in {"À LATA", "A LATA"}:
            return "A LATA"
        if unit in {"À GARRAFA", "A GARRAFA"}:
            return "A GARRAFA"
        return PosterEngine.unit_label(product)

    def promotion(self, product: Product, campaign: str = "") -> SRPosterData:
        base = super().promotion(product, campaign)
        poster_type = int(product.metadata.get("promotion_type", 0) or 0)
        campaign_value = base.campaign
        main_price = base.main_price
        club_price = base.club_price
        if poster_type == 3:
            campaign_value = "CLUBE EXCLUSIVO"
            main_price = None
            club_price = product.price
        return SRPosterData(
            kind=PosterKind.PROMOTION,
            product_id=base.product_id,
            name=self.display_name(base.name),
            campaign=campaign_value,
            unit=base.unit,
            unit_label=base.unit_label,
            limit=base.limit,
            validity=base.validity,
            quantity=base.quantity,
            image_path=base.image_path,
            main_price=main_price,
            club_price=club_price,
            retail_price=base.retail_price,
            wholesale_price=base.wholesale_price,
        )

    def wholesale(self, product: Product, campaign: str = "Atacado") -> SRPosterData:
        base = super().wholesale(product, campaign)
        return SRPosterData(
            kind=PosterKind.WHOLESALE,
            product_id=base.product_id,
            name=self.display_name(base.name),
            campaign=base.campaign,
            unit=product.unit,
            unit_label=base.unit_label,
            limit=base.limit,
            validity=base.validity,
            quantity=base.quantity,
            image_path=base.image_path,
            main_price=base.main_price,
            club_price=base.club_price,
            retail_price=base.retail_price,
            wholesale_price=base.wholesale_price,
        )

    def validate(self, data: PosterData) -> list[PosterIssue]:
        if data.kind == PosterKind.PROMOTION and data.campaign.upper().startswith("CLUBE EXCLUSIVO"):
            issues: list[PosterIssue] = []
            if not data.name.strip():
                issues.append(PosterIssue("error", "name", "Produto sem nome."))
            if data.club_price is None:
                issues.append(PosterIssue("error", "club_price", "Produto sem preço Clube Exclusivo."))
            return issues
        return super().validate(data)


class SRPrintPosterService(PrintPosterService):
    def __init__(self) -> None:
        super().__init__()
        self.engine = SRPosterEngine()

    def generate_pdf(
        self,
        products: Iterable[Product],
        template: PosterTemplate,
        destination: str | Path,
        campaign: str = "",
    ) -> PosterBatchResult:
        legacy_engine = str(template.metadata.get("legacy_engine") or "")
        if legacy_engine in {"promotion", "wholesale"}:
            from srstudio.posters.legacy_bridge import LegacyPosterBridge

            bridge = LegacyPosterBridge()
            try:
                kind = PosterKind.WHOLESALE if legacy_engine == "wholesale" else PosterKind.PROMOTION
                forced_model = str(template.metadata.get("legacy_model") or "")
                return bridge.generate_pdf(
                    products,
                    kind,
                    destination,
                    campaign,
                    forced_model=forced_model,
                )
            except Exception as exc:
                if not forced_model:
                    try:
                        return self._drawn(list(products), kind, Path(destination), campaign, str(exc))
                    except Exception as drawing:  # noqa: BLE001 - fica o desenho simples de antes
                        exc = RuntimeError(f"{exc} | {drawing}")
                fallback = PosterTemplate(
                    id=f"{template.id}-fallback",
                    name=f"{template.name} · fallback interno",
                    kind=template.kind,
                    width_mm=template.width_mm,
                    height_mm=template.height_mm,
                    dpi=template.dpi,
                    background=template.background,
                    accent=template.accent,
                    metadata={key: value for key, value in template.metadata.items() if key != "legacy_engine"},
                )
                result = super().generate_pdf(products, fallback, destination, campaign)
                result.warnings.insert(
                    0,
                    "Fidelidade histórica via PowerPoint indisponível; usado renderer interno: " + str(exc),
                )
                return result
        return super().generate_pdf(products, template, destination, campaign)

    def _drawn(self, products: list[Product], kind: PosterKind, destination: Path, campaign: str, reason: str) -> PosterBatchResult:
        """O PowerPoint não montou: o mesmo modelo, desenhado pelo SR Studio."""
        from srstudio.core.office import PdfReader, PdfWriter
        from srstudio.posters.core import write_pdf
        from srstudio.posters.drawn import draw_pdf

        writer, result = PdfWriter(), PosterBatchResult()
        with TemporaryDirectory(prefix="srstudio-desenho-") as folder:
            for index, product in enumerate(products):
                writer.add_page(PdfReader(str(draw_pdf(product, kind, campaign, Path(folder) / f"{index}.pdf"))).pages[0])
            write_pdf(writer, destination)
        result.files.append(destination)
        result.generated = len(products)
        result.warnings.append("O PowerPoint não montou os cartazes; o SR Studio desenhou no lugar. Motivo: " + (reason.strip().splitlines() or ["falha no PowerPoint"])[0][:160])
        return result
