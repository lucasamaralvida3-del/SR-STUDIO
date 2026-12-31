"""Cartaz manual: escolher o modelo e preencher na mão (Beta 1.20).

A "Geração Manual" da versão antiga, com os mesmos cinco modelos. O que a pessoa digita vira um produto comum e
passa pela mesma conferência, pelo mesmo motor do PowerPoint e pela mesma impressão das Promoções e do Atacado.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from srstudio.core.models import Product, to_decimal
from srstudio.core.money import reais as money_text, typed_price
from srstudio.core.office import PdfReader, PdfWriter
from srstudio.posters import expiry_band, halves, live_preview
from srstudio.posters.auto_model import PosterAutoModelResolver as Auto
from srstudio.posters.core import PosterKind, write_pdf
from srstudio.posters.legacy_bridge import LegacyPosterBridge, legacy_models_root, wholesale_model_path

UNITS = ("UN", "KG", "À LATA", "À GARRAFA")
MAX_COPIES = 100
KEPT = 24


@dataclass(frozen=True, slots=True)
class ManualModel:
    id: str
    name: str
    detail: str
    kind: PosterKind
    poster_type: int
    file: str
    fields: tuple[str, ...]
    limit_file: str = ""


MODELS = (
    ManualModel("one", "Promoção · 1 preço", "Preço de oferta para todo mundo", PosterKind.PROMOTION, Auto.TYPE_ONE_PRICE,
                "SEGUNDA_DA_LIMPEZA_1_PRECO.pptx", ("campaign", "price", "unit", "validity", "limit"),
                "SEGUNDA_DA_LIMPEZA_1_PRECO_COM_LIMITE.pptx"),
    ManualModel("two", "Promoção · 2 preços", "Preço normal e preço do Clube SR", PosterKind.PROMOTION, Auto.TYPE_TWO_PRICES,
                "SEGUNDA_DA_LIMPEZA_2_PRECOS.pptx", ("campaign", "price", "second", "unit", "validity", "limit"),
                "SEGUNDA_DA_LIMPEZA_2_PRECOS_COM_LIMITE.pptx"),
    ManualModel("club", "Clube Exclusivo", "Só para quem usa o app do Clube", PosterKind.PROMOTION, Auto.TYPE_CLUB_ONLY,
                "CLUBE_EXCLUSIVO.pptx", ("price", "unit", "validity", "limit"), "CLUBE_EXCLUSIVO_COM_LIMITE.pptx"),
    ManualModel("wholesale", "Atacado", "Varejo, atacado e quantidade mínima", PosterKind.WHOLESALE, 0,
                "ATACADO.pptx", ("price", "second", "quantity", "unit")),
    ManualModel("sale", "Cartaz Venda", "Só o nome e o preço, bem grandes", PosterKind.PROMOTION, Auto.TYPE_SALE,
                "CARTAZ_VENDA.pptx", ("price", "unit")),
    ManualModel("half", "Meio a meio", "Verduras: um produto em cima e outro embaixo", PosterKind.PROMOTION, Auto.TYPE_SALE,
                "MEIO_A_MEIO.pptx", ("price", "unit", "below")),
)
BY_ID = {model.id: model for model in MODELS}
LABELS = {
    "name": "Nome do produto", "campaign": "Enunciado do cartaz", "price": "Preço", "second": "Preço Clube",
    "quantity": "Quantidade mínima", "unit": "Unidade", "validity": "Validade", "limit": "Limite por CPF",
    "below_name": "Produto de baixo", "below_price": "Preço", "below_unit": "Unidade",
}


def label_of(model: ManualModel, name: str) -> str:
    """O nome do campo muda com o modelo: no Atacado, "Preço" é o de varejo."""
    special = {("wholesale", "price"): "Preço de varejo", ("wholesale", "second"): "Preço de atacado",
               ("club", "price"): "Preço Clube", ("two", "price"): "Preço da promoção", ("one", "price"): "Preço da promoção",
               ("sale", "price"): "Preço de venda", ("half", "name"): "Produto de cima"}
    return special.get((model.id, name), LABELS[name])


def _inside(model: ManualModel, name: str) -> str:
    """O nome do campo no meio de uma frase: "preço Clube"."""
    text = label_of(model, name)
    return text[0].lower() + text[1:]


@dataclass(slots=True)
class ManualPoster:
    model: str = "one"
    name: str = ""
    campaign: str = ""
    price: str = ""
    second: str = ""
    quantity: str = ""
    unit: str = "UN"
    validity: str = ""
    limit: str = ""
    copies: int = 1
    code: str = ""
    near_expiry: bool = False  # sai com a faixa "PRODUTO PRÓXIMO À VALIDADE"
    below_name: str = ""  # só no "Meio a meio": o produto da metade de baixo
    below_price: str = ""
    below_unit: str = "KG"
    below_code: str = ""
    repeat: bool = False  # o de cima sai também embaixo

    @property
    def spec(self) -> ManualModel:
        return BY_ID.get(self.model, MODELS[0])

    @classmethod
    def from_dict(cls, data: dict) -> ManualPoster:
        known = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
        poster = cls(**{key: value if key == "copies" else value is True if key in ("near_expiry", "repeat") else re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")) for key, value in known.items()})  # colado do Excel, o texto vem com quebra de linha
        poster.copies = _copies(poster.copies)
        poster.unit = poster.unit if poster.unit in UNITS else "UN"
        poster.below_unit = poster.below_unit if poster.below_unit in UNITS else "KG"
        poster.model = poster.model if poster.model in BY_ID else "one"
        return poster


def _copies(value) -> int:
    try:
        return max(1, min(MAX_COPIES, int(value)))
    except (TypeError, ValueError):
        return 1


def money(text: str) -> Decimal | None:
    """"5,99", "R$ 5,9" e "1.299,00" viram o preço; texto, zero ou negativo, não."""
    clean = re.sub(r"(?i)r\$|\s", "", str(text or ""))
    if not re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?|\d{1,6}([.,]\d{1,2})?", clean):
        return None
    amount = to_decimal(typed_price(clean))
    return amount if amount is not None and amount > 0 else None


def reais(value) -> str:
    amount = to_decimal(value)
    return "" if amount is None else money_text(amount)


def problems(poster: ManualPoster) -> dict[str, str]:
    """O que falta para o cartaz sair, por campo."""
    spec, missing = poster.spec, {}
    if not poster.name.strip():
        missing["name"] = "Escreva o nome do produto."
    if money(poster.price) is None:
        missing["price"] = f"Confira o {_inside(spec, 'price')} (exemplo: 5,99)."
    if "second" in spec.fields and money(poster.second) is None:
        missing["second"] = f"Confira o {_inside(spec, 'second')} (exemplo: 4,99)."
    if "quantity" in spec.fields:
        amount = to_decimal(poster.quantity.strip()) if re.fullmatch(r"\d{1,6}([.,]\d{1,3})?", poster.quantity.strip()) else None
        if amount is None or amount <= 0:
            missing["quantity"] = "Diga a partir de quantos vale o atacado (exemplo: 6)."
    if "below" in spec.fields and not poster.repeat:
        if not poster.below_name.strip():
            missing["below_name"] = "Escreva o produto de baixo, ou marque para repetir o de cima."
        if money(poster.below_price) is None:
            missing["below_price"] = "Confira o preço de baixo (exemplo: 5,99)."
    if "campaign" in spec.fields and not poster.campaign.strip():
        missing["campaign"] = "Escreva o enunciado (exemplo: OFERTA ESPECIAL)."
    if "validity" in spec.fields and not poster.validity.strip():
        missing["validity"] = "Diga até quando vale a oferta."
    return missing


def cautions(poster: ManualPoster, today: date | None = None) -> list[str]:
    """Avisos que não impedem o cartaz."""
    from srstudio.posters.validity import validity_note

    notes = []
    price, second = money(poster.price), money(poster.second)
    if "second" in poster.spec.fields and price is not None and second is not None and second >= price:
        notes.append(f"O {_inside(poster.spec, 'second')} não é menor que o {_inside(poster.spec, 'price')}.")
    if "validity" in poster.spec.fields and (note := validity_note(poster.validity, today)):
        notes.append(note)
    return notes


def validity_label(text: str, today: date | None = None) -> str:
    """Uma data só, mais para a frente que hoje, é "VÁLIDO ATÉ"; a de hoje é "VÁLIDO SOMENTE" e um período, "VÁLIDO DE"."""
    from srstudio.posters.validity import validity_end

    clean = " ".join(str(text or "").split())
    if re.fullmatch(r"(?i)(dia\s+)?\d{1,2}\s*[/.-]\s*\d{1,2}(\s*[/.-]\s*\d{2,4})?", clean):
        end = validity_end(clean)
        if end is not None and end > (today or date.today()):
            return "VÁLIDO ATÉ"
    return LegacyPosterBridge._validity_label(clean)


def to_product(poster: ManualPoster) -> Product:
    """O produto que os motores de cartaz conhecem. Campo que o modelo não usa não vai junto."""
    spec = poster.spec
    common = dict(original_name=" ".join(poster.name.split()), code=poster.code.strip(), unit=poster.unit, source="manual")
    if spec.kind == PosterKind.WHOLESALE:
        return Product(**common, retail_price=money(poster.price), wholesale_price=money(poster.second),
                       quantity=poster.quantity.strip().replace(".", ","), metadata={"manual_poster": True})
    return Product(
        **common, price=money(poster.price), app_price=money(poster.second) if "second" in spec.fields else None,
        campaign=poster.campaign.strip().upper() if "campaign" in spec.fields else "",
        validity=poster.validity.strip() if "validity" in spec.fields else "",
        cpf_limit=poster.limit.strip().upper() if "limit" in spec.fields else "",
        metadata={"promotion_type": spec.poster_type, "manual_poster": True,
                  **({"validity_label": validity_label(poster.validity)} if "validity" in spec.fields else {})},
    )


def from_product(product: Product, *, wholesale: bool) -> ManualPoster:
    """Preenche o cartaz com um produto que já está na planilha."""
    base = dict(name=product.name, code=product.code, unit=product.unit if product.unit in UNITS else "UN")
    if wholesale:
        return ManualPoster("wholesale", price=reais(product.retail_price or product.price), second=reais(product.wholesale_price),
                            quantity=str(product.quantity or ""), **base)
    kind, _reason = Auto._promotion_type(product)
    model = {Auto.TYPE_TWO_PRICES: "two", Auto.TYPE_CLUB_ONLY: "club", Auto.TYPE_SALE: "sale"}.get(kind, "one")
    price = product.app_price or product.price if model == "club" else product.price or product.retail_price
    return ManualPoster(model, price=reais(price), second=reais(product.app_price) if model == "two" else "",
                        campaign=product.campaign, validity=product.validity, limit=product.cpf_limit, **base)


def from_system(link, code: str) -> list[tuple]:
    """Os produtos ativos deste código no CISS, cada um com o preço de venda e a promoção cadastrada."""
    found = [(hit, deal) for hit, deal in link.exact(code) if hit.active]
    items = link.prices(hit.code for hit, _deal in found) if found else {}
    return [(hit, items[hit.code], deal) for hit, deal in found if hit.code in items]


def system_price(item, deal, today: date | None = None) -> tuple[Decimal, bool]:
    """O preço de hoje e se ele é da promoção."""
    now = deal is not None and deal.price > 0 and deal.start <= (today or date.today()) <= deal.end
    return (deal.price, True) if now else (item.retail, False)


def shown_name(name: str, *, by_weight: bool) -> str:
    """O nome do CISS sem a letra do setor ("A ASA FRANGO KG", "V BANANA PRATA") e sem o KG, que já sai na unidade."""
    text = re.sub(r"^[AV]\s+(?=\S)" if by_weight else r"^V\s+(?=\S)", "", " ".join(str(name).upper().split()))
    return re.sub(r"\s+KG$", "", text) if by_weight else text


def with_system(poster: ManualPoster, hit, item, deal, typed: str, today: date | None = None) -> tuple[ManualPoster, tuple[str, str]]:
    """O cartaz com o produto do sistema, e o recado do que veio. O que era do produto anterior sai."""
    price, promo = system_price(item, deal, today)
    poster.name = shown_name(hit.name, by_weight=item.by_weight)
    poster.unit = "KG" if item.by_weight else "UN"
    poster.code = typed if typed in (hit.code, hit.ean) else hit.ean or hit.code
    poster.second = poster.quantity = poster.limit = ""
    if poster.model == "club":  # o preço do sistema não é o do Clube
        poster.price = ""
        return poster, (f"No sistema está R$ {reais(price)}. Digite o preço Clube.", "warning")
    if poster.model == "wholesale":
        price, promo = item.retail, False
    if price <= 0:
        poster.price = ""
        return poster, ("O sistema está sem preço para este produto. Digite o preço.", "warning")
    poster.price = reais(price)
    if promo:
        if "validity" in poster.spec.fields:
            poster.validity = f"{deal.end:%d/%m/%Y}"
        return poster, (f"Preço da promoção, vale até {deal.end:%d/%m}. O de venda é R$ {reais(item.retail)}.", "success")
    if deal is not None and deal.start > (today or date.today()) and poster.model != "wholesale":
        return poster, (f"Preço de venda. A promoção de R$ {reais(deal.price)} começa em {deal.start:%d/%m}.", "warning")
    return poster, ("Preço de venda, não há promoção hoje.", "muted")


def same_product(before: str, now: str) -> bool:
    """A pessoa só acertou a escrita do nome? Precisa sobrar alguma palavra do produto."""
    def words(text: str) -> set[str]:
        return {word for word in re.findall(r"\w+", text.upper()) if len(word) > 2 and not word[0].isdigit()}
    return bool(words(before) & words(now))


# --------------------------------------------------------------------------
# Datas prontas
# --------------------------------------------------------------------------
def quick_dates(today: date | None = None) -> tuple[tuple[str, str], ...]:
    """Os períodos mais usados, já escritos do jeito que o cartaz imprime."""
    today = today or date.today()

    def span(first: date, last: date) -> str:
        return f"{last:%d/%m/%Y}" if first == last else f"{first:%d/%m} A {last:%d/%m/%Y}"

    sunday = today + timedelta(days=6 - today.weekday())
    friday = max(today, sunday - timedelta(days=2))
    tomorrow = today + timedelta(days=1)
    return (("Hoje", span(today, today)), ("Amanhã", span(tomorrow, tomorrow)), ("Até domingo", span(today, sunday)),
            ("Fim de semana", span(friday, sunday)), ("7 dias", span(today, today + timedelta(days=6))))


# --------------------------------------------------------------------------
# Prévia
# --------------------------------------------------------------------------
def model_path(poster: ManualPoster) -> Path:
    spec = poster.spec
    if spec.id == "half":
        return halves.model()
    if spec.kind == PosterKind.WHOLESALE:
        return wholesale_model_path()
    return legacy_models_root() / (spec.limit_file if spec.limit_file and poster.limit.strip() else spec.file)


def sheet_of(poster: ManualPoster) -> halves.Sheet:
    """As duas metades do "Meio a meio". O que ainda não foi digitado aparece como exemplo."""
    top = halves.Half(poster.name.strip() or "PRODUTO", reais(money(poster.price)) or "0,00", poster.unit)
    if poster.repeat:
        return top, top
    return top, halves.Half(poster.below_name.strip() or "PRODUTO", reais(money(poster.below_price)) or "0,00", poster.below_unit)


def _limit(text: str) -> str:
    text = text.strip().upper()
    return text if not text or text.startswith("LIMITE") else f"LIMITE DE {text} POR CPF"


def preview_texts(poster: ManualPoster) -> dict[str | int, tuple[str, ...]]:
    """As linhas de cada caixa do modelo. O que ainda não foi digitado aparece como exemplo."""
    if poster.spec.id == "half":
        return halves.texts(sheet_of(poster))
    spec, bridge = poster.spec, LegacyPosterBridge()
    example = ManualPoster(poster.model, "NOME DO PRODUTO", "ENUNCIADO", "0,00", "0,00", "6", poster.unit, "DATA")
    filled = ManualPoster(**{**asdict(poster), **{key: getattr(poster, key).strip() or getattr(example, key)
                                                  for key in ("name", "campaign", "quantity", "validity")}})
    product = to_product(filled)
    name = bridge.engine.display_name(product.name)
    price, second = reais(money(poster.price)) or "0,00", reais(money(poster.second)) or "0,00"
    boxes = {piece.name: piece for piece in live_preview.read_slide(model_path(poster)).pieces}

    def lines(box: str) -> tuple[str, ...]:
        return live_preview.name_lines(name, boxes[box]) if box in boxes else (name,)

    if spec.kind == PosterKind.WHOLESALE:
        values = bridge.engine.wholesale(product).fields()
        return {"SR_ATACADO_NOME": lines("SR_ATACADO_NOME"), "SR_ATACADO_VAREJO": (price,), "SR_ATACADO_PRECO": (second,),
                "SR_ATACADO_TOTAL": (f"R$ {values['total'] or '0,00'}",), "SR_ATACADO_QUANTIDADE": (values["quantidade_texto"].upper(),),
                "SR_ATACADO_QUANTIDADE_2": (values["quantidade_2_texto"].upper(),)}
    unit = bridge._legacy_unit(product.unit)
    if spec.id == "sale":
        return {"SR_VENDA_PRODUTO": lines("SR_VENDA_PRODUTO"), "SR_VENDA_PRECO": (price,), "SR_VENDA_UNIDADE": (unit,)}
    validity = (validity_label(product.validity), product.validity)
    if spec.id == "club":
        return {"SR_CLUBE_PRODUTO": lines("SR_CLUBE_PRODUTO"), "SR_CLUBE_PRECO": (price,), "SR_CLUBE_VALIDADE": validity,
                "SR_CLUBE_LIMITE": (_limit(poster.limit),)}
    texts = {"SR_PRODUTO": lines("SR_PRODUTO"), "SR_CAMPANHA": (product.campaign,), "SR_PRECO_PROMO": (price,), "SR_VALIDADE": validity,
             "SR_LIMITE": (_limit(poster.limit),)}
    if spec.id == "two":
        return {**texts, "SR_PRECO_CLUBE": (second,), "SR_UNIDADE_PROMO": (unit,), "SR_UNIDADE_CLUBE": (unit,)}
    return {**texts, "SR_UNIDADE": (unit,)}


def has_band(spec: ManualModel) -> bool:
    """O "Meio a meio" é de verdura: não leva a faixa de validade."""
    return spec.id != "half"


def _spot(poster: ManualPoster) -> expiry_band.Spot:
    return expiry_band.spot_for(poster.spec.id, bool(poster.spec.limit_file and poster.limit.strip()))


def with_band(image, poster: ManualPoster):
    """A faixa de validade na imagem do cartaz, quando ela foi ligada."""
    return expiry_band.on_image(image, _spot(poster)) if poster.near_expiry and has_band(poster.spec) else image


def preview(poster: ManualPoster, width: int = 420, *, band: bool = True):
    image = live_preview.render(model_path(poster), preview_texts(poster), width)
    return with_band(image, poster) if band else image


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------
def _drawn_pdf(posters: list[ManualPoster], target: Path) -> None:
    pages = [preview(poster, round(live_preview.read_slide(model_path(poster)).width / 914400 * 300), band=False) for poster in posters]
    pages[0].save(target, "PDF", save_all=True, append_images=pages[1:], resolution=300)


def make_pdf(posters: Iterable[ManualPoster], target: str | Path, *, staging=None) -> list[str]:
    """Um PDF com todos os cartazes, na ordem da lista e com as cópias de cada um. Devolve os avisos."""
    items = list(posters)
    if not items:
        raise ValueError("Preencha um cartaz primeiro.")
    for poster in items:
        if missing := problems(poster):
            raise ValueError(f"{poster.name.strip() or 'Cartaz sem nome'}: {next(iter(missing.values()))}")
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if staging is None:
        from srstudio.posters.staging import PosterStagingService
        staging = PosterStagingService()
    products = [to_product(poster) for poster in items]
    half_pages: dict = {}
    drawn: list[str] = []
    reason = ""
    sheets: dict[int, Path] = {}
    with TemporaryDirectory(dir=target.parent) as folder:
        half = [index for index, poster in enumerate(items) if poster.spec.id == "half"]
        if half:
            together = Path(folder) / "meio-a-meio.pdf"
            reason = halves.make_pdf([sheet_of(items[index]) for index in half], together)
            drawn.extend(name_of(items[index]) for index in half if reason)
            half_pages = dict(zip(half, PdfReader(str(together)).pages, strict=True))
        for kind in (PosterKind.PROMOTION, PosterKind.WHOLESALE):
            chosen = [index for index, poster in enumerate(items) if poster.spec.kind == kind and poster.spec.id != "half"]
            if not chosen:
                continue
            fresh = [products[index] for index in chosen]
            error, failed = "", {}
            if LegacyPosterBridge.assets_available() and LegacyPosterBridge.windows_available():
                try:
                    ready = staging.stage_many(fresh, kind)  # uma sessão do PowerPoint para o lote inteiro
                    failed = {item.product_id: item.error or "o PowerPoint não devolveu o cartaz" for item in getattr(ready, "artifacts", ())
                              if not item.valid or getattr(item, "drawn", False)}
                except Exception as exc:  # noqa: BLE001 - qualquer falha do Office cai no desenho do SR Studio
                    error = str(exc)
            else:
                error = "O PowerPoint não está disponível neste computador."
            for index in chosen:
                sheet = Path(folder) / f"{index:03d}.pdf"
                try:
                    if error or products[index].id in failed:
                        raise RuntimeError(error or failed[products[index].id])
                    staging.promote_pdf([products[index]], kind, sheet)
                except Exception as exc:  # noqa: BLE001
                    _drawn_pdf([items[index]], sheet)
                    drawn.append(items[index].name.strip())
                    reason = reason or (str(exc).strip().splitlines()[0][:160] if str(exc).strip() else "falha no PowerPoint")
                sheets[index] = sheet
        writer = PdfWriter()
        for index, poster in enumerate(items):
            page = half_pages[index] if poster.spec.id == "half" else PdfReader(str(sheets[index])).pages[0]
            if poster.near_expiry and has_band(poster.spec):
                page = expiry_band.on_page(page, _spot(poster))
            for _ in range(_copies(poster.copies)):
                writer.add_page(page)
        write_pdf(writer, target)
    if not drawn:
        return []
    names = ", ".join(drawn[:4]) + (f" e mais {len(drawn) - 4}" if len(drawn) > 4 else "")
    return [f"O PowerPoint não montou {'este cartaz' if len(drawn) == 1 else 'estes cartazes'}: {names}. O SR Studio desenhou no lugar, e a letra "
            f"pode ficar diferente. Motivo: {reason}"]


def name_of(poster: ManualPoster) -> str:
    """"VAGEM e JILÓ" no Meio a meio; nos outros, o nome do produto."""
    names = [poster.name.strip()]
    if poster.spec.id == "half" and not poster.repeat and poster.below_name.strip():
        names.append(poster.below_name.strip())
    return " e ".join(names)


def file_name(posters: list[ManualPoster], now: datetime | None = None) -> str:
    now = now or datetime.now()
    label = name_of(posters[0]) if len(posters) == 1 else f"{len(posters)} cartazes"
    clean = re.sub(r"[^A-Za-z0-9À-ÿ -]+", "", label).strip()[:50] or "Cartaz"
    return f"{clean} {now:%d-%m-%Y %H%M}.pdf"


# --------------------------------------------------------------------------
# Últimos cartazes feitos
# --------------------------------------------------------------------------
@dataclass(slots=True)
class ManualBook:
    """Guarda os últimos cartazes digitados, para refazer sem digitar de novo."""

    path: Path
    items: list[ManualPoster] = field(default_factory=list)

    def __post_init__(self) -> None:
        try:
            raw = json.loads(Path(self.path).read_text(encoding="utf-8"))
            self.items = [ManualPoster.from_dict(item) for item in raw if isinstance(item, dict)][:KEPT]
        except (OSError, ValueError, TypeError, AttributeError):
            self.items = []

    def remember(self, posters: Iterable[ManualPoster]) -> None:
        for poster in posters:
            key = (poster.model, name_of(poster).casefold())
            self.items = [item for item in self.items if (item.model, name_of(item).casefold()) != key]
            self.items.insert(0, ManualPoster.from_dict(asdict(poster)))
        self.items = self.items[:KEPT]
        try:
            temporary = Path(self.path).with_suffix(".tmp")
            temporary.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps([asdict(item) for item in self.items], ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass  # sem gravar, o cartaz já saiu do mesmo jeito


__all__ = ["BY_ID", "LABELS", "MODELS", "MAX_COPIES", "UNITS", "ManualBook", "ManualModel", "ManualPoster", "cautions", "file_name",
           "from_product", "has_band", "label_of", "make_pdf", "model_path", "money", "name_of", "preview", "preview_texts", "problems", "quick_dates", "reais", "sheet_of", "to_product",
           "validity_label", "with_band"]
