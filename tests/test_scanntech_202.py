"""Beta 2.02: as promoções aceitas na Scanntech, lidas de um site de mentira que responde como o de verdade. Só leitura; a senha não vai para o computador."""
from __future__ import annotations

import io
import json
import os
from base64 import b64encode
from datetime import date, timedelta
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from test_montador_200 import _until, line, promo
from test_montador_201 import screen, table  # noqa: F401 - a tela do Montador

from srstudio import access
from srstudio.posters.importers import PromotionWorkbookImporter
from srstudio.posters.promo_list import SCAN, block_of, check, file_name, parts_of, repeat, scan_line, scan_short, twins, write_sheet
from srstudio.products import scanntech
from srstudio.products.ciss import CissError, NeedLogin
from srstudio.products.scanntech import Offer, ScanLink

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
TODAY = date.today()
SOON, PAST = (TODAY + timedelta(days=5)).isoformat(), (TODAY - timedelta(days=3)).isoformat()
START = (TODAY - timedelta(days=10)).isoformat()
SECRET = "senha-inventada-9"


def raw(number, title, goods, price=None, *, many=1, pays=None, end=SOON, limit=10, home=("ACEPTADA", 10.0, 12.0), other=("ACEPTADA", 11.0, 13.0), pay=()):
    def place(code, name, state):
        sums = {key: {"minimo": value, "maximo": value, "estimado": False} for key, value in zip(("conPromocion", "sinPromocion"), state[1:], strict=True)}
        return {"localParticipante": {"codigo": code, "descripcionLocal": name}, "estado": state[0], "importes": sums}
    return {"id": number, "titulo": title, "tipo": 1 if pays else 4, "autor": {"descripcion": "Ambev"}, "vigenciaDesde": START, "vigenciaHasta": end, "formasDePago": list(pay),
            "detalles": {"packA": {"items": [{"cantidad": many, "articulosPosibles": [{"codigoBarras": code, "nombre": name} for code, name in goods]}]}, "precio": price, "paga": pays},
            "parametrosPromocion": {"maximoTickets": limit}, "propuestas": [place(11, "OUTRA LOJA LTDA", other), place(22, "SUP RODRIGUES JOSE RODRIGUES 2", home)]}


SKOL = raw(1, "POR R$ 53,82 SKOL MULTPACK 350ML LT C/ 18", [("7891149107773", "CERVEJA SKOL PILSEN LT 18X350ML")], 53.82, home=("ACEPTADA", 53.82, 66.24))
GOODS = [
    SKOL,
    raw(2, "POR R$ 53,88 ORIGINAL 350ML LT C/ 12", [("7891991000001", "CERVEJA ORIGINAL LT 12X350ML")], 53.88, home=("ACEPTADA", 53.88, 59.88)),
    raw(3, "POR R$ 50,28 ORIGINAL MULTPACK 350ML LT C/ 12", [("7891991000001", "CERVEJA ORIGINAL LT 12X350ML")], 50.28, home=("ACEPTADA", 50.28, 53.88)),
    raw(4, "LEVE 6 PAGUE 5 CORONA 330ML LN", [("7891149108718", "CERVEJA CORONA EXTRA LN 330ML")], None, many=6, pays=5, limit=120, home=("ACEPTADA", 42.25, 50.70)),
    raw(5, "RED BULL 355ML - SABORES POR R$ 11,99", [("9002490209346", "ENERG RED BULL TRAD LT 355ML"), ("9002490243678", "ENERGETICO RED BULL SUGAR FREE LATA 355ML")], 11.99, limit=24, home=("ACEPTADA", 11.99, 11.98)),
    raw(6, "POR R$ 7,49 PEPSI 2000ML", [("7892840802714", "REFRIG PEPSI COLA TWIST PET 2L"), ("7892840813444", "REFRIG PEPSI BLACK COLA ZERO PET 2L")], 7.49, limit=120, home=("ACEPTADA", 7.49, 9.64)),
    raw(7, "20% DE DESCONTO NO CAFE 250G", [("7890000000007", "CAFE 250G")], None, limit=0, home=("ACEPTADA", 8.0, 10.0), pay=[{"id": 1}]),
    raw(8, "POR R$ 4,49 SO NA OUTRA LOJA", [("7890000000008", "CERVEJA X LT 350ML")], 4.49, home=("RECHAZADA", 4.49, 5.0)),
    raw(9, "POR R$ 5,99 VENCIDA", [("7890000000009", "SUKITA 2L")], 5.99, end=PAST),
]


