"""As promoções aceitas no Clube de Promoções da Scanntech (Beta 2.02). Só leitura.

O módulo só sabe fazer dois pedidos, os dois de consulta (``_READS``): a lista e o detalhe de uma promoção. Aceitar, rejeitar e sugerir mudança nem
existem aqui. Este site não dá um acesso separado: cada consulta leva o usuário e a senha. Por isso eles ficam só na memória, enquanto o programa está
aberto e a mesma pessoa está nele; no computador ficam o nome do usuário, a loja escolhida e as promoções da última consulta.
"""
from __future__ import annotations

import json
import re
from base64 import b64encode
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from srstudio import access
from srstudio.core.models import to_decimal
from srstudio.core.saved import fields_of
from srstudio.products.ciss import CissError, NeedLogin

SITE = "https://backend.clubedepromos.com.br"
_READS = {"list": "/club-promociones-services/minoristas/promociones", "one": "/club-promociones-services/minoristas/promociones/{id}"}
PAGE, MOST_PAGES = 8, 12  # as páginas do próprio site; as vencidas vêm no fim, então quase sempre bastam duas
HOME_STORE = "RODRIGUES 2"  # Santa Juliana, no nome que a loja tem no site
ACCEPTED = "ACEPTADA"
_LARGEST = 6 * 1024 * 1024
ODD = "O site da Scanntech respondeu de um jeito diferente. Ficou a última consulta."
_PACK = re.compile(r"\b(\d{1,2})\s*X\s*(\d+(?:[.,]\d+)?)\s*(ML|L|G|KG)\b")
_PACK_TITLE = re.compile(r"\bC/\s*(\d{1,2})\b")


class _Stay(HTTPRedirectHandler):
    """Não segue desvio: a senha só vai para onde o programa mandou."""

    def redirect_request(self, *_args, **_kwargs):
        return None


@dataclass(slots=True)
class Offer:
    """Uma promoção aceita, com o preço da loja escolhida."""

    id: str
    title: str
    author: str
    start: str
    end: str
    codes: list[str] = field(default_factory=list)  # códigos de barras que entram
    names: list[str] = field(default_factory=list)
    many: int = 1  # quantos o cliente leva
    pays: int = 0  # "leve 6 pague 5"
    total: str = ""  # quanto paga por tudo
    before: str = ""  # quanto custaria sem a promoção, nesta loja
    limit: int = 0  # por cupom
    card: bool = False  # só vale com certa forma de pagamento

    @property
    def pack(self) -> int:
        """Latas em um código de barras só: "18X350ML" ou "C/ 18"."""
        if len(self.names) == 1 and (found := _PACK.search(self.names[0].upper())):
            return max(1, int(found[1]))
        return max(1, int(found[1])) if (found := _PACK_TITLE.search(self.title.upper())) else 1

    def _each(self, text: str) -> Decimal | None:
        value = to_decimal(text) if text else None
        return (value / (self.many * self.pack)).quantize(Decimal("0.01"), ROUND_HALF_UP) if value else None

    @property
    def price(self) -> Decimal | None:
        """Por unidade: é o que vai no cartaz e na planilha."""
        return self._each(self.total)

    @property
    def usual(self) -> Decimal | None:
        return self._each(self.before)

    @property
    def deal(self) -> str:
        """O que o cliente precisa fazer para pagar este preço por unidade."""
        if self.many > 1:
            return f"LEVE {self.many} PAGUE {self.pays}" if self.pays else f"LEVANDO {self.many}"
        return ""

    @property
    def name(self) -> str:
        text = self.names[0] if len(self.names) == 1 else self._title_name() or (self.names[0] if self.names else self.title)
        text = " ".join(text.upper().split())
        if self.pack > 1:  # do jeito da planilha da loja: "CERVEJA SKOL LATA 350ML 18X1"
            text = _PACK.sub(lambda found: f"{found[2]}{found[3]}", text)
            text = f"{_PACK_TITLE.sub('', text).strip()} {self.pack}X1"
        text = re.sub(r"\bLT\b(?=.*\d+ML)|(?<=ML )LT\b", "LATA", text)
        text = re.sub(r"\b(\d{4})ML\b", lambda found: f"{(Decimal(found[1]) / 1000).normalize():f}L".replace(".", ","), text)
        return " ".join(f"{text} {self.deal}".split())

    def _title_name(self) -> str:
        text = re.sub(r"\bPOR R\$\s*[\d.,]+", " ", self.title.upper())
        text = re.sub(r"\bLEVE \d+ PAGUE \d+\b", " ", text)
        return " ".join(text.replace(" - ", " ").split())

    @property
    def limit_text(self) -> str:
        """"10CX" quando o código é da caixa; senão, só o número."""
        return "" if not self.limit else f"{self.limit}CX" if self.pack > 1 else str(self.limit)

    @property
    def validity(self) -> str:
        first, last = self.days
        return f"{first:%d/%m} A {last:%d/%m/%Y}" if first.year == last.year else f"{first:%d/%m/%Y} A {last:%d/%m/%Y}"

    @property
    def days(self) -> tuple[date, date]:
        return date.fromisoformat(self.start), date.fromisoformat(self.end)

    def active(self, today: date | None = None) -> bool:
        first, last = self.days
        return first <= (today or date.today()) <= last

    def warnings(self) -> list[str]:
        found = []
        if self.card:
            found.append("Só vale com certo cartão ou forma de pagamento. Confira no site antes de fazer o cartaz.")
        if self.price is None:
            found.append("O site não informou o preço desta loja.")
        elif self.usual is not None and self.price >= self.usual:
            found.append(f"Nesta loja o preço normal no site é {_money(self.usual)}: não é menor que o da promoção.")
        return found


