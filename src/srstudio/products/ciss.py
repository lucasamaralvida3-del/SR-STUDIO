"""Preço e custo do CISS pelas Ferramentas SR, o site interno da loja (Beta 1.53). Só leitura.

O site também manda preço e cria promoção no CISS, com o mesmo login. Por isso este módulo só sabe fazer os pedidos de ``_ALLOWED``; não há função
que receba um caminho. A senha passa por ``login`` e não é guardada: em ``ciss.json`` ficam o endereço, o usuário e o acesso do dia.
"""
from __future__ import annotations

import ipaddress
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from http.cookies import CookieError, SimpleCookie
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

STORE = 2  # Santa Juliana
HOME_PORT, DATA_PORT = 8005, 8030
BATCH = 60
CHAIN_BATCH = 150
BARCODE = 8  # daqui para cima o código é de barras; menor pode ser de outro produto
EXPIRES_HOUR = 4  # o acesso das Ferramentas SR vence às 4h
_MOST = 8 * 1024 * 1024
_ALLOWED = {
    "login": ("POST", HOME_PORT, "/entrar"),
    "search": ("GET", DATA_PORT, "/api/precos-lojas/ceasa/buscar"),
    "prices": ("POST", DATA_PORT, "/api/precos-lojas/ceasa/conferir"),  # é POST só para levar a lista de códigos
    "lookup": ("GET", DATA_PORT, "/api/buscar"),  # a oferta cadastrada agora (2.0)
    "history": ("GET", DATA_PORT, "/api/historico/produto"),  # as promoções dos últimos seis meses (2.0)
    "chains": ("POST", DATA_PORT, "/api/promocao/ciss"),  # a conferência da planilha: é POST só para levar os códigos, e devolve a cadeia de preço (2.12)
}
KEPT = "Nada foi trocado: continuam os últimos preços."


class CissError(RuntimeError):
    """Não deu para consultar. A mensagem já é para a pessoa."""


class Refused(CissError):
    """As Ferramentas SR não aceitaram o que foi perguntado (400)."""


class NeedLogin(CissError):
    """Sem acesso, ou o acesso venceu."""


@dataclass(frozen=True, slots=True)
class Hit:
    code: str
    ean: str
    name: str
    active: bool


@dataclass(frozen=True, slots=True)
class Item:
    code: str
    name: str
    retail: Decimal
    cost: Decimal
    active: bool
    by_weight: bool = False


@dataclass(frozen=True, slots=True)
class Deal:
    """Uma promoção que já passou, ou que está valendo, no CISS."""

    start: date
    end: date
    price: Decimal
    cost: Decimal = Decimal(0)
    sold_day: Decimal | None = None  # quanto vendeu por dia na promoção
    usual_day: Decimal | None = None  # quanto vendia por dia antes dela
    name: str = ""
    normal: Decimal = Decimal(0)  # o preço de venda da época


@dataclass(frozen=True, slots=True)
class Member:
    code: str
    ean: str
    name: str


@dataclass(frozen=True, slots=True)
class Chain:
    """Os produtos que o CISS mantém no mesmo preço: os sabores, as fragrâncias."""

    id: str
    name: str
    members: tuple[Member, ...]


@dataclass(frozen=True, slots=True)
class Linked:
    """O produto que o CISS reconheceu e a cadeia dele, quando tem."""

    member: Member
    active: bool
    chain: Chain | None = None


class _Stay(HTTPRedirectHandler):
    """Não segue desvio: o pedido e o acesso só vão para onde o programa mandou."""

    def redirect_request(self, *_args, **_kwargs):
        return None


def bare(code: object) -> str:
    """Código sem zeros à esquerda; vazio quando não é número."""
    text = str(code or "").strip()
    return (text.lstrip("0") or "0") if text.isascii() and text.isdigit() else ""


def clean_address(text: str) -> str:
    """O nome ou IP do servidor, sem porta nem caminho. Só rede interna: a senha não pode sair da loja."""
    text = str(text or "").strip()
    try:
        host = urlsplit(text if "://" in text else f"//{text}").hostname or ""
    except ValueError:
        host = ""
    try:
        inside = (number := ipaddress.ip_address(host)).version == 4 and number.is_private
    except ValueError:
        inside = bool(re.fullmatch(r"[a-z0-9][a-z0-9-]*(\.local)?", host)) and not host.isdigit()
    if not inside:
        raise ValueError("Confira o endereço das Ferramentas SR. É o mesmo que você abre no navegador, da rede da loja.")
    return host