class Site:
    """Responde só o que o programa pode pedir."""

    def __init__(self, goods=GOODS) -> None:
        self.goods, self.asked, self.right = sorted(goods, key=lambda item: item["vigenciaHasta"], reverse=True), [], b64encode(f"loja:{SECRET}".encode()).decode()

    def __call__(self, request, timeout):
        self.asked.append((request.get_method(), request.full_url))
        assert request.full_url.startswith("https://backend.clubedepromos.com.br/club-promociones-services/minoristas/promociones") and request.data is None
        if request.headers["Authorization"] != f"Basic {self.right}":
            raise HTTPError(request.full_url, 401, "x", {}, io.BytesIO(b"{}"))
        where = urlsplit(request.full_url)
        if where.query:
            asked = parse_qs(where.query)
            assert asked["estado"] == ["ACEPTADA"] and "vigente" not in asked
            start = int(asked["inicio"][0])
            rows = [{"id": item["id"], "hasta": item["vigenciaHasta"]} for item in self.goods[start:start + int(asked["cantidad"][0])]]
            return io.BytesIO(json.dumps({"promociones": rows}).encode())
        return io.BytesIO(json.dumps(next(item for item in self.goods if str(item["id"]) == where.path.rsplit("/", 1)[1])).encode())


@pytest.fixture
def link(tmp_path) -> ScanLink:
    made = ScanLink(tmp_path / "scanntech.json", Site())
    made.login("loja", SECRET)
    made.refresh()
    return made


def by_id(link, number) -> Offer:
    return next(offer for offer in link.current() if offer.id == str(number))


# ---- Consulta -------------------------------------------------------------------------
def test_only_reading_exists():
    assert set(scanntech._READS) == {"list", "one"} and all(path.startswith("/club-promociones-services/minoristas/promociones") for path in scanntech._READS.values())
    source = open(scanntech.__file__, encoding="utf-8").read()
    assert 'method="GET"' in source and "POST" not in source and "PUT" not in source and "data=" not in source


def test_the_accepted_ones_of_this_store(link):
    assert link.stores == {11: "OUTRA LOJA LTDA", 22: "SUP RODRIGUES JOSE RODRIGUES 2"} and link.store == 22
    assert {offer.id for offer in link.current()} == {"1", "2", "3", "4", "5", "6", "7"}  # sem a rejeitada nesta loja e sem a vencida
    assert {method for method, _url in link._open.asked} == {"GET"} and not any(url.endswith("/9") for _method, url in link._open.asked)
    assert link.choose_store(11) and "8" in {offer.id for offer in link.current()}


def test_the_price_is_by_unit_like_in_the_sheet_of_the_store(link):
    said = {offer.id: (offer.name, str(offer.price), offer.limit_text) for offer in link.current()}
    assert said["1"] == ("CERVEJA SKOL PILSEN LATA 350ML 18X1", "2.99", "10CX") and said["3"] == ("CERVEJA ORIGINAL LATA 350ML 12X1", "4.19", "10CX")
    assert said["4"] == ("CERVEJA CORONA EXTRA LN 330ML LEVE 6 PAGUE 5", "7.04", "120")
    assert said["5"] == ("RED BULL 355ML SABORES", "11.99", "24") and said["6"] == ("PEPSI 2L", "7.49", "120") and said["7"][2] == ""
    assert by_id(link, 1).usual == Decimal("3.68")


def test_what_could_be_wrong_on_the_shelf_is_said(link):
    assert "cartão" in by_id(link, 7).warnings()[0] and "não é menor" in by_id(link, 5).warnings()[0] and not by_id(link, 1).warnings()
    assert link.repeated(by_id(link, 2)).id == "3" and link.repeated(by_id(link, 3)) is None


def test_the_password_never_reaches_the_disk(link, tmp_path):
    from srstudio.diagnostics import backup
    text = link.path.read_text(encoding="utf-8")
    assert SECRET not in text and link._open.right not in text and json.loads(text)["user"] == "loja" and "scanntech.json" in backup.SECRET
    assert SECRET not in repr(link) and link._open.right not in repr(link)
    again = ScanLink(link.path, link._open)
    assert not again.ready() and again.user == "loja" and [offer.id for offer in again.current()] == [offer.id for offer in link.current()]  # a última consulta continua à vista
    with pytest.raises(NeedLogin):
        again.refresh()