def _money(value: Decimal) -> str:
    return f"R$ {value:.2f}".replace(".", ",")


def _offer(raw: dict, store: int) -> Offer | None:
    """Do que o site manda. ``None`` quando esta loja não aceitou."""
    place = next((row for row in raw["propuestas"] if row["localParticipante"]["codigo"] == store), None)
    if place is None or place["estado"] != ACCEPTED:
        return None
    details, sums = raw["detalles"], place.get("importes") or {}
    items = (details.get("packA") or {}).get("items") or []
    goods = [good for item in items for good in item["articulosPosibles"]]
    many = sum(int(item.get("cantidad") or 1) for item in items) or 1

    def total(key: str) -> str:
        value = (sums.get(key) or {}).get("minimo")
        return str(Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)) if value else ""
    fixed = details.get("precio")
    return Offer(
        str(raw["id"]), " ".join(str(raw["titulo"]).split()), str((raw.get("autor") or {}).get("descripcion") or ""), str(raw["vigenciaDesde"])[:10], str(raw["vigenciaHasta"])[:10],
        list(dict.fromkeys(str(good["codigoBarras"]) for good in goods)), list(dict.fromkeys(" ".join(str(good["nombre"]).split()) for good in goods)),
        many, int(details.get("paga") or 0), str(Decimal(str(fixed)).quantize(Decimal("0.01"))) if fixed else total("conPromocion"), total("sinPromocion"),
        int((raw.get("parametrosPromocion") or {}).get("maximoTickets") or 0), bool(raw.get("formasDePago")))


