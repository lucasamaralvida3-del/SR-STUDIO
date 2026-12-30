"""Mandar um produto para o aplicativo do Clube SR (Beta 2.03).

É a única parte do SR Studio que muda algo no site do Clube, e só quando a pessoa aperta o botão. As travas:
- só os pedidos de ``_ALLOWED``: ler a lista e um cadastro, abrir o formulário, criar e atualizar;
- só a loja de Santa Juliana;
- só atualiza cadastro que o próprio SR Studio criou, anotado em ``clube-enviados.json``. Dos antigos lê a foto e os códigos;
- depois de gravar, abre o cadastro e confere. Se o preço ou a loja ficaram diferentes, tira do ar.
Os campos são achados pelo rótulo que aparece na tela: se o site mudar e faltar um, nada é mandado.
"""
from __future__ import annotations

import json
import re
import unicodedata
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, build_opener

from PIL import Image, ImageOps

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.products import club
from srstudio.products.ciss import CissError, NeedLogin, bare
from srstudio.products.club import STORE, ClubLink, _Stay

_BASE = "/admin/discounts/without_points"
_ALLOWED = {
    "list": ("GET", _BASE),
    "show": ("GET", _BASE + "/{id}"),
    "blank": ("GET", _BASE + "/new"),
    "open": ("GET", _BASE + "/{id}/edit"),
    "create": ("POST", _BASE),
    "update": ("POST", _BASE + "/{id}"),
}
_MOST = 8 * 1024 * 1024
_OLD = 6  # quantos cadastros antigos do mesmo código são abertos
NAME_MAX, ABOUT_MAX = 60, 255
SIDE = 400  # o site pede foto quadrada de 400
OPENS = time(5, 30)  # a hora em que a loja costuma ligar as ofertas no Clube
RESCUE_DAYS = 7
CAROUSELS = ("Promoções", "Pra Você", "Mercearia", "Padaria", "Sobremesa", "Bebidas", "Bebidas Alcoólicas", "Churrasco", "Açougue", "Ilha de Congelados", "Frios", "Hortifruti",
             "Pet Shop", "Ração", "Limpeza", "Higiene", "Baby / Infantil", "Utilidades", "Especial")
CHANGED = "O formulário do site do Clube mudou. Nada foi mandado."


class Unsure(CissError):
    """O pedido saiu e a resposta não deixou certeza. Mandar de novo procura o cadastro antes de criar outro."""


class _Gone(CissError):
    """O cadastro não existe mais no site."""


@dataclass(frozen=True, slots=True)
class Offer:
    name: str
    about: str
    codes: tuple[str, ...]
    normal: Decimal
    club: Decimal
    start: datetime
    end: datetime
    limit: int = 0
    by_weight: bool = False
    carousel: str = CAROUSELS[0]


@dataclass(frozen=True, slots=True)
class Photo:
    data: bytes
    origin: str


@dataclass(slots=True)
class Found:
    """O que o site já tem deste código."""

    id: str = ""  # o cadastro feito pelo SR Studio; vazio na primeira vez
    codes: tuple[str, ...] = ()
    photos: list[Photo] = field(default_factory=list)
    running: tuple[str, ...] = ()  # cadastros antigos valendo agora: "NOME, até 02/01"
    before: tuple[str, ...] = ()  # os números que já existiam


@dataclass(frozen=True, slots=True)
class Result:
    id: str
    new: bool
    notes: tuple[str, ...] = ()
    withdrawn: bool = False


# --------------------------------------------------------------------------
# A página
# --------------------------------------------------------------------------
def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "").lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(ch for ch in text if unicodedata.category(ch) != "Mn")).split())


@dataclass(slots=True)
class _Field:
    tag: str
    kind: str
    name: str
    id: str
    value: str = ""
    checked: bool = False
    off: bool = False
    many: bool = False
    form: int = -1
    at: int = 0
    options: list[tuple[str, str, bool]] = field(default_factory=list)  # valor, texto, escolhido

    def chosen(self) -> list[str]:
        if self.tag != "select":
            return [self.value]
        marked = [value for value, _text, on in self.options if on]
        return marked if self.many or marked else [value for value, _text, _on in self.options[:1]]