def test_another_person_enters_again(link, monkeypatch):
    assert link.ready()
    monkeypatch.setattr(access, "current", lambda: access.Person("ana", "Ana", "owner"))
    assert not link.ready()


def test_failures_are_said_in_words(tmp_path):
    made = ScanLink(tmp_path / "scanntech.json", Site())
    with pytest.raises(NeedLogin, match="não conferem"):
        made.login("loja", "errada")
    with pytest.raises(ValueError):
        made.login("", "")
    assert not made.ready() and not made.path.exists()

    def down(_request, timeout):
        raise OSError("sem rede")
    with pytest.raises(CissError, match="internet"):
        ScanLink(tmp_path / "x.json", down).login("a", "b")

    def blocked(request, timeout):
        raise HTTPError(request.full_url, 403, "x", {}, io.BytesIO(b""))
    with pytest.raises(CissError, match="403"):
        ScanLink(tmp_path / "x.json", blocked).login("a", "b")
    odd = ScanLink(tmp_path / "scanntech.json", Site())
    odd.login("loja", SECRET)
    odd._open = lambda _request, timeout: io.BytesIO(b'{"outra": 1}')
    with pytest.raises(CissError, match="diferente"):
        odd.refresh()


# ---- Planilha ----------------------------------------------------------------------------
def test_the_scan_part_of_the_sheet(link, tmp_path):
    made = promo("segunda", TODAY.isoformat(), SOON, line("ARROZ PATOSUL 5KG", "21,87", code="3"), scan_line(by_id(link, 1)), scan_line(by_id(link, 3)))
    assert [block_of(made, item) for item in made.lines] == ["economia", SCAN, SCAN] and not [issue for item in made.lines[1:] for issue in check(item) if issue.tone != "info"]
    _page, rows = table(write_sheet(made, tmp_path / file_name(made)))
    top = next(index for index, row in enumerate(rows) if str(row[0]).startswith("OFERTAS SCAN SANJU"))
    assert rows[top + 1][7] == "LIMITE" and rows[top + 3][:8] == [7891149107773, "LATA", "CERVEJA SKOL PILSEN LATA 350ML 18X1", None, None, 2.99, None, "10CX"]
    products = PromotionWorkbookImporter().import_file(tmp_path / file_name(made)).products
    assert {(item.code, item.price, item.cpf_limit) for item in products} >= {("7891149107773", Decimal("2.99"), "10CX"), ("7891991000001", Decimal("4.19"), "10CX")}
    assert [item.name for item in repeat(made).lines] == ["ARROZ PATOSUL 5KG"]  # as da Scanntech são escolhidas outra vez
    assert not twins(made, [promo("fds", SOON, SOON, scan_line(by_id(link, 1)))])


def test_the_end_of_the_scanntech_promotion_is_checked(link):
    late = (TODAY + timedelta(days=9)).isoformat()
    row = scan_line(by_id(link, 1))
    assert "vale só até" in scan_short(promo("fds", TODAY.isoformat(), late, row), row).text and scan_short(promo("fds", TODAY.isoformat(), SOON, row), row) is None
    assert SCAN in dict(parts_of("fds")) and SCAN not in dict(parts_of("quinta"))


# ---- Telas -----------------------------------------------------------------------------------
@needs_screen
def test_the_chosen_ones_enter_the_montador(screen, link):  # noqa: F811
    from srstudio.app.scanntech_view import ScanChooser
    view = screen(scan=link)
    assert view.scan_place.winfo_manager()  # Fim de Semana
    view.campaign.set("Quinta Filé")
    view._head_changed()
    assert not view.scan_place.winfo_manager()
    view.campaign.set("Segunda da Limpeza")
    view._head_changed()
    for key in ("start", "end"):
        view.vars[key].set(f"{TODAY:%d/%m/%Y}")
    view.choose_scan()
    window = next(child for child in view.winfo_children() if isinstance(child, ScanChooser))
    window.list._toggle(by_id(link, 1))
    window.list._toggle(by_id(link, 3))
    assert "2 marcadas" in window.use_button.cget("text")
    window.use()
    assert {item.scan for item in view.made.lines} == {"1", "3"} and "2 já na lista" in view.scan_count.cget("text")
    next(item for item in view.made.lines if item.scan == "1").promo = "2,89"
    view._show_table()
    view.choose_scan()
    window = next(child for child in view.winfo_children() if isinstance(child, ScanChooser))
    assert window.list.marks == {"1", "3"}
    window.list._toggle(by_id(link, 3))
    window.use()
    assert [(item.scan, item.promo) for item in view.made.lines] == [("1", "2,89")]  # o preço que a pessoa mudou fica
    view.tree.selection_set(view.made.lines[0].id)
    view._fill_move()
    assert view.move_menu.index("end") is None
    view.refresh()
    _until(view, lambda: not view.busy)
    assert view.made.lines[0].checked and view.made.lines[0].cost == 0