class ScanLink:
    """O acesso e a última consulta. ``path`` guarda usuário, loja e promoções; a senha nunca."""

    def __init__(self, path: str | Path, open_: Callable | None = None) -> None:
        self.path = Path(path)
        self.user, self.store, self.stores, self.at = "", 0, {}, ""
        self.offers: list[Offer] = []
        self._key = self._who = ""  # só na memória
        self._open = open_ or build_opener(_Stay()).open
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            user, store, at = str(raw["user"]), int(raw["store"]), str(raw["at"])
            stores = {int(code): str(name) for code, name in raw["stores"].items()}
            offers = [Offer(**fields_of(Offer, row)) for row in raw["offers"]]
            if at:
                datetime.fromisoformat(at)
            if any(offer.many < 1 or not all(offer.days) for offer in offers):
                raise ValueError("Consulta guardada estragada.")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return  # uma consulta nova refaz tudo; meia consulta mostraria promoção faltando
        self.user, self.store, self.at, self.stores, self.offers = user, store, at, stores, offers

    def __repr__(self) -> str:
        return f"ScanLink({self.path.name})"  # a senha não aparece em registro de erro

    @staticmethod
    def _person() -> str:
        person = access.current()
        return person.username if person is not None else ""

    # ---- Acesso ---------------------------------------------------------------------
    def ready(self) -> bool:
        return bool(self._key) and self._who == self._person()  # trocou a pessoa no SR Studio: entra de novo

    def login(self, user: str, password: str) -> None:
        user = user.strip()
        if not user or not password:
            raise ValueError("Preencha o usuário e a senha da Scanntech.")
        key = b64encode(f"{user}:{password}".encode()).decode()
        self._get("list", key, query=self._query(0))
        self.user, self._key, self._who = user, key, self._person()
        self._save()

    def leave(self) -> None:
        self._key = self._who = ""

    # ---- Consulta --------------------------------------------------------------------
    @staticmethod
    def _query(start: int) -> dict[str, object]:
        return {"estado": ACCEPTED, "inicio": start, "cantidad": PAGE, "origen": "OFRECIDA", "tipo": "Promociones"}

    def refresh(self, tell: Callable[[str], None] | None = None) -> list[Offer]:
        """As aceitas que valem hoje ou ainda vão começar."""
        if not self.ready():
            raise NeedLogin("Entre na Scanntech para ver as promoções aceitas.")
        today, ids = date.today().isoformat(), []
        try:
            for page in range(MOST_PAGES):
                rows = self._get("list", self._key, query=self._query(page * PAGE))["promociones"]
                ids += [str(int(row["id"])) for row in rows if str(row["hasta"])[:10] >= today]
                if tell:
                    tell(f"Lendo as promoções aceitas: {len(ids)}")
                if len(rows) < PAGE or all(str(row["hasta"])[:10] < today for row in rows):
                    break
            with ThreadPoolExecutor(max_workers=3, thread_name_prefix="sr-scanntech") as pool:
                full = list(pool.map(lambda key: self._get("one", self._key, id=key), dict.fromkeys(ids)))
            stores = {int(place["localParticipante"]["codigo"]): " ".join(str(place["localParticipante"]["descripcionLocal"]).split()) for raw in full for place in raw["propuestas"]}
            self.stores = stores or self.stores
            if self.store not in self.stores:
                self.store = next((code for code, name in self.stores.items() if HOME_STORE in name.upper()), next(iter(self.stores), 0))
            self._full = full
            self.offers = self._read()
        except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError) as exc:
            raise CissError(ODD) from exc
        self.at = datetime.now().isoformat(timespec="seconds")
        self._save()
        return self.offers

    def _read(self) -> list[Offer]:
        found = [made for raw in self._full if (made := _offer(raw, self.store)) is not None]
        return sorted(found, key=lambda item: (item.author.upper() != "AMBEV", item.name, item.price or 0))

    def choose_store(self, code: int) -> bool:
        """Troca a loja. Sem uma consulta feita agora, precisa atualizar para ter os preços dela."""
        self.store = code
        ready = hasattr(self, "_full")
        self.offers = self._read() if ready else []
        if not ready:
            self.at = ""  # sem isto a tela dizia "nenhuma promoção aceita" nesta loja, com a hora da consulta da outra
        self._save()
        return ready

    def current(self, today: date | None = None) -> list[Offer]:
        """As da última consulta que ainda não venceram."""
        return [offer for offer in self.offers if offer.days[1] >= (today or date.today())]

    def repeated(self, offer: Offer) -> Offer | None:
        """A mesma mercadoria em outra promoção aceita, por preço igual ou menor."""
        return next((other for other in self.current() if other.id != offer.id and set(other.codes) & set(offer.codes) and other.price is not None and offer.price is not None
                     and (other.price, other.id) < (offer.price, offer.id)), None)

    # ---- Rede ----------------------------------------------------------------------------
    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        working = self.path.with_suffix(".tmp")
        working.write_text(json.dumps({"user": self.user, "store": self.store, "stores": self.stores, "at": self.at, "offers": [asdict(item) for item in self.offers]}, ensure_ascii=False), encoding="utf-8")
        working.replace(self.path)

    def _get(self, what: str, key: str, *, id: str = "", query: dict | None = None) -> dict:  # noqa: A002
        if id and not id.isdigit():
            raise ValueError("Promoção sem número.")
        url = SITE + _READS[what].format(id=id) + (f"?{urlencode(query)}" if query else "")
        request = Request(url, headers={"Authorization": f"Basic {key}", "Accept": "application/json", "Accept-Language": "pt", "User-Agent": "SR Studio"}, method="GET")
        try:
            with self._open(request, timeout=30) as answer:
                raw = answer.read(_LARGEST)
        except HTTPError as exc:
            exc.close()
            if exc.code == 401:
                self.leave()
                raise NeedLogin("Usuário ou senha da Scanntech não conferem.") from None
            raise CissError(f"O site da Scanntech não respondeu como esperado ({exc.code}). Tente de novo daqui a pouco.") from None
        except (URLError, OSError) as exc:
            raise CissError("Não consegui falar com o site da Scanntech. Confira a internet.") from exc
        try:
            found = json.loads(raw)
        except ValueError:
            raise CissError(ODD) from None
        if not isinstance(found, dict):
            raise CissError(ODD)
        return found


__all__ = ["Offer", "ScanLink"]
