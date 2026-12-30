"""Um site do Clube de mentira: o formulário tem os mesmos rótulos, na mesma ordem, do painel de verdade (visto em 30/12/2026)."""
from __future__ import annotations

import re
import threading
from email.parser import BytesParser
from email.policy import HTTP
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

from PIL import Image

PASSWORD = "senha-inventada-7"
STORES = {"200588": "SR Clube Smart - Nova Ponte", "200594": "SR Clube Smart - Santa Juliana"}
CAROUSELS = {"3882": "Promoções", "3963": "Bebidas Alcoólicas", "3972": "Frios", "3884": "Especial"}
UNITS = {"1": "Peça", "2": "Quilograma", "5": "Unidade"}
LOGIN = '<form method="post"><input type="hidden" name="authenticity_token" value="t0k"><input type="email" name="admin[email]"><input type="password" name="admin[password]"></form>'


def picture(color: str = "red", size=(300, 500)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def record(name: str, codes: str, normal: str = "10,00", club: str = "8,00", *, start: str = "2026-12-01T05:30", end: str = "2026-12-05T15:30", image: bytes | None = None,
           stores=("200588", "200594"), on: bool = True, special: str = "") -> dict:
    return {"name": name, "about": name, "codes": codes, "normal": normal, "club": club, "start": start, "end": end, "image": image, "stores": list(stores), "on": on, "special": special,
            "unit": "5", "kind": "1", "carousel": "3882", "limit": "0", "days": "3", "free": True, "type": "1"}


class FakeClub:
    def __init__(self) -> None:
        self.records: dict[int, dict] = {}
        self.asked: list[tuple[str, str]] = []
        self.mode = ""  # refuse, drop-label, wrong-price, both-stores, lost-answer, expired, to-show
        self.next = 300000
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def do_GET(self) -> None:
                site.handle(self, b"")

            def do_POST(self) -> None:
                site.handle(self, self.rfile.read(int(self.headers.get("Content-Length") or 0)))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def add(self, number: int, **made) -> None:
        self.records[number] = record(**made)

    def writes(self) -> list[tuple[str, str]]:
        return [item for item in self.asked if item[0] == "POST" and item[1] != "/admin/login"]

    # ---- Respostas ------------------------------------------------------------------
    def handle(self, web, body: bytes) -> None:
        url = urlsplit(web.path)
        self.asked.append((web.command, url.path))

        def answer(status: int, text: str | bytes = "", **headers) -> None:
            data = text if isinstance(text, bytes) else text.encode()
            web.send_response(status)
            for key, value in headers.items():
                web.send_header(key.replace("_", "-"), value)
            web.send_header("Content-Length", str(len(data)))
            web.end_headers()
            web.wfile.write(data)

        if url.path == "/admin/login":
            if web.command == "GET":
                return answer(200, LOGIN, Set_Cookie="sessao=nova; Path=/")
            ok = parse_qs(body.decode()).get("admin[password]") == [PASSWORD]
            return answer(302, Location="/admin", Set_Cookie="sessao=entrou; Path=/") if ok else answer(200, LOGIN)
        if match := re.fullmatch(r"/fotos/(\d+)\.jpg", url.path):
            return answer(200, self.records[int(match[1])]["image"])
        if "sessao=entrou" not in (web.headers.get("Cookie") or "") or self.mode == "expired":
            return answer(302, Location="/admin/login")
        base = "/admin/discounts/without_points"
        if web.command == "POST":
            return self._write(web, url.path, body, answer)
        if url.path == base:
            return answer(200, self._list(parse_qs(url.query)))
        if url.path == f"{base}/new":
            return answer(200, self._form(None, None))
        match = re.fullmatch(rf"{base}/(\d+)(/edit)?", url.path)
        if not match or int(match[1]) not in self.records:
            return answer(404)
        return answer(200, self._form(int(match[1]), self.records[int(match[1])], show=not match[2]))

    def _write(self, web, path: str, body: bytes, answer) -> None:
        message = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + web.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
        sent: dict[str, list] = {}
        for part in message.iter_parts():
            data = part.get_payload(decode=True)
            named = part.get_filename()
            sent.setdefault(part.get_param("name", header="content-disposition"), []).append(data if named is not None else data.decode())
        self.sent = sent
        if sent["authenticity_token"] != ["t0k"]:
            return answer(422)
        if self.mode == "refuse":
            return answer(200, self._form(None, None).replace("<form", '<div class="alert alert-danger">Nome já está em uso</div><form', 1))
        update = sent.get("_method") == ["patch"]
        number = int(path.rsplit("/", 1)[-1]) if update else self.next
        self.next += not update
        old = self.records.get(number, {})
        one = {key: sent[f"discount[{field}]"][-1] for key, field in (("name", "name"), ("about", "description"), ("codes", "family_codes"), ("normal", "price"), ("club", "promo_price"),
               ("start", "starts_at"), ("end", "expires_at"), ("unit", "unit_id"), ("kind", "code_kind"), ("carousel", "carousel_id"), ("limit", "limit"), ("days", "days"), ("type", "promotion_type"))}
        self.records[number] = {**old, **one, "stores": [item for item in sent["discount[shop_store_ids][]"] if item], "free": sent["discount[free]"][-1] == "1", "on": old.get("on", True),
                                "image": sent["discount[image]"][0] or old.get("image"), "special": old.get("special", "")}
        if self.mode == "wrong-price" and one["club"] != "0,01":
            self.records[number]["club"] = "100,00"
        if self.mode == "both-stores":
            self.records[number]["stores"] = list(STORES)
        if self.mode == "lost-answer":
            web.connection.close()
            return None
        return answer(302, Location=f"{self.url}/admin/discounts/without_points" + (f"/{number}" if self.mode == "to-show" else ""))

    def _list(self, query: dict) -> str:
        code, store = query.get("by_family_code", [""])[0], query.get("by_shop_store", [""])[0]
        rows = ""
        for number, item in self.records.items():
            if code in item["codes"] and store in item["stores"]:
                icon = "check text-success" if item["on"] else "times text-danger"
                rows += (f'<tr><td>#{number}</td><td>{escape(item["name"])}</td><td>{item["codes"].split(";")[0]}</td><td>R$ {item["normal"]}</td><td>R$ {item["club"]}</td>'
                         f'<td><a href="/admin/discounts/change-status/{number}"><i class="fas fa-{icon}"></i></a></td>'
                         f'<td><a href="/admin/discounts/without_points/{number}">Visualizar</a><a href="/admin/discounts/without_points/{number}/edit">Editar</a></td></tr>')
        return f"<table><tr><th>ID</th><th>NOME</th><th>CÓDIGO</th><th>PREÇO</th><th>PROMO</th><th>STATUS</th><th>AÇÕES</th></tr>{rows}</table>"

    def _form(self, number: int | None, item: dict | None, *, show: bool = False) -> str:
        have = item or {"name": "", "about": "", "codes": "", "normal": "", "club": "", "start": "", "end": "", "unit": "5", "kind": "0", "carousel": "3882", "limit": "", "days": "",
                        "free": False, "type": "1", "stores": list(STORES), "image": None, "special": ""}
        off = " disabled" if show else ""

        def need(text: str) -> str:
            return f'<abbr title="required">*</abbr> {text}'

        def text(label: str, key: str, value: str, kind: str = "text") -> str:
            return f'<div><label class="form-label" for="discount_{key}">{need(label)}</label><input type="{kind}" name="discount[{key}]" id="discount_{key}" value="{escape(value)}"{off}></div>'

        def select(label: str, key: str, options: dict, chosen) -> str:
            rows = "".join(f'<option value="{value}"{" selected" if value in chosen else ""}>{shown}</option>' for value, shown in options.items())
            many = key.endswith("[]")
            ident = "discount_" + key.replace("[]", "")
            name = f"discount[{key[:-2]}][]" if many else f"discount[{key}]"
            return (f'<label for="{ident}">{label}</label>' + (f'<input type="hidden" name="{name}" value="">' if many else "")
                    + f'<select name="{name}" id="{ident}"{" multiple" if many else ""}{off}>{rows}</select>')

        price = "" if show else ('<label for="row_stores">Lojas</label><input type="hidden" name="discount[store_prices][0][store_ids][]" value=""><select id="row_stores" multiple '
                                 'name="discount[store_prices][0][store_ids][]"><option value="200588">SR Clube Smart - Nova Ponte</option><option value="200594">SR Clube Smart - Santa Juliana</option></select>'
                                 '<label for="row_price"><abbr>*</abbr> Preço</label><input type="text" id="row_price" name="discount[store_prices][0][price]" value="">')
        special = f"<ul><li>SR Clube Smart - Santa Juliana: de R$ 9,99 por R$ {have['special']}</li></ul>" if have["special"] else ""
        photo = f'<img src="{self.url}/fotos/{number}.jpg">' if have["image"] else ""
        codes = "Códigos do produto" if self.mode == "drop-label" else "Códigos dos produtos"
        action = f"/admin/discounts/without_points{'' if number is None else f'/{number}'}"
        return f"""<html><img src="/logo.png" alt="Loading"><form class="simple_form" enctype="multipart/form-data" action="{action}" accept-charset="UTF-8" method="post">
{'' if number is None else '<input type="hidden" name="_method" value="patch">'}<input type="hidden" name="authenticity_token" value="t0k">
<h4>Promoção</h4><input type="hidden" name="discount[promotion_type]" id="discount_promotion_type" value="{have['type']}">
<div><img alt="Promotion type 1" src="/assets/1.png">De / por</div><div><img alt="Promotion type 2" src="/assets/2.png">Leve + Pague -</div>
{text('Preço Unitário', 'price', have['normal'])}{text('Preço promocional', 'promo_price', have['club'])}{text('Pague', 'pay', '', 'number')}
{select(need('Unidade'), 'unit_id', UNITS, [have['unit']])}{select(need('Tipo do código'), 'code_kind', {'': '', '0': 'Interno', '1': 'Barras'}, [have['kind']])}
<h5>Produto a receber o desconto</h5><label for="discount_family_codes">{codes} <a href="/admin/open-category-codes?id=1"><i></i></a></label>
<textarea name="discount[family_codes]" id="discount_family_codes"{off}>
{have['codes']}</textarea>
<label for="discount_other_codes">{need('Códigos dos produtos')}</label><textarea name="discount[other_codes]" id="discount_other_codes" disabled></textarea>
<label>Considerar apenas preço do PDV<input type="hidden" name="discount[pdv]" value="0"><input type="checkbox" id="discount_pdv" name="discount[pdv]" value="1"><label for="discount_pdv"></label></label>
<h4>Detalhes</h4>{select('Indústria', 'industry_id', {'631': 'Padrão'}, ['631'])}{text('Nome', 'name', have['name'])}{text('Descrição', 'description', have['about'])}
{text('Limite por cliente', 'limit', have['limit'], 'number')}{text('Dias para Resgate após ativação', 'days', have['days'], 'number')}
{select(need('Lojas'), 'shop_store_ids[]', STORES, have['stores'])}
{text('Ativar em', 'starts_at', have['start'], 'datetime-local')}{text('Inativar em', 'expires_at', have['end'], 'datetime-local')}
<a href="#">Preços por loja</a>{special}{price}{select('Carrossel', 'carousel_id', CAROUSELS, [have['carousel']])}
<label>Não exigir ativação no App<input type="hidden" name="discount[free]" value="0"><input type="checkbox" id="discount_free" name="discount[free]" value="1"{' checked' if have['free'] else ''}><label for="discount_free">Não exigir ativação no App</label></label>
<h4>Imagem <small>(Formato 1:1. Recomendado 400x400 pixels)</small></h4>{'' if show else '<input type="file" name="discount[image]" id="discount_image">'}<input type="hidden" name="image_web" value="">{photo}
<button type="submit" name="commit">Salvar</button></form><img src="/avatar.png" alt="ajuda"></html>"""
