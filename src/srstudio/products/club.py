"""O preço do Clube, lido do site do aplicativo da loja (Beta 2.0). Só leitura.

Neste site, abrir certos endereços já liga, desliga ou muda a ordem de um desconto. Por isso o módulo só conhece os pedidos de ``_ALLOWED``
e nunca segue um link da página. A senha passa por ``login`` e não é guardada.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from srstudio.core.models import to_decimal
from srstudio.products.ciss import CissError, NeedLogin, bare

SITE = "https://www.crmmartins.com"
STORE = "200594"  # SR Clube Smart - Santa Juliana
_LOGIN = "/admin/login"
_ALLOWED = {
    "form": ("GET", _LOGIN),
    "login": ("POST", _LOGIN),
    "list": ("GET", "/admin/discounts/without_points"),
    "log": ("GET", "/admin/discounts/price-logs/{id}"),
}
_MOST = 6 * 1024 * 1024
_MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_WHEN = re.compile(r"(\d{1,2}) de (\w+) de (\d{4})(?:, (\d{2}):(\d{2}))?", re.IGNORECASE)
ODD = "O site do Clube respondeu de um jeito diferente. O preço do Clube ficou em branco."


@dataclass(frozen=True, slots=True)
class Discount:
    id: str
    name: str
    code: str
    retail: Decimal
    price: Decimal


@dataclass(frozen=True, slots=True)
class ClubPrice:
    at: datetime  # quando o preço foi cadastrado
    retail: Decimal
    price: Decimal


class _Stay(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class _Page(HTMLParser):
    """As linhas das tabelas e os campos do formulário de entrada; o texto das listas de escolher não conta."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.fields: dict[str, tuple[str, str]] = {}
        self._cell: list[str] | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs) -> None:
        found = dict(attrs)
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._cell = []
        elif tag in ("select", "script", "style"):
            self._skip += 1
        elif tag == "input" and found.get("name"):
            self.fields[found["name"]] = (str(found.get("type") or "text").lower(), str(found.get("value") or ""))

    def handle_endtag(self, tag) -> None:
        if tag in ("td", "th") and self._cell is not None:
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag in ("select", "script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data) -> None:
        if self._cell is not None and not self._skip:
            self._cell.append(data)


def _page(raw: bytes) -> _Page:
    page = _Page()
    page.feed(raw.decode("utf-8", "replace"))
    return page


def _price(text: str) -> Decimal | None:
    return to_decimal(text) if re.search(r"\d", text) else None


def _when(text: str) -> datetime | None:
    if not (match := _WHEN.search(text)) or match[2].lower() not in _MONTHS:
        return None
    return datetime(int(match[3]), _MONTHS.index(match[2].lower()) + 1, int(match[1]), int(match[4] or 0), int(match[5] or 0))


class ClubLink:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.user = ""
        self._cookies: dict[str, str] = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.user = str(raw.get("user") or "")
            self._cookies = {str(key): str(value) for key, value in (raw.get("access") or {}).items()}
        except (OSError, ValueError, AttributeError):
            pass

    def ready(self) -> bool:
        return bool(self._cookies and self.user)

    def leave(self) -> None:
        self._cookies = {}
        self._save()

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps({"user": self.user, "access": self._cookies}, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass

    def login(self, user: str, password: str) -> None:
        user = str(user or "").strip()
        if not user or not password:
            raise ValueError("Digite o e-mail e a senha do site do Clube.")
        before = self.user, dict(self._cookies)
        self._cookies = {}
        try:
            fields = _page(self._send("form")).fields
            secret = next((name for name, (kind, _value) in fields.items() if kind == "password"), "")
            mail = next((name for name, (kind, _value) in fields.items() if kind == "email"), "") or next((name for name, (kind, _v) in fields.items() if kind == "text"), "")
            if not secret or not mail:
                raise CissError("A tela de entrada do Clube mudou. O preço do Clube ficou em branco.")
            form = {name: value for name, (kind, value) in fields.items() if kind == "hidden"} | {mail: user, secret: password}
            self._send("login", form=form)
            self.user = user
            try:
                self._send("list", query={"by_family_code": "0", "by_shop_store": STORE})
            except NeedLogin:
                raise NeedLogin("E-mail ou senha do Clube não conferem.") from None
        except Exception:
            self.user, self._cookies = before
            raise
        self._save()

    # ---- Consultas ------------------------------------------------------------
    def find(self, code: str) -> Discount | None:
        """O desconto deste código em Santa Juliana. O código é o mesmo das planilhas (barras ou balança)."""
        code = bare(code)
        if not code:
            return None
        page = _page(self._send("list", query={"by_family_code": code, "by_shop_store": STORE}))
        columns = next(({" ".join(text.upper().split()): index for index, text in enumerate(row)} for row in page.rows if "PROMO" in row or "Promo" in row), None)
        if columns is None:
            raise CissError(ODD)
        try:
            for row in page.rows:
                if len(row) > columns["PROMO"] and row[columns["ID"]].startswith("#") and bare(row[columns["CÓDIGO"]]) == code:
                    price = _price(row[columns["PROMO"]])
                    if price:
                        return Discount(row[columns["ID"]].lstrip("#"), row[columns["NOME"]], code, _price(row[columns["PREÇO"]]) or Decimal(0), price)
        except KeyError as exc:
            raise CissError(ODD) from exc
        return None

    def prices(self, discount: Discount) -> list[ClubPrice]:
        """Os preços que este desconto já teve, do mais novo para o mais antigo."""
        if not discount.id.isdigit():
            return []
        found = []
        for row in _page(self._send("log", id=discount.id)).rows:
            if len(row) >= 4 and (at := _when(row[0])) and (price := _price(row[3])):
                found.append(ClubPrice(at, _price(row[2]) or Decimal(0), price))
        return sorted(found, key=lambda item: item.at, reverse=True)

    def last(self, code: str) -> ClubPrice | None:
        discount = self.find(code)
        return next(iter(self.prices(discount)), None) if discount else None

    # ---- Rede -------------------------------------------------------------------
    def _send(self, what: str, *, query: dict | None = None, form: dict | None = None, id: str = "") -> bytes:  # noqa: A002
        method, path = _ALLOWED[what]
        if what in ("list", "log") and not self._cookies:
            raise NeedLogin("Entre no site do Clube para ver o último preço.")
        url = SITE + path.format(id=id) + (f"?{urlencode(query)}" if query else "")
        headers = {"User-Agent": "SR Studio", "Accept": "text/html"}
        if self._cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in dict(self._cookies).items())
        data = urlencode(form).encode() if form is not None else None
        try:
            with build_opener(_Stay()).open(Request(url, data=data, headers=headers, method=method), timeout=25) as answer:
                raw = answer.read(_MOST)
                self._keep(answer.headers.get_all("Set-Cookie"))
        except HTTPError as exc:
            with exc:
                self._keep(exc.headers.get_all("Set-Cookie"))
                where = str(exc.headers.get("Location") or "")
            if exc.code in (301, 302, 303, 307, 308):
                if what == "login" and "login" not in where:
                    return b""
                if what == "login":
                    raise NeedLogin("E-mail ou senha do Clube não conferem.") from None
                if "login" in where or "sign_in" in where:
                    self.leave()
                    raise NeedLogin("O acesso ao site do Clube venceu. Entre de novo.") from None
                raise CissError(ODD) from None
            if exc.code in (401, 422):
                raise NeedLogin("E-mail ou senha do Clube não conferem." if what == "login" else "O acesso ao site do Clube venceu. Entre de novo.") from None
            raise CissError(f"O site do Clube não respondeu como esperado ({exc.code}). O preço do Clube ficou em branco.") from None
        except (URLError, OSError) as exc:
            raise CissError("Não consegui falar com o site do Clube. Confira a internet. O preço do Clube ficou em branco.") from exc
        if what in ("list", "login") and any(kind == "password" for kind, _value in _page(raw).fields.values()):
            raise NeedLogin("E-mail ou senha do Clube não conferem." if what == "login" else "O acesso ao site do Clube venceu. Entre de novo.")
        return raw

    def _keep(self, lines) -> None:
        for line in lines or []:
            try:
                for name, part in SimpleCookie(line).items():
                    if part.value:
                        self._cookies[name] = part.coded_value
            except CookieError:
                continue


__all__ = ["ClubLink", "ClubPrice", "Discount"]