class _Page(HTMLParser):
    """Os formulários na ordem em que aparecem, com o rótulo de cada campo."""

    def __init__(self, raw: bytes) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, str]] = []
        self.fields: list[_Field] = []
        self.images: list[tuple[int, str, str, int]] = []  # posição, endereço, texto, formulário
        self.labels: list[tuple[int, str, str]] = []  # posição, campo, texto
        self.titles: list[tuple[int, str]] = []
        self.words: list[str] = []
        self.alerts: list[str] = []
        self.at = 0
        self._form = -1
        self._labels: list[tuple[int, str, list[str]]] = []
        self._title: list[str] | None = None
        self._select: _Field | None = None
        self._option: list | None = None
        self._area: _Field | None = None
        self._quiet = 0
        self._alert: list | None = None  # etiqueta, profundidade, palavras
        self.feed(raw.decode("utf-8", "replace"))
        self.close()

    def handle_starttag(self, tag, attrs) -> None:
        have = {key: value or "" for key, value in attrs}
        self.at += 1
        if tag in ("script", "style", "template"):
            self._quiet += 1
        if self._quiet:
            return
        if self._alert is not None:
            self._alert[1] += tag == self._alert[0]
        elif re.search(r"invalid-feedback|alert-danger|\berror\b|field_with_errors", have.get("class", "")) and tag in ("div", "span", "p", "small", "li", "ul"):
            self._alert = [tag, 1, []]
        if tag == "form":
            self.forms.append(have)
            self._form = len(self.forms) - 1
        elif tag == "label":
            self._labels.append((self.at, have.get("for", ""), []))
        elif re.fullmatch(r"h[1-6]", tag):
            self._title = []
        elif tag == "img":
            self.images.append((self.at, have.get("src", ""), have.get("alt", ""), self._form))
        elif tag in ("input", "select", "textarea"):
            kind = have.get("type", "text").lower() if tag == "input" else tag
            made = _Field(tag, kind, have.get("name", ""), have.get("id", ""), have.get("value", "on" if kind in ("checkbox", "radio") else ""), "checked" in have,
                          "disabled" in have, "multiple" in have, self._form, self.at)
            self.fields.append(made)
            if tag == "select":
                self._select = made
            elif tag == "textarea":
                self._area = made
        elif tag == "option" and self._select is not None:
            self._end_option()
            self._option = [have.get("value"), "selected" in have, []]

    def handle_endtag(self, tag) -> None:
        if tag in ("script", "style", "template"):
            self._quiet = max(0, self._quiet - 1)
            return
        if self._quiet:
            return
        if self._alert is not None and tag == self._alert[0]:
            self._alert[1] -= 1
            if not self._alert[1]:
                if text := " ".join("".join(self._alert[2]).split()):
                    self.alerts.append(text)
                self._alert = None
        if tag == "form":
            self._form = -1
        elif tag == "label" and self._labels:
            at, target, words = self._labels.pop()
            self.labels.append((at, target, " ".join("".join(words).split())))
        elif re.fullmatch(r"h[1-6]", tag) and self._title is not None:
            self.titles.append((self.at, " ".join("".join(self._title).split())))
            self._title = None
        elif tag == "option":
            self._end_option()
        elif tag == "select":
            self._end_option()
            self._select = None
        elif tag == "textarea" and self._area is not None:
            self._area.value = self._area.value.removeprefix("\n")
            self._area = None

    def _end_option(self) -> None:
        if self._option is not None and self._select is not None:
            value, on, words = self._option
            text = " ".join("".join(words).split())
            self._select.options.append((text if value is None else value, text, on))
        self._option = None

    def handle_data(self, data) -> None:
        if self._quiet:
            return
        if self._option is not None:
            self._option[2].append(data)
            return
        if self._area is not None:
            self._area.value += data
            return
        self.words.append(data)
        if self._title is not None:
            self._title.append(data)
        if self._alert is not None:
            self._alert[2].append(data)
        for _at, _target, words in self._labels:
            words.append(data)

    # ---- O cadastro ------------------------------------------------------------
    def by_label(self, *names: str) -> _Field | None:
        """O primeiro campo com este rótulo, ligado por ``for`` ou logo depois dele."""
        for at, target, text in sorted(self.labels):
            if plain(text) not in names:
                continue
            shown = [item for item in self.fields if item.kind not in ("hidden", "submit", "button")]
            if target and (found := next((item for item in shown if item.id == target), None)):
                return found
            if not target and (found := next((item for item in shown if item.at > at), None)):
                return found
        return None

    def main(self) -> _Field:
        """O campo do nome; o formulário dele é o do cadastro."""
        found = self.by_label("nome")
        if found is None:
            raise CissError(CHANGED)
        return found

    def picture(self) -> str:
        """A foto do cadastro: a primeira imagem depois do título "Imagem"."""
        start = next((at for at, text in self.titles if plain(text).startswith("imagem")), None)
        where = found.form if (found := self.by_label("nome")) else -1
        return "" if start is None else next((src for at, src, _alt, form in self.images if at > start and src and form == where), "")

    def store_price(self) -> Decimal | None:
        """O "preço por loja" de Santa Juliana, que vale por cima do preço do cadastro."""
        match = re.search(r"Santa Juliana\s*:\s*de R\$\s*[\d.,]+\s*por R\$\s*([\d.,]*\d)", " ".join("".join(self.words).split()))
        return to_decimal(match[1]) if match else None