@needs_screen
def test_every_promotion_can_be_clicked(link):
    """Na 2.02, clicar na de caixa ("C/ 18") ou na "leve 6 pague 5" dava erro."""
    import tkinter as tk

    from srstudio.app.scanntech_view import ScanList
    root = tk.Tk()
    try:
        picker = ScanList(root, link, {}, lambda: None)
        picker.pack()
        said = {}
        picker.warnings = lambda _offer: []  # com aviso, os detalhes não aparecem
        for offer in picker.offers():
            picker.tree.selection_set(offer.id)
            root.update()
            said[offer.id] = picker.about.cget("text")
        assert "caixa com 18 por R$ 53,82" in said["1"] and "leve 6 pague 5, paga R$ 42,25" in said["4"] and len(set(said.values())) == len(said)
    finally:
        root.destroy()


@needs_screen
def test_the_tab_makes_the_poster_with_date_and_limit(tmp_path, link, monkeypatch):
    import tkinter as tk

    from srstudio.app import scanntech_view
    asked, printed, edited = [], [], []
    monkeypatch.setattr(scanntech_view.messagebox, "askyesno", lambda _title, text, **_more: asked.append(text) or False)
    root, desk = tk.Tk(), {}
    try:
        root.geometry("1200x760")
        view = scanntech_view.ScanView(root, tmp_path, link, desk=desk, on_edit=edited.append)
        monkeypatch.setattr(view, "can_print", lambda: True)
        monkeypatch.setattr(view, "print_batch", lambda batch, choose=False: printed.append(batch))
        root.update()
        view.print_now()
        assert not printed  # nada marcado
        view.picker._toggle(by_id(link, 1))
        _until(root, lambda: len(view.sheets) == 1)
        view.print_now()
        [[poster]] = printed
        assert (poster.name, poster.price, poster.unit, poster.limit, poster.code) == ("CERVEJA SKOL PILSEN LATA 350ML 18X1", "2,99", "À LATA", "10CX", "7891149107773")
        assert poster.validity == by_id(link, 1).validity and f"{date.fromisoformat(SOON):%d/%m/%Y}" in poster.validity
        view.picker._toggle(by_id(link, 7))
        view.print_now()
        assert "cartão" in asked[0] and len(printed) == 1  # quem não confirma não imprime
        view.picker.marks.clear()
        view.picker.toggle_all()
        assert view.picker.marks == {"1", "3", "4", "6"}  # as com aviso ficam para a pessoa
        view.picker.tree.selection_set("7")
        _until(root, lambda: "Não está marcado" in view.preview_note.cget("text"))
        view.edit()
        assert edited[0].name == "CAFE 250G"
        view.destroy()
        assert scanntech_view.ScanView(root, tmp_path, link, desk=desk).picker.marks == {"1", "3", "4", "6"}
    finally:
        root.destroy()


@needs_screen
def test_without_access_it_asks_and_keeps_the_last_query(tmp_path, link, monkeypatch):
    import tkinter as tk

    from srstudio.app import scanntech_view
    opened = []
    monkeypatch.setattr(scanntech_view, "ask_ciss", lambda _widget, _link, _work, _done, _failed, stop, **more: (opened.append(more["window"]), stop()))
    root = tk.Tk()
    try:
        again = ScanLink(link.path, link._open)
        view = scanntech_view.ScanList(root, again, {}, lambda: None)
        assert len(view.tree.get_children()) == 7 and "7 promoções aceitas. Consulta de hoje" in view.note.cget("text")
        view.refresh()
        assert opened == [scanntech_view.ScanLoginWindow] and not view.busy and len(view.tree.get_children()) == 7
        fresh = scanntech_view.ScanList(root, ScanLink(tmp_path / "nada.json"), {}, lambda: None)
        assert "Clique em Atualizar" in fresh.note.cget("text")
    finally:
        root.destroy()