def pick(code: str, name: str, hits: Iterable[Hit]) -> str:
    """O produto deste código da planilha. Código curto pode ser o interno de um e o de barras de outro: aí o nome decide."""
    from srstudio.products.greens import fold

    same = [hit for hit in hits if code in (hit.code, hit.ean)]
    if len(same) == 1 and (len(code) >= BARCODE or not str(name or "").strip()):  # sem nome (bipado no celular) e um produto só: é ele
        return same[0].code
    words = {word for word in fold(name).split() if len(word) > 2}
    scores = sorted(((len(words & set(fold(hit.name).split())), hit.code) for hit in same), reverse=True)
    if not scores or not scores[0][0] or len(scores) > 1 and scores[0][0] == scores[1][0]:
        return ""
    return scores[0][1]


def expiry(now: datetime) -> datetime:
    today = now.replace(hour=EXPIRES_HOUR, minute=0, second=0, microsecond=0)
    return today if now < today else today + timedelta(days=1)


def _cents(value: object) -> Decimal:
    if value is None:
        return Decimal("0.00")
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)) or value < 0:
        raise ValueError("valor")
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _amount(value: object) -> Decimal | None:
    return Decimal(value) if isinstance(value, (int, Decimal)) and not isinstance(value, bool) else None


def _day(value: object) -> date:
    return date.fromisoformat(str(value)[:10])


def _tidy(text: object) -> str:
    return " ".join(str(text or "").split())


def _sheet(rows: Iterable[tuple[int, str]]) -> bytes:
    """Uma planilha só com os códigos, no formato que a conferência lê. O preço é só para a linha não ser pulada."""
    from openpyxl import Workbook

    book = Workbook()
    page = book.active
    page.title = "PROMOÇÃO"
    page.append(["CONFERIR CÓDIGOS"])
    page.append(["CÓDIGO", "PRODUTOS", "PROMOÇÃO"])
    for code, name in rows:
        page.append([code, name, .01])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def _strange(_text: str):
    raise ValueError("número inválido")