def _codes(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(code for code in map(bare, re.split(r"[^0-9]+", str(text or ""))) if code and code != "0"))


def _when(text: str) -> datetime | None:
    text = str(text or "").strip().replace(" ", "T")[:16]
    for shape in ("%Y-%m-%dT%H:%M", "%d/%m/%YT%H:%M"):
        try:
            return datetime.strptime(text, shape)
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------
# O que vai
# --------------------------------------------------------------------------
def period(validity: str, now: datetime | None = None) -> tuple[datetime, datetime]:
    """A validade do cartaz vira o começo e o fim no Clube: até o último minuto do último dia."""
    from srstudio.mobile.catalog import validity_bounds

    now = (now or datetime.now()).replace(second=0, microsecond=0)
    try:
        bounds = validity_bounds(str(validity or ""))
    except (ValueError, TypeError, AttributeError):
        bounds = None
    if not bounds:
        raise ValueError("Não entendi a validade do cartaz. Escreva a data completa, como 05/01/2027.")
    first, last = bounds
    if last < now.date():
        raise ValueError(f"A validade já terminou em {last:%d/%m/%Y}.")
    single = re.fullmatch(r"\s*(dia\s+)?\d{1,2}\s*[/.-]\s*\d{1,2}(\s*[/.-]\s*\d{2,4})?\s*", str(validity), re.IGNORECASE) or re.search(r"(?i)\bat[ée]\b", str(validity))
    start = now if single or first <= now.date() else datetime.combine(first, OPENS)  # "até 05/01" vale desde já
    return start, datetime.combine(last, time(23, 59))


def problems(offer: Offer) -> list[str]:
    missing = []
    if not offer.name.strip():
        missing.append("Escreva o nome do produto.")
    elif len(offer.name) > NAME_MAX:
        missing.append(f"O nome passa de {NAME_MAX} letras, o limite do Clube.")
    if len(offer.about) > ABOUT_MAX:
        missing.append(f"A descrição passa de {ABOUT_MAX} letras, o limite do Clube.")
    if not offer.codes:
        missing.append("Falta o código de barras.")
    if offer.club <= 0:
        missing.append("Confira o preço Clube.")
    if offer.normal <= 0:
        missing.append("Diga o preço normal: o Clube mostra os dois.")
    elif offer.club >= offer.normal:
        missing.append("O preço Clube precisa ser menor que o preço normal.")
    if offer.end <= offer.start:
        missing.append("A validade termina antes de começar.")
    if offer.limit < 0:
        missing.append("Confira o limite por cliente.")
    return missing


