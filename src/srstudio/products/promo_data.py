"""O que o Montador pede ao CISS e ao Clube (Beta 2.0). Tudo aqui roda fora da janela."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date

from srstudio.posters.last_beers import Beers, price_text
from srstudio.posters.promo_list import Line, PromoList, Variant
from srstudio.products.ciss import CissError, CissLink, Hit, NeedLogin
from srstudio.products.club import ClubLink
from srstudio.products.match import Found, Matcher, Memory
from srstudio.products.results import ResultBook

Tell = Callable[[str], None]


@dataclass(slots=True)
class Lasts:
    """O que não deu para buscar, para a tela dizer."""

    ciss: str = ""
    club: str = ""


@dataclass(slots=True)
class PromoData:
    link: CissLink
    club: ClubLink
    memory: Memory
    names: Callable[[], Iterable[tuple[str, str]]] = tuple
    results: ResultBook = field(default_factory=lambda: ResultBook(""))
    _eans: dict[str, str] = field(default_factory=dict)

    def find(self, texts: Iterable[str], tell: Tell | None = None) -> list[tuple[Line, Found]]:
        """Acha os produtos de cada escrita. O que não tem dúvida já vem com preço e custo."""
        texts = [text for text in texts if text.strip()]
        matcher, made = Matcher(self.link, self.memory, self.names()), []
        for number, text in enumerate(texts, 1):
            if tell:
                tell(f"Procurando no CISS: {number} de {len(texts)}")
            found = matcher.find(text)
            self._remember(found.options)
            made.append((Line(found.text), found))
        ready = {code for _line, found in made for code in found.chosen}
        variants = self.variants(ready, tell) if ready else {}
        for line, found in made:
            if found.chosen and all(code in variants for code in found.chosen):
                line.fill([variants[code] for code in found.chosen])
            elif found.chosen:
                found.why = f"{next((hit.name for hit in found.options if hit.code in found.chosen), 'produto')}: inativo ou sem preço no CISS"
        return made

    def _remember(self, hits: Iterable[Hit]) -> None:
        self._eans.update({hit.code: hit.ean for hit in hits if hit.ean})

    def search(self, text: str) -> list[Hit]:
        """Para a janela de escolher: o que o CISS acha com estas palavras, os mais parecidos primeiro."""
        found = Matcher(self.link, self.memory, self.names()).find(text)
        hits = {hit.code: hit for hit in found.options}
        for hit in self.link.search(text):
            if hit.active:
                hits.setdefault(hit.code, hit)
        self._remember(hits.values())
        return list(hits.values())

    def variants(self, codes: Iterable[str], tell: Tell | None = None) -> dict[str, Variant]:
        items = self.link.prices(codes)
        missing = [code for code in items if code not in self._eans]
        for number, code in enumerate(missing, 1):
            if tell and number % 5 == 1:
                tell(f"Buscando o código de barras: {number} de {len(missing)}")
            for hit in self.link.search(code.zfill(3)):
                if hit.code == code:
                    self._eans[code] = hit.ean
        return {code: Variant(code, self._eans.get(code, ""), item.name, str(item.retail), str(item.cost), item.by_weight) for code, item in items.items() if item.active}

    def again(self, beers: Beers, tell: Tell | None = None) -> tuple[list[Line], list[str]]:
        """As cervejas da última promoção, com o preço dela e o custo e a venda de agora. Também devolve o nome das que não estão mais no CISS."""
        variants = self.variants({code for row in beers.rows for code in row.codes}, tell) if any(row.codes for row in beers.rows) else {}
        loose = [row for row in beers.rows if not row.codes]
        found = dict(zip((row.ean for row in loose), (line for line, _found in self.find([row.ean for row in loose], tell)), strict=True)) if loose else {}
        lines, missing = [], []
        for row in beers.rows:
            line = found.get(row.ean) if not row.codes else Line(row.name)
            if row.codes and (chosen := [variants[code] for code in row.codes if code in variants]):
                line.fill(chosen)
            if line is None or not line.ready:
                missing.append(row.name)
                continue
            line.text = line.name = row.name
            line.promo, line.club, line.limit, line.block = price_text(row.promo), price_text(row.club), row.limit, "cervejas"
            lines.append(line)
        return lines, missing

    def refresh(self, made: PromoList) -> int:
        """Custo e venda de agora. Devolve em quantos produtos algum dos dois mudou."""
        codes = [item.code for line in made.lines if not line.scan for item in line.variants]
        items, changed = self.link.prices(codes) if codes else {}, 0
        for line in made.lines:
            for variant in () if line.scan else line.variants:
                if (item := items.get(variant.code)) and (variant.retail, variant.cost) != (now := (str(item.retail), str(item.cost))):
                    variant.retail, variant.cost = now
                    changed += 1
        return changed

    def lasts(self, lines: Iterable[Line], before: str = "", tell: Tell | None = None) -> Lasts:
        """A última promoção de cada linha, no sistema e no Clube, antes da data da lista. Um site fora do ar não impede o outro."""
        lines, problem = [line for line in lines if line.ready and not line.scan], Lasts()
        limit = date.fromisoformat(before) if before else date.today()

        def one(line: Line) -> None:
            first, whole = line.variants[0], True
            if not problem.ciss:
                try:
                    every = self.link.deals(first.code)
                    self.results.learn(first.code, first.name, every)
                    deals = [deal for deal in every if deal.start < limit]
                    line.last_price, line.last_when = (str(deals[0].price), deals[0].start.isoformat()) if deals else ("", "")
                except CissError as exc:
                    problem.ciss = str(exc)
            if not problem.club and self.club.ready():
                try:
                    last = self.club.last(first.ean or first.code)
                    line.last_club, line.last_club_when = (str(last.price), last.at.date().isoformat()) if last else ("", "")
                except CissError as exc:
                    problem.club = str(exc)
            elif not self.club.ready():
                whole = False
            line.checked = whole and not problem.ciss and not problem.club

        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="sr-ultima") as pool:
            for number, _done in enumerate(pool.map(one, lines), 1):
                if tell:
                    tell(f"Buscando a última promoção: {number} de {len(lines)}")
        self.results.save()
        return problem

    def learn(self, products: Iterable[tuple[str, str]], tell: Tell | None = None) -> int:
        """O resultado das promoções destes (código, nome). O que já veio fica guardado mesmo se a rede cair."""
        products = list(products)

        def one(product: tuple[str, str]) -> None:
            self.results.learn(*product, self.link.deals(product[0]))
        try:
            with ThreadPoolExecutor(max_workers=3, thread_name_prefix="sr-resultado") as pool:
                for number, _done in enumerate(pool.map(one, products), 1):
                    if tell:
                        tell(f"Vendo o que vendeu: {number} de {len(products)}")
        finally:
            self.results.save()
        return len(products)


__all__ = ["Lasts", "NeedLogin", "PromoData"]