class CissLink:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.address = self.user = self._access = self._until = ""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if isinstance(raw, dict):
            self.address, self.user, self._access, self._until = (str(raw.get(key) or "") for key in ("address", "user", "access", "until"))
        if self._access and not self.ready():  # venceu: não fica nem o acesso velho no disco
            self.leave()

    # ---- Acesso ------------------------------------------------------------
    def ready(self, now: datetime | None = None) -> bool:
        try:
            return bool(self._access) and (now or datetime.now()) < datetime.fromisoformat(self._until)
        except (ValueError, TypeError):
            return False

    @property
    def cookie(self) -> str:
        """O acesso do dia, para o envio às TVs (``tv_site``), que é o mesmo login."""
        return self._access if self.ready() else ""

    def leave(self) -> None:
        self._access = self._until = ""
        self._save()

    def _save(self) -> None:
        data = {"address": self.address, "user": self.user, "access": self._access, "until": self._until}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass  # sem gravar, o acesso vale só até fechar

    def login(self, address: str, user: str, password: str) -> None:
        user = str(user or "").strip()
        host = clean_address(address)
        if not user or not password:
            raise ValueError("Digite o usuário e a senha das Ferramentas SR.")
        before = self.address, self.user, self._access, self._until
        self.address = host
        try:
            _body, cookies = self._send("login", form={"volta": "/", "usuario": user, "senha": password})
            self._access = "; ".join(f"{name}={value}" for name, value in cookies.items() if value)
            if not self._access:
                raise NeedLogin("Usuário ou senha não conferem.")
            self.user, self._until = user, expiry(datetime.now()).isoformat(timespec="seconds")
            try:
                self._ask("search", query={"q": "banana"})  # só vale se a consulta abrir de verdade
            except NeedLogin:
                raise NeedLogin("Usuário ou senha não conferem.") from None
        except Exception:
            self.address, self.user, self._access, self._until = before
            raise
        self._save()

    # ---- Consultas ------------------------------------------------------------
    def search(self, text: str) -> list[Hit]:
        """Até 20 produtos, por pedaço do nome. Número é código: vem o produto exato, mesmo o de balança com um ou dois dígitos."""
        text = " ".join(str(text or "").split())
        if (code := bare(text)) and code != "0" and (same := [hit for hit, _deal in self.exact(code)]):
            return same
        if len(text) < 3:
            return []
        words = " ".join(re.findall(r"\w+", text))
        for tried in dict.fromkeys((text, words)):
            try:
                rows = self._ask("search", query={"q": tried}).get("produtos") if len(tried) >= 3 else []
                break
            except Refused:  # o texto não serve para a busca: tenta só as palavras e, se nem assim, é "não achei"
                rows = []
        try:
            return [Hit(bare(row["sub"]), bare(row.get("ean")), " ".join(str(row["descricao"]).split()), not row.get("inativo")) for row in rows]
        except (TypeError, KeyError, AttributeError) as exc:
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}") from exc

    def prices(self, codes: Iterable[str]) -> dict[str, Item]:
        """Preço e custo por código interno. Ou vem tudo certo, ou dá erro: não há resposta pela metade."""
        asked = list(dict.fromkeys(code for code in map(bare, codes) if code and code != "0"))
        found: dict[str, Item] = {}
        for start in range(0, len(asked), BATCH):
            part = asked[start:start + BATCH]
            data = self._ask("prices", body={"lojas": [STORE], "subs": [int(code) for code in part]})
            try:
                if str(STORE) not in data["lojas"]:
                    raise CissError("Seu usuário das Ferramentas SR não vê os preços de Santa Juliana. Fale com quem cuida das Ferramentas SR.")
                for code, row in data["produtos"].items():
                    here = row["lojas"].get(str(STORE))
                    if code in part and here is not None:
                        found[code] = Item(code, " ".join(str(row["descricao"]).split()), _cents(here["preco"]), _cents(here["custo"]), not row.get("inativo"), bool(row.get("kg")))
            except (TypeError, KeyError, AttributeError, ValueError, ArithmeticError) as exc:
                raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}") from exc
        if len(found) < len(asked) * (.8 if len(asked) >= 20 else 0) or asked and not found:
            raise CissError(f"A resposta das Ferramentas SR veio incompleta ({len(found)} de {len(asked)} produtos). {KEPT}")
        return found

    def exact(self, code: str) -> list[tuple[Hit, Deal | None]]:
        """Os produtos deste código (de barras, de balança ou interno), com a oferta cadastrada que vale agora ou ainda vai começar."""
        code, found = bare(code), {}
        if not code or code == "0":
            return []
        try:
            rows = self._ask("lookup", query={"q": code}).get("produtos") or []
        except Refused:
            return []
        try:
            for row in rows:
                number, ean = bare(row.get("codigo")), bare(row.get("ean"))
                if code not in (number, ean):
                    if len(code) < BARCODE or "barras" not in str(row.get("bateu") or ""):
                        continue  # só um pedaço do código
                    ean = code  # um dos outros códigos de barras do mesmo produto
                deal = None
                for shop in row.get("lojas") or []:
                    offer = shop.get("promo")
                    if "JULIANA" in str(shop.get("loja") or "").upper() and offer and offer.get("fim"):
                        deal = Deal(_day(offer.get("inicio") or offer["fim"]), _day(offer["fim"]), _cents(offer.get("valor")), name=str(offer.get("nome") or ""))
                found[number] = Hit(number, ean, " ".join(str(row["descricao"]).split()), not row.get("inativo")), deal
        except (TypeError, KeyError, AttributeError, ValueError, ArithmeticError) as exc:
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}") from exc
        return list(found.values())

    def offer(self, code: str, name: str = "") -> tuple[Hit | None, Deal | None]:
        """O produto deste código da planilha (interno ou de barras) e a oferta dele."""
        found = {hit.code: (hit, deal) for hit, deal in self.exact(code)}
        return found.get(pick(bare(code), name, [hit for hit, _deal in found.values()]), (None, None))

    def deals(self, code: str) -> list[Deal]:
        """As promoções dos últimos seis meses, da mais nova para a mais antiga."""
        rows = self._ask("history", query={"loja": STORE, "codigo": bare(code)}).get("promocoes") or []
        try:
            found = [Deal(_day(row["inicio"]), _day(row.get("fim") or row["inicio"]), _cents(row["preco_promo"]), _cents(row.get("custo")),
                          _amount(row.get("vendeu_dia")), _amount(row.get("antes_dia")), normal=_cents(row.get("preco_normal"))) for row in rows if row.get("preco_promo")]
        except (TypeError, KeyError, AttributeError, ValueError, ArithmeticError) as exc:
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}") from exc
        return sorted(found, key=lambda deal: (deal.start, deal.end), reverse=True)

    def chains(self, hits: Iterable[Hit]) -> dict[str, Linked]:
        """Por código interno, o produto e a cadeia de preço dele. Usa a conferência de planilha das Ferramentas SR, que não grava nada."""
        asked = list({hit.code: hit for hit in hits if hit.code}.values())
        found: dict[str, Linked] = {}
        for start in range(0, len(asked), CHAIN_BATCH):
            part = asked[start:start + CHAIN_BATCH]
            # Pelo código de barras quando tem: um número curto pode ser o interno de um e o de barras de outro.
            sheet = _sheet([(int(hit.ean if len(hit.ean) >= BARCODE else hit.code), hit.name) for hit in part])
            data = self._ask("chains", query={"loja": STORE}, sheet=sheet)
            try:
                chains, mine = {}, {}
                for row in data["linhas"]:
                    if not row.get("sub"):
                        continue
                    code = bare(row["sub"])
                    member = Member(code, bare(row.get("barras")) or code, _tidy(row["ciss"]))
                    mine[code] = member, not row.get("inativo"), bare(row.get("id_cadeia"))
                    if number := mine[code][2]:
                        chains.setdefault(number, {})[code] = member
                names = {}
                for row in data["cadeias"]:
                    number = bare(row["id"])
                    names[number] = _tidy(row["nome"])
                    for other in row["outros"]:
                        code = bare(other["sub"])
                        chains.setdefault(number, {}).setdefault(code, Member(code, bare(other.get("barras")) or code, _tidy(other["nome"])))
            except (TypeError, KeyError, AttributeError, ValueError) as exc:
                raise CissError("As Ferramentas SR responderam de um jeito diferente. Não consegui ver a cadeia de preço.") from exc
            wanted = {hit.code for hit in part}
            for code, (member, active, number) in mine.items():
                if code in wanted:  # se o CISS entendeu outro produto, este fica sem resposta
                    many = tuple(chains.get(number, {}).values()) if number else ()
                    found[code] = Linked(member, active, Chain(number, names.get(number, ""), many) if len(many) > 1 else None)
        return found

    # ---- Rede -------------------------------------------------------------------
    def _ask(self, what: str, *, query: dict | None = None, body: dict | None = None, sheet: bytes | None = None) -> dict:
        if not self.ready():
            raise NeedLogin("Entre nas Ferramentas SR para atualizar.")
        raw, _cookies = self._send(what, query=query, body=body, sheet=sheet)
        try:
            data = json.loads(raw.decode("utf-8"), parse_float=Decimal, parse_constant=_strange)
        except ValueError as exc:
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}") from exc
        if not isinstance(data, dict):
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}")
        if data.get("erro"):
            raise CissError(f"As Ferramentas SR avisaram: {str(data['erro'])[:200]}")
        return data

    def _send(self, what: str, *, query: dict | None = None, body: dict | None = None, form: dict | None = None,
              sheet: bytes | None = None) -> tuple[bytes, dict[str, str]]:
        method, port, path = _ALLOWED[what]
        url = f"http://{clean_address(self.address)}:{port}{path}" + (f"?{urlencode(query)}" if query else "")
        headers = {"Accept": "application/json, text/html", "User-Agent": "SR Studio"}
        data = None
        if form is not None:
            data, headers["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        elif sheet is not None:
            data, headers["Content-Type"], headers["X-Arquivo"] = sheet, "application/octet-stream", "SR%20Studio.xlsx"
        if what != "login":
            headers["Cookie"] = self._access
        try:
            # Sem o proxy do Windows: o site fica na rede da loja.
            with build_opener(ProxyHandler({}), _Stay()).open(Request(url, data=data, headers=headers, method=method), timeout=25) as answer:
                raw, cookies = answer.read(_MOST + 1), answer.headers.get_all("Set-Cookie") or []
        except HTTPError as exc:
            with exc:
                moved, cookies = exc.code in (301, 302, 303, 307, 308), exc.headers.get_all("Set-Cookie") or []
            if what == "login" and moved:  # entrou: o site manda para a tela inicial
                return b"", _cookies(cookies)
            if exc.code == 401 or moved:
                if what != "login":
                    self.leave()
                raise NeedLogin("O acesso às Ferramentas SR venceu. Entre de novo." if what != "login"
                                else "Usuário ou senha não conferem.") from None
            if exc.code == 403:
                raise CissError("Seu usuário não pode ver esta consulta nas Ferramentas SR. Fale com quem cuida das Ferramentas SR.") from None
            raise (Refused if exc.code == 400 else CissError)(f"As Ferramentas SR não responderam como esperado ({exc.code}). {KEPT}") from None
        except (URLError, OSError) as exc:
            raise CissError("Não consegui falar com as Ferramentas SR. Confira se este computador está na rede da loja. " + KEPT) from exc
        if len(raw) > _MOST:
            raise CissError(f"As Ferramentas SR responderam de um jeito diferente. {KEPT}")
        return raw, _cookies(cookies)


def _cookies(lines: Iterable[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in lines:
        try:
            found.update({name: part.coded_value for name, part in SimpleCookie(line).items()})
        except CookieError:
            continue
    return found


__all__ = ["Chain", "CissError", "CissLink", "Deal", "Hit", "Item", "Linked", "Member", "NeedLogin", "bare", "clean_address", "expiry", "pick"]