def square(data: bytes) -> bytes:
    """A foto inteira num quadrado branco de 400, como o site pede."""
    try:
        with Image.open(BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Não consegui abrir esta foto. Escolha uma em JPG ou PNG.") from exc
    image.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
    paper = Image.new("RGB", (SIDE, SIDE), "white")
    paper.paste(image, ((SIDE - image.width) // 2, (SIDE - image.height) // 2), image)
    out = BytesIO()
    paper.save(out, "JPEG", quality=92)
    return out.getvalue()


# --------------------------------------------------------------------------
# O que já foi mandado
# --------------------------------------------------------------------------
class SentBook:
    """Os cadastros que o SR Studio criou. É o que diz se é a primeira vez do produto."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _all(self) -> list[dict]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))["cadastros"]
            return [row for row in rows if isinstance(row, dict)]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # Sem a lista, todo produto pareceria novo e o Clube encheria de cadastro repetido.
            raise CissError("Não consegui ler a lista do que já foi para o Clube. Nada foi mandado.") from exc

    def get(self, code: str) -> dict | None:
        code = bare(code)
        return next((row for row in reversed(self._all()) if code and code in row.get("codes", [])), None)

    def put(self, old: dict | None, **row) -> dict:
        kept = [item for item in self._all() if old is None or item.get("key") != old.get("key")]
        made = {**(old or {"key": uuid.uuid4().hex}), **row}
        self._write([*kept, made])
        return made

    def drop(self, old: dict) -> None:
        self._write([item for item in self._all() if item.get("key") != old.get("key")])

    def _write(self, rows: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"cadastros": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(self.path)


# --------------------------------------------------------------------------
# O site
# --------------------------------------------------------------------------
class ClubSender:
    def __init__(self, link: ClubLink, path: str | Path) -> None:
        self.link, self.book = link, SentBook(path)

    def ready(self) -> bool:
        return self.link.ready()

    # ---- Antes de mandar --------------------------------------------------------
    def look(self, code: str, now: datetime | None = None) -> Found:
        """O cadastro do SR Studio deste produto, se já houver; dos antigos, a foto e os códigos da família."""
        code, now = bare(code), now or datetime.now()
        if not code:
            raise ValueError("Digite o código de barras do produto.")
        row, ids = self.book.get(code), self._ids(code)
        if row is not None and (mine := self._mine(row, ids)):
            page = _Page(self._ask("show", id=mine))
            photo = self._photo(page, "Já está no Clube")
            return Found(mine, _codes(self._value(page, "codigos dos produtos")) or tuple(row["codes"]), [photo] if photo else [], self._running(ids, code, mine, now)[0], tuple(ids))
        if row is not None:
            self.book.drop(row)  # apagaram no site: volta a ser a primeira vez
        running, codes, photos = self._running(ids, code, "", now)
        return Found("", tuple(dict.fromkeys((code, *codes))), photos, running, tuple(ids))

    def _mine(self, row: dict, ids: list[str]) -> str:
        """O número do cadastro nosso que ainda existe. Se da outra vez a resposta se perdeu, procura o que nasceu ali."""
        if number := str(row.get("id") or ""):
            try:
                self._ask("show", id=number)
                return number
            except _Gone:
                return ""
        for number in ids:
            if number not in row.get("before", []):
                try:
                    page = _Page(self._ask("show", id=number))
                except _Gone:
                    continue
                if plain(self._value(page, "nome")) == plain(row.get("name", "")) and set(_codes(self._value(page, "codigos dos produtos"))) == set(row["codes"]):
                    self.book.put(row, id=number)
                    return number
        return ""

    def _running(self, ids: list[str], code: str, mine: str, now: datetime) -> tuple[tuple[str, ...], tuple[str, ...], list[Photo]]:
        running, codes, photos, seen = [], [], [], set()
        for number in [item for item in ids if item != mine][:_OLD]:
            try:
                page = _Page(self._ask("show", id=number))
            except _Gone:
                continue
            family = _codes(self._value(page, "codigos dos produtos"))
            if code not in family:
                continue  # a busca do site aceita pedaço de código
            start, end = _when(self._value(page, "ativar em")), _when(self._value(page, "inativar em"))
            if start and end and start <= now <= end and self._on.get(number, True):
                running.append(f"{self._value(page, 'nome')}, até {end:%d/%m}")
            if mine:
                continue
            codes += family
            if (src := page.picture()) and src not in seen:
                seen.add(src)
                if photo := self._photo(page, "Do cadastro antigo"):
                    photos.append(photo)
        return tuple(running), tuple(dict.fromkeys(codes)), photos

    @staticmethod
    def _value(page: _Page, label: str) -> str:
        found = page.by_label(label)
        return found.chosen()[0].strip() if found is not None and found.chosen() else ""

    def _photo(self, page: _Page, origin: str) -> Photo | None:
        """A foto é um arquivo público; o acesso da pessoa só vai para o próprio site."""
        src = page.picture()
        address = urljoin(club.SITE + _BASE, unescape(src)) if src else ""
        home = urlsplit(address).netloc == urlsplit(club.SITE).netloc
        if not address or not (address.startswith("https://") or home):
            return None
        try:
            opener = build_opener(*([_Stay()] if home else []))  # com o acesso no pedido, não segue para outro endereço
            with opener.open(Request(address, headers={"User-Agent": "SR Studio", **(self._cookie() if home else {})}), timeout=20) as answer:
                return Photo(square(answer.read(_MOST)), origin)
        except (OSError, ValueError):
            return None

    def _ids(self, code: str) -> list[str]:
        """Os cadastros que a busca do site traz para este código, com o sinal de ligado ou desligado de cada um."""
        raw = self._ask("list", query={"by_family_code": code, "by_shop_store": STORE})
        text = raw.decode("utf-8", "replace")
        if "PROMO" not in text.upper():
            raise CissError("O site do Clube respondeu de um jeito diferente. Nada foi mandado.")
        self._on: dict[str, bool] = {}
        for number, inside in re.findall(r'-status/(\d+)[^>]*>(.*?)</a>', text, re.DOTALL):
            self._on[number] = not re.search(r"times|close|remove|ban|inativ", inside, re.IGNORECASE)
        exact = {row[0].lstrip("#") for row in club._page(raw).rows if row and code in map(bare, row)}
        found = dict.fromkeys(re.findall(rf"{_BASE}/(\d+)/edit", text))
        return sorted(found, key=lambda number: (number not in exact, -int(number)))  # a busca aceita pedaço de código: o igual vem antes

    # ---- Mandar -----------------------------------------------------------------
    def send(self, offer: Offer, found: Found, photo: bytes | None, tell: Callable[[str], None] | None = None, now: datetime | None = None) -> Result:
        """Cria na primeira vez; depois atualiza o que o SR Studio criou. ``photo`` vazia mantém a que já está no cadastro."""
        tell = tell or (lambda _text: None)
        if missing := problems(offer):
            raise ValueError(" ".join(missing))
        if not found.id and photo is None:
            raise ValueError("Escolha a foto do produto.")
        old = None
        for code in offer.codes:
            if (row := self.book.get(code)) is None:
                continue
            if not found.id or str(row.get("id")) != found.id:
                raise CissError(f"O código {code} já foi para o Clube em outro cadastro do SR Studio ({row.get('name')}). Tire ele da lista ou procure por ele. Nada foi mandado.")
            old = row
        if found.id and old is None:
            raise CissError("Este cadastro não foi feito pelo SR Studio. Nada foi mandado.")
        tell("Abrindo o formulário do Clube...")
        page = _Page(self._ask("open", id=found.id) if found.id else self._ask("blank"))
        if found.id and (special := page.store_price()) is not None and special != offer.club:
            raise CissError(f"No site, este cadastro ganhou um \"preço por loja\" de R$ {reais(special)}, que vale no lugar do novo. Tire esse preço no site e mande de novo. Nada foi mandado.")
        form = self._fill(page, offer, found.id)
        note = {"codes": list(offer.codes), "name": offer.name, "price": str(offer.club), "normal": str(offer.normal), "start": offer.start.isoformat(), "end": offer.end.isoformat(),
                "by": self.link.user, "at": (now or datetime.now()).isoformat(timespec="seconds")}
        # Anotado antes de mandar: se a internet cair no meio, a próxima vez procura este cadastro em vez de criar outro.
        row = self.book.put(old, **note, **({} if found.id else {"id": "", "before": list(found.before)}))
        tell("Mandando para o Clube...")
        try:
            where = self._post(page, form, photo, found.id)
        except (CissError, ValueError) as exc:
            if not found.id and not isinstance(exc, Unsure):
                self.book.drop(row)
            raise
        tell("Conferindo no site...")
        number = found.id or where or self._mine(row, self._ids(offer.codes[0]))
        if not number:
            raise Unsure("O Clube recebeu o produto, mas não achei o cadastro para conferir. Olhe no site antes de mandar de novo.")
        self.book.put(row, id=number)
        return self._check(number, offer, new=not found.id)

    def _fill(self, page: _Page, offer: Offer, number: str) -> list[tuple[str, str]]:
        """Tudo o que o navegador mandaria, com os nossos campos trocados."""
        main = page.main()
        inside = [item for item in page.fields if item.form == main.form]

        def need(*labels: str) -> _Field:
            found = page.by_label(*labels)
            if found is None or found.form != main.form or not found.name:
                raise CissError(f"{CHANGED} Não achei o campo \"{labels[0]}\".")
            return found

        def option(item: _Field, text: str) -> str:
            for value, shown, _on in item.options:
                if plain(shown) == plain(text):
                    return value
            raise CissError(f"{CHANGED} Não achei a opção \"{text}\".")

        first_type = next((at for at, _src, alt, _form in page.images if plain(alt).startswith("promotion type")), None)
        kind = next((item for item in reversed(inside) if item.kind == "hidden" and first_type and item.at < first_type), None)
        if kind is None or not kind.name or kind.name in ("_method", "authenticity_token", "utf8"):
            raise CissError(f"{CHANGED} Não achei o tipo da promoção.")
        stores = need("lojas")
        if not stores.many or STORE not in [value for value, _text, _on in stores.options]:
            raise CissError(f"{CHANGED} Não achei a loja de Santa Juliana.")
        unit, code_kind, carousel = need("unidade"), need("tipo do codigo"), need("carrossel")
        codes = need("codigos dos produtos")
        if codes is not next((item for item in inside if item.at > code_kind.at and item.kind not in ("hidden", "submit", "button")), None):
            raise CissError(f"{CHANGED} Não achei o campo dos códigos.")  # há outro com o mesmo nome, o do "leve com outro produto"
        mine: dict[int, list[str]] = {
            id(kind): [kind.value or "1"],  # "De / por" já vem escolhido
            id(need("preco unitario")): [reais(offer.normal)],
            id(need("preco promocional")): [reais(offer.club)],
            id(unit): [option(unit, "Quilograma" if offer.by_weight else "Unidade")],
            id(code_kind): [option(code_kind, "Barras")],  # a loja usa "Barras" até no código de balança
            id(codes): [";".join(offer.codes)],
            id(main): [offer.name],
            id(need("descricao")): [offer.about or offer.name],
            id(need("limite por cliente")): [str(offer.limit)],
            id(need("dias para resgate apos ativacao")): [str(RESCUE_DAYS)],
            id(stores): [STORE],
            id(need("ativar em")): [f"{offer.start:%Y-%m-%dT%H:%M}"],
            id(need("inativar em")): [f"{offer.end:%Y-%m-%dT%H:%M}"],
            id(carousel): [option(carousel, offer.carousel)],
        }
        free = need("nao exigir ativacao no app")
        form: list[tuple[str, str]] = []
        for item in inside:
            if not item.name or item.kind in ("submit", "button", "image", "reset", "file"):
                continue
            if id(item) in mine:
                form += [(item.name, value) for value in mine[id(item)]]
            elif item.off:
                continue
            elif item.kind in ("checkbox", "radio"):
                if item.checked or item is free:
                    form.append((item.name, item.value))
            else:
                form += [(item.name, value) for value in item.chosen()]
        method = next((value for name, value in form if name == "_method"), "post").lower()
        action = urlsplit(page.forms[main.form].get("action", "")).path if main.form >= 0 else ""
        if action.rstrip("/") != (f"{_BASE}/{number}" if number else _BASE) or method not in (("patch", "put") if number else ("post",)):
            raise CissError(CHANGED)
        return form

    def _post(self, page: _Page, form: list[tuple[str, str]], photo: bytes | None, number: str) -> str:
        """Devolve o número do cadastro quando o site já diz qual é."""
        main = page.main()
        files = [item for item in page.fields if item.form == main.form and item.kind == "file" and item.name and not item.off]
        if not files:
            raise CissError(f"{CHANGED} Não achei o lugar da foto.")
        mark = f"----SRStudio{uuid.uuid4().hex}"
        out = BytesIO()

        def part(name: str, value: bytes, extra: str = "", kind: str = "") -> None:
            safe = name.replace('"', "%22").replace("\r", "").replace("\n", "")
            out.write(f'--{mark}\r\nContent-Disposition: form-data; name="{safe}"{extra}\r\n{kind}\r\n'.encode() + value + b"\r\n")

        for name, value in form:
            part(name, value.encode())
        for index, item in enumerate(files):
            has = photo is not None and index == 0
            part(item.name, photo if has else b"", f'; filename="{"produto.jpg" if has else ""}"', f"Content-Type: {'image/jpeg' if has else 'application/octet-stream'}\r\n")
        out.write(f"--{mark}--\r\n".encode())
        where = self._ask("update" if number else "create", id=number, data=out.getvalue(), kind=f"multipart/form-data; boundary={mark}")
        match = re.search(rf"{_BASE}/(\d+)", where.decode("utf-8", "replace"))
        return match[1] if match else ""

    def _check(self, number: str, offer: Offer, *, new: bool) -> Result:
        """Abre o cadastro como ficou no site e compara com o que era para ir."""
        try:
            page = _Page(self._ask("open", id=number))
        except CissError as exc:
            raise Unsure("O produto foi para o Clube, mas não consegui abrir o cadastro para conferir. Olhe no site.") from exc
        stores = page.by_label("lojas")
        special = page.store_price()
        wrong = []
        if to_decimal(self._value(page, "preco promocional")) != offer.club or (special is not None and special != offer.club):
            wrong.append("o preço Clube")
        if to_decimal(self._value(page, "preco unitario")) != offer.normal:
            wrong.append("o preço normal")
        if stores is None or set(stores.chosen()) != {STORE}:
            wrong.append("a loja")
        if wrong:
            try:
                self._withdraw(number, page, offer)
            except CissError as exc:
                raise Unsure(f"ATENÇÃO: o site gravou diferente {' e '.join(wrong)}, e não consegui tirar do ar. Desligue o cadastro nº {number} no site do Clube agora.") from exc
            return Result(number, new, (f"O site gravou diferente: {' e '.join(wrong)}. Por segurança, tirei o produto do ar.",), True)
        notes = []
        if set(_codes(self._value(page, "codigos dos produtos"))) != set(offer.codes):
            notes.append("Os códigos ficaram diferentes no site.")
        if (_when(self._value(page, "ativar em")), _when(self._value(page, "inativar em"))) != (offer.start, offer.end):
            notes.append("A data ficou diferente no site.")
        if plain(self._value(page, "nome")) != plain(offer.name):
            notes.append("O nome ficou diferente no site.")
        if not page.picture():
            notes.append("A foto não entrou. Coloque pelo site.")
        try:
            self._ids(offer.codes[0])
            if not self._on.get(number, True):
                notes.append("O cadastro está desligado no site. Ligue por lá para aparecer no aplicativo.")
        except CissError:
            pass  # a conferência principal já foi feita
        return Result(number, new, tuple(notes))

    def _withdraw(self, number: str, page: _Page, offer: Offer) -> None:
        """Termina a oferta agora mesmo, para o preço errado não valer no caixa."""
        now = datetime.now().replace(second=0, microsecond=0)
        ended = replace(offer, start=min(offer.start, now) - timedelta(days=1), end=now - timedelta(minutes=1))
        self._post(page, self._fill(page, ended, number), None, number)
        end = _when(self._value(_Page(self._ask("open", id=number)), "inativar em"))
        if end is None or end >= datetime.now():
            raise CissError("O fim da oferta não mudou.")

    # ---- Rede -------------------------------------------------------------------
    def _cookie(self) -> dict[str, str]:
        return {"Cookie": "; ".join(f"{name}={value}" for name, value in dict(self.link._cookies).items())}

    def _ask(self, what: str, *, id: str = "", query: dict | None = None, data: bytes | None = None, kind: str = "") -> bytes:  # noqa: A002
        """A página; ao gravar, o endereço para onde o site manda depois de dar certo."""
        method, path = _ALLOWED[what]
        writing = method == "POST"
        if not self.link.ready():
            raise NeedLogin("Entre no site do Clube.")
        if "{id}" in path and not str(id).isdigit():
            raise CissError(CHANGED)
        url = club.SITE + path.format(id=id) + (f"?{urlencode(query)}" if query else "")
        headers = {"User-Agent": "SR Studio", "Accept": "text/html", "Referer": club.SITE + _BASE, **self._cookie(), **({"Content-Type": kind} if kind else {})}
        try:
            with build_opener(_Stay()).open(Request(url, data=data, headers=headers, method=method), timeout=60 if writing else 25) as answer:
                raw = answer.read(_MOST)
                self.link._keep(answer.headers.get_all("Set-Cookie"))
        except HTTPError as exc:
            with exc:
                raw = exc.read(_MOST) if exc.code == 422 else b""
                self.link._keep(exc.headers.get_all("Set-Cookie"))
                where = str(exc.headers.get("Location") or "")
            if exc.code in (301, 302, 303, 307, 308):
                if "login" in where or "sign_in" in where:
                    self.link.leave()
                    raise NeedLogin("O acesso ao site do Clube venceu. Entre de novo.") from None
                if writing:
                    return where.encode()
                raise _Gone("O cadastro não existe mais no site do Clube.") from None
            if exc.code == 404:
                raise _Gone("O cadastro não existe mais no site do Clube.") from None
            if exc.code == 401:
                self.link.leave()
                raise NeedLogin("O acesso ao site do Clube venceu. Entre de novo.") from None
            if exc.code == 403:
                raise CissError("Seu usuário do Clube não tem permissão para cadastrar produto. Nada foi mandado.") from None
            if exc.code != 422:
                raise (Unsure if writing else CissError)(f"O site do Clube não respondeu como esperado ({exc.code})." + (" Olhe no site se o produto entrou." if writing else "")) from None
        except (URLError, OSError) as exc:
            if writing:
                raise Unsure("A internet falhou enquanto mandava. Mande de novo: o SR Studio procura antes, para não criar repetido.") from exc
            raise CissError("Não consegui falar com o site do Clube. Confira a internet. Nada foi mandado.") from exc
        page = _Page(raw) if writing or what in ("show", "open", "blank") else None
        if page is not None and any(item.kind == "password" for item in page.fields) and page.by_label("nome") is None:
            self.link.leave()
            raise NeedLogin("O acesso ao site do Clube venceu. Entre de novo.")
        if writing:  # voltou para o formulário: o site recusou
            why = " ".join(dict.fromkeys(page.alerts))[:300] if page is not None else ""
            raise CissError(f"O Clube não aceitou o cadastro{': ' + why if why else '. Confira os dados'}")
        return raw


def codes_of(text: str | Iterable[str]) -> tuple[str, ...]:
    """Os códigos digitados na janela, sem repetir e sem zeros na frente."""
    return _codes(text if isinstance(text, str) else ";".join(text))


def far(end: datetime, today: date | None = None) -> bool:
    """Produto próximo da validade não costuma ter mais de dois meses de oferta: pode ser o ano errado."""
    return (end.date() - (today or date.today())).days > 60


__all__ = ["CAROUSELS", "ClubSender", "Found", "Offer", "Photo", "Result", "SentBook", "Unsure", "codes_of", "far", "period", "problems", "square"]
