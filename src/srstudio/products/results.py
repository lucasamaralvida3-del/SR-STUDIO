"""O que cada promoção deu (Beta 2.0): quanto vendia por dia, quanto vendeu na oferta e se sobrou mais dinheiro.

Os números vêm do histórico do CISS, que o Montador já consulta para mostrar a última promoção; por isso a memória cresce sozinha. Fica só neste PC.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.products.ciss import Deal

GOOD, TRAFFIC, FAIR, WEAK = "repetir", "movimento", "normal", "desconto"
TITLES = {GOOD: "Vale repetir", TRAFFIC: "Vendeu, mas sobrou menos", FAIR: "Vendeu um pouco mais", WEAK: "Só deu desconto"}
_MORE, _SAME = Decimal("1.5"), Decimal("1.2")


@dataclass(frozen=True, slots=True)
class Outcome:
    code: str
    name: str
    start: str
    end: str
    price: str
    sold: str  # vendeu por dia na oferta
    usual: str  # vendia por dia antes
    gain: str = ""  # a mais (ou a menos) que sobrou por dia, em reais; vazio sem custo ou sem preço normal

    @property
    def times(self) -> Decimal | None:
        usual = Decimal(self.usual)
        return Decimal(self.sold) / usual if usual > 0 else None

    @property
    def kind(self) -> str:
        times, gain = self.times, to_decimal(self.gain) if self.gain else None
        if times is None:
            return GOOD if Decimal(self.sold) > 0 and (gain is None or gain > 0) else WEAK
        if times < _SAME:
            return WEAK
        if gain is not None and gain <= 0:
            return TRAFFIC
        return GOOD if times >= _MORE else FAIR

    @property
    def text(self) -> str:
        """"Em 11/12 vendeu 3,2 vezes mais por dia e sobrou R$ 40,00 a mais por dia." """
        times, gain = self.times, to_decimal(self.gain) if self.gain else None
        first = f"Em {date.fromisoformat(self.start):%d/%m} "
        first += "vendeu, e antes quase não vendia" if times is None else "vendeu a mesma coisa: só deu desconto" if self.kind == WEAK else f"vendeu {_number(times)} vezes o normal"
        if gain is None or self.kind == WEAK and times is not None:
            return first + "."
        return f"{first} e sobrou R$ {reais(abs(gain))} a {'mais' if gain > 0 else 'menos'} por dia."


def _number(value: Decimal) -> str:
    return f"{value:.1f}".replace(".", ",").removesuffix(",0")


def outcome_of(code: str, name: str, deal: Deal) -> Outcome | None:
    if deal.sold_day is None or deal.usual_day is None or deal.sold_day <= 0 and deal.usual_day <= 0:
        return None
    gain = ""
    if deal.cost > 0 and deal.normal > 0:
        gain = str((deal.sold_day * (deal.price - deal.cost) - deal.usual_day * (deal.normal - deal.cost)).quantize(Decimal("0.01")))
    return Outcome(code, name, deal.start.isoformat(), deal.end.isoformat(), str(deal.price), str(deal.sold_day), str(deal.usual_day), gain)


class ResultBook:
    """A promoção terminada mais nova de cada produto."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.found: dict[str, Outcome] = {}
        self.seen: dict[str, str] = {}  # quando cada produto foi consultado, com ou sem resultado
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.seen = {str(code): str(day) for code, day in raw["seen"].items()}
            rows = list(raw["found"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        for row in rows:  # uma linha estragada não leva as outras junto
            try:
                outcome = Outcome(**{key: str(row[key]) for key in Outcome.__dataclass_fields__})
                date.fromisoformat(outcome.start), date.fromisoformat(outcome.end)
                if all(Decimal(value).is_finite() for value in (outcome.price, outcome.sold, outcome.usual, outcome.gain or "0")):
                    self.found[outcome.code] = outcome
            except (ValueError, KeyError, TypeError, ArithmeticError):
                continue

    def learn(self, code: str, name: str, deals: Iterable[Deal], today: date | None = None) -> None:
        today = today or date.today()
        self.seen[code] = today.isoformat()
        for deal in sorted(deals, key=lambda item: item.start, reverse=True):
            if deal.end < today and (outcome := outcome_of(code, name, deal)):
                self.found[code] = outcome
                return

    def save(self) -> None:
        if not self.path.name:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps({"seen": dict(self.seen), "found": [asdict(item) for item in list(self.found.values())]}, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass  # a memória é um extra: na próxima consulta ela volta

    def missing(self, products: Iterable[tuple[str, str]]) -> list[str]:
        """De (código, fim da promoção), quais ainda não foram consultados depois de terminar."""
        return list(dict.fromkeys(code for code, end in products if self.seen.get(code, "") <= end))

    def rows(self, kind: str = "") -> list[Outcome]:
        """Os que mais aumentaram a venda primeiro; em "vale repetir", os que mais deixaram dinheiro."""
        found = [item for item in self.found.values() if kind in ("", item.kind)]
        if kind == GOOD:
            return sorted(found, key=lambda item: (Decimal(item.gain or 0), item.times or Decimal(99)), reverse=True)
        return sorted(found, key=lambda item: item.times or Decimal(99), reverse=kind != WEAK)

    def suggest(self, skip: Iterable[str] = (), today: date | None = None, rest: int = 14) -> list[Outcome]:
        """O que vale repetir e já descansou: fora da lista de agora e há mais de duas semanas sem promoção."""
        skip, limit = set(skip), (today or date.today()) - timedelta(days=rest)
        return [item for item in self.rows(GOOD) if item.code not in skip and date.fromisoformat(item.end) <= limit]


__all__ = ["FAIR", "GOOD", "TITLES", "TRAFFIC", "WEAK", "Outcome", "ResultBook", "outcome_of"]
