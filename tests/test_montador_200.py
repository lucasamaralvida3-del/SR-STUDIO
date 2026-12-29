"""Beta 2.0: do caderno à planilha. Os produtos e os preços são inventados; as escritas são como as do caderno da loja."""
from __future__ import annotations

import io
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.error import HTTPError

import pytest
from PIL import Image

from srstudio.importers import photo_list
from srstudio.importers.photo_list import ReaderError, ReaderKey, read_photo
from srstudio.posters import price_form
from srstudio.posters.importers import PromotionWorkbookImporter
from srstudio.posters.promo_list import CAMPAIGNS, Line, ListShelf, PromoList, Variant, check, file_name, problems, repeat, same_price, shared_name, twins, write_sheet
from srstudio.products.ciss import Hit
from srstudio.products.match import Matcher, Memory, score, size_of

STORE = """FAROFA PRONTA SR 400G|FAROFA YOKI TRADICIONAL 400G|AGUA DE COCO DUCOCO BLEND 1L|AGUA DE COCO DUCOCO 200ML|ARROZ VASCONCELOS 5KG TP1|ARROZ PATOSUL 5KG|FEIJAO VASCONCELOS 1KG CARIOCA
AZEITONA VD TIO PACO 500G|AZEITONA VD TIO PACO 200G|MAIONESE HELLMANNS 500G|MAIONESE HELLMANNS 250G|MAIONESE HEINZ 390G|MAC LASANHA DIRETO AO FORNO SANTA AMALIA 500G|BOMBOM GAROTO 250G
BOMBOM NESTLE ESPECIALIDADES 251G|CREME DE LEITE CAMPONESA TP 200G|LEITE CONDENSADO DELTA 395G|LEITE CONDENSADO ITAMBE 395G|PAO DE FORMA SR 500G|COCA COLA 2,5L|COCA COLA 2L|ENERGETICO EXTRA POWER 2L
AGUA MIN CRYSTAL S/GAS 500ML|AGUA MIN CRYSTAL C/GAS 500ML|VINHO PERGOLA 1L TINTO SUAVE|CAMPARI 998ML|CELEBRATE 660ML|CHUVA DE PRATA 660ML|BATATA PALHA RUFFLES 100G|QUEIJO COALHO OURO TAQUARI 285G
SAL PARRILLA SR 500G|LENTILHA KODILAR 500G|TODDY 750G ORIGINAL|TODDY 370G|CREME DENTAL COLGATE MPA 180G|ABS INTIMUS COBERTURA SECA C/16|DESOD REXONA AERO 150ML CLINICAL|SABONETE PALMOLIVE 85G SUAVE
MARGARINA QUALY 500G C/SAL|LEITE PO CAMPONESA 400G INTEGRAL SC|LEITE UHT DELTA 1L INTEGRAL|ACUCAR CRISTAL DELTA 5KG|SABAO PO TIXAN 2,2KG PRIMAVERA|DET YPE 500ML NEUTRO|DET YPE 500ML COCO|DET YPE 500ML MACA
RACAO TITAN 15KG|MACARRAO SAFRA 500G ESPAGUETE|OLEO SOJA ABC 900ML|OLEO COMPOSTO LISBOA 500ML|EXTRATO TOMATE ELEFANTE POTE 300G|MILHO VD PREDILECTA SACHE 170G|BISCOITO PASSATEMPO RECHEADO 130G CHOC
CHOCOBISCUIT BAUDUCCO 80G|CAFE REI 500G|PAPEL HIG DUETTO 12X1|SHAMPOO SEDA 325ML CERAMIDAS|SHAMPOO SEDA 325ML LISO|SHAMPOO SEDA 325ML CACHOS|SEMENTE TOPSEED TOMATE|CAFE VASCONCELOS 500G|BALA FINI 90G BEIJOS|BALA FINI 90G BANANA"""
CATALOG = {str(100 + number): (str(7890000000000 + number), name) for number, name in enumerate(STORE.replace("\n", "|").split("|"))}
BY_NAME = {name: code for code, (_ean, name) in CATALOG.items()}


class Link:
    """Responde como o CISS: pedaço de palavra igual, até 20, em ordem alfabética."""

    def __init__(self) -> None:
        self.asked = []

    def search(self, text):
        self.asked.append(text)
        parts = text.upper().split()
        rows = [Hit(code, ean, name, True) for code, (ean, name) in CATALOG.items() if parts and (parts[0] in (code, ean) or all(part in name for part in parts))]
        return sorted(rows, key=lambda hit: hit.name)[:20]


@pytest.fixture
def matcher(tmp_path) -> Matcher:
    return Matcher(Link(), Memory(tmp_path / "aprendida.json"))


# ---- Achar o produto -----------------------------------------------------------
@pytest.mark.parametrize(("text", "name"), [
    ("Água de Coco DucocoBlend 1lt", "AGUA DE COCO DUCOCO BLEND 1L"), ("Maionese Hellmanns 500gr", "MAIONESE HELLMANNS 500G"), ("Leite cond. Δ 395gr", "LEITE CONDENSADO DELTA 395G"),
    ("Creme de leite camponesa TP 200gr", "CREME DE LEITE CAMPONESA TP 200G"), ("Mac. lasanha Direto ao forno St Amália 500gr", "MAC LASANHA DIRETO AO FORNO SANTA AMALIA 500G"),
    ("Lentilha Kodilar 500gr.", "LENTILHA KODILAR 500G"), ("Açúcar Delta 5K", "ACUCAR CRISTAL DELTA 5KG"), ("Marg Qualy 500gr", "MARGARINA QUALY 500G C/SAL"), ("Campari 998ml", "CAMPARI 998ML"),
    ("Milho vd predilecta sachê 170gr", "MILHO VD PREDILECTA SACHE 170G"), ("Biscoito passa tempo recheado", "BISCOITO PASSATEMPO RECHEADO 130G CHOC"), ("Leite pó Camponesa 400gr integral sc", "LEITE PO CAMPONESA 400G INTEGRAL SC"),
    ("Ração Titan 15K", "RACAO TITAN 15KG"), ("Arroz Patosul", "ARROZ PATOSUL 5KG"), ("Toddy 750gr", "TODDY 750G ORIGINAL"), ("Sabão pó Tixan 2.2Kg", "SABAO PO TIXAN 2,2KG PRIMAVERA")])
def test_the_notebook_finds_the_product(matcher, text, name):
    found = matcher.find(text)
    assert BY_NAME[name] == found.options[0].code, [hit.name for hit in found.options[:3]]
    assert found.chosen in ([], [BY_NAME[name]])  # sozinho, só o certo


def test_flavors_come_together_and_wait_for_the_person(matcher):
    found = matcher.find("Det. ypê")
    names = {CATALOG[code][1] for code in found.several}
    assert not found.chosen and names == {"DET YPE 500ML NEUTRO", "DET YPE 500ML COCO", "DET YPE 500ML MACA"}
    matcher.memory.learn("Det. ypê", found.several)
    again = Matcher(Link(), Memory(matcher.memory.path)).find("det ype")
    assert again.how == "lembrado" and set(again.chosen) == set(found.several)


def test_barcode_and_the_end_of_the_code(matcher):
    ean = CATALOG[BY_NAME["CAMPARI 998ML"]][0]
    assert matcher.find(ean).chosen == [BY_NAME["CAMPARI 998ML"]] and matcher.find("7899999999999").options == []
    assert matcher.find(f"Bala fini final cod {CATALOG[BY_NAME['BALA FINI 90G BANANA']][0][-4:]}").chosen == [BY_NAME["BALA FINI 90G BANANA"]]


def test_what_does_not_exist_is_not_guessed(matcher):
    assert not matcher.find("Paçoca Hem 750gr").chosen and not matcher.find("Geladinho Gulozitos").options
    assert not matcher.find("Maionese Hellmanns 1kg").chosen and not matcher.find("??").options


def test_sizes_are_the_same_in_any_writing():
    assert size_of("1lt") == size_of("1000 ML") and size_of("5K") == size_of("5000G") and size_of("2,5lt") == size_of("2.5L") and size_of("C/16") is None
    assert score("Coca 2,5lt", "COCA COLA 2,5L") > score("Coca 2,5lt", "COCA COLA 2L") + .2


# ---- Conferência -----------------------------------------------------------------
def line(name="ARROZ VASCONCELOS 5KG", promo="", club="", cost="20.00", retail="29.90", code="1", **more) -> Line:
    made = Line(name)
    made.fill([Variant(code, "789000000000" + code, name, retail, cost)])
    made.promo, made.club = promo, club
    for key, value in more.items():
        setattr(made, key, value)
    return made


@pytest.mark.parametrize(("promo", "club", "tone", "words"), [
    ("", "", "danger", "Falta o preço"), ("19,90", "", "danger", "Abaixo do custo"), ("20,90", "", "warning", "Margem baixa"), ("29,90", "", "danger", "Não é oferta"),
    ("25,90", "26,90", "danger", "Clube tem que ser menor"), ("25,90", "25,90", "danger", "Clube tem que ser menor"), ("abc", "", "danger", "Não entendi"), ("25,90", "19,00", "danger", "Abaixo do custo")])
def test_a_wrong_price_is_said_right_away(promo, club, tone, words):
    assert any(issue.tone == tone and words in issue.text for issue in check(line(promo=promo, club=club)))


def test_a_good_price_is_quiet_and_the_margin_shows():
    good = line(promo="25,00", club="24,00")
    assert check(good) == [] and good.margin == Decimal(4) / 24
    assert any("vírgula" in issue.text for issue in check(line(promo="2,59", cost="0.00")))
    assert [issue.tone for issue in check(line(promo="26,00", last_price="24.90"))] == ["info"]
    recent = line(promo="26,00", last_price="26.00", last_when=(date.today() - timedelta(days=5)).isoformat())
    assert any("há pouco" in issue.text for issue in check(recent))
    assert not any("custo" in issue.text.lower() and issue.tone == "danger" for issue in check(line(promo="25,00", cost="0")))


def test_flavors_use_the_highest_cost():
    made = Line("shampoo seda")
    made.fill([Variant("1", "", "SHAMPOO SEDA 325ML LISO", "14.90", "9"), Variant("2", "", "SHAMPOO SEDA 325ML CACHOS", "14.90", "11")])
    made.promo = "10,50"
    assert made.name == "SHAMPOO SEDA 325ML SABORES" and any("Abaixo do custo" in issue.text for issue in check(made))
    assert shared_name(["V BANANA PRATA"]) == "BANANA PRATA"


# ---- Planilha -----------------------------------------------------------------------
def promo(campaign="fds", start="2026-12-31", end="2027-01-01", *lines: Line) -> PromoList:
    return PromoList(campaign, start, end, lines=list(lines))


@pytest.mark.parametrize("campaign", [key for key in CAMPAIGNS if key != "clube"])
def test_the_sheet_goes_straight_to_the_posters(campaign, tmp_path):
    made = promo(campaign, "2026-12-31", "2027-01-01", line(promo="25,90", club="24,90", limit="3"), line("CERVEJA SKOL 350ML", "3,49", code="2", retail="4.29", cost="2.90"),
                 line("DETERGENTE YPE 500ML SABORES", "1,99", code="3", retail="2.79", cost="1.5"), line("V BANANA PRATA", "3,99", code="4", retail="5.89", cost="3"))
    made.lines[3].unit = "KG"
    path = write_sheet(made, tmp_path / file_name(made))
    result = PromotionWorkbookImporter().import_file(path)
    assert not result.errors and not result.left_out and len(result.products) == 4, result.errors
    rows = {product.code: product for product in result.products}
    assert (rows["7890000000001"].price, rows["7890000000001"].app_price, rows["7890000000001"].retail_price) == (Decimal("25.90"), Decimal("24.90"), Decimal("29.90"))
    assert rows["7890000000001"].cpf_limit == "3" and rows["7890000000004"].unit == "KG"
    assert {product.validity for product in result.products} == {"31/12/2026 A 01/01/2027"}
    assert not [text for text in result.warnings if "não" in text.lower()], result.warnings


def test_the_club_sheet_has_only_the_club_price(tmp_path):
    result = PromotionWorkbookImporter().import_file(write_sheet(promo("clube", "2026-12-31", "2026-12-31", line(club="24,90")), tmp_path / "clube.xlsx"))
    assert [(item.price, item.metadata["promotion_type"]) for item in result.products] == [(Decimal("24.90"), 3)]


def test_one_poster_for_two_promotions(tmp_path):
    first = promo("fds", "2026-12-31", "2027-01-01", line(promo="25,90"), line("CAMPARI 998ML", "49,90", code="2", retail="59.90", cost="40"))
    second = promo("fds", "2027-01-02", "2027-01-03", line(promo="25,90"))
    far = promo("fds", "2027-02-02", "2027-02-03", line(promo="25,90"))
    [(mine, other, theirs)] = twins(first, [first, second, far])
    assert other is second and same_price(mine, theirs)
    mine.until, theirs.covered = second.end, first.id
    path = write_sheet(first, tmp_path / file_name(first))
    result = PromotionWorkbookImporter().import_file(path)
    assert not result.errors and {item.name: item.validity for item in result.products} == {
        "ARROZ VASCONCELOS 5KG": "31/12/2026 A 03/01/2027", "CAMPARI 998ML": "31/12/2026 A 01/01/2027"}
    second.lines.append(line("CHUVA DE PRATA 660ML", "9,90", code="3", retail="14.9", cost="7"))
    result = PromotionWorkbookImporter().import_file(write_sheet(second, tmp_path / file_name(second)))
    assert [item.name for item in result.products] == ["CHUVA DE PRATA 660ML"]


def test_what_is_missing_stops_the_save(tmp_path):
    assert "datas" in problems(promo("fds", "", "", line(promo="25,90")))[0]
    assert any("Falta escolher" in text for text in problems(promo("fds", "2026-12-31", "2026-12-31", Line("Flocão"))))
    assert any("repetido" in text for text in problems(promo("fds", "2026-12-31", "2026-12-31", line(), line())))
    with pytest.raises(ValueError):
        write_sheet(promo("fds", "2026-12-31", "2026-12-30", line(promo="1")), tmp_path / "x.xlsx")


def test_lists_are_kept_and_can_be_repeated(tmp_path):
    shelf = ListShelf(tmp_path / "listas")
    made = promo("terca", "2026-12-29", "2026-12-29", line(promo="25,90", last_price="24.9", last_when="2026-12-01"))
    shelf.save(made)
    (tmp_path / "listas" / "quebrada.json").write_text("{", encoding="utf-8")
    [back] = shelf.all()
    assert back == made
    again = repeat(back)
    assert again.id != made.id and not again.start and again.lines[0].codes == {"1"} and not again.lines[0].promo and not again.lines[0].last_price


def test_the_price_form_fits_the_paper(tmp_path):
    from pypdf import PdfReader
    made = promo("fds", "2026-12-31", "2027-01-01", *(line(f"PRODUTO COM NOME BEM COMPRIDO PARA CABER NA FOLHA NUMERO {number}", code=str(number), last_price="24.90", last_when="2026-12-20") for number in range(1, 51)))
    path = price_form.make_pdf(made, tmp_path / "folha.pdf")
    pages = PdfReader(str(path)).pages
    assert len(pages) == -(-50 // price_form.PER_PAGE) and float(pages[0].mediabox.width) == pytest.approx(842, abs=2)


# ---- Fotos ----------------------------------------------------------------------------
def photo(tmp_path, code="7898929590664"):
    barcode = pytest.importorskip("barcode")
    pytest.importorskip("zxingcpp")
    from barcode.writer import ImageWriter
    path = barcode.get("ean13", code, writer=ImageWriter()).save(str(tmp_path / code))
    page = Image.new("RGB", (1600, 1200), "#dddddd")
    page.paste(Image.open(path).convert("RGB").rotate(6, expand=True, fillcolor="#dddddd"), (300, 200))
    page.save(tmp_path / "foto.jpg")
    return tmp_path / "foto.jpg"


def test_a_barcode_is_read_here_without_internet(tmp_path, monkeypatch):
    monkeypatch.setattr(photo_list, "_gemini", lambda *_args, **_kwargs: pytest.fail("não precisa de internet"))
    reading = read_photo(photo(tmp_path), "chave-qualquer-de-teste-123")
    assert reading.items == ["7898929590664"] and reading.by == "barras"


class Answer(io.BytesIO):
    pass


def gemini(rows, title="31 a 01/01"):
    text = json.dumps({"titulo": title, "itens": [{"texto": text, "riscado": crossed, "duvida": doubt} for text, crossed, doubt in rows]})
    return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()


def test_handwriting_goes_to_gemini_and_the_crossed_item_stays_out():
    sent = []

    def post(request, timeout):
        sent.append((request.full_url, request.headers, json.loads(request.data)))
        return Answer(gemini([("Café Vasconcelos", True, False), ("Rei Café", False, False), ("Paçoca HeM 750g", False, True)]))
    reading = photo_list._gemini(Image.new("RGB", (4000, 3000), "white"), "k" * 30, post=post)
    assert (reading.title, reading.items, reading.doubts, reading.crossed) == ("31 a 01/01", ["Rei Café", "Paçoca HeM 750g"], ["Paçoca HeM 750g"], ["Café Vasconcelos"])
    url, headers, _body = sent[0]
    assert url.startswith("https://generativelanguage.googleapis.com/") and "kkk" not in url and headers["X-goog-api-key"] == "k" * 30


@pytest.mark.parametrize(("code", "words"), [(400, "não respondeu"), (403, "chave"), (429, "limite gratuito"), (500, "não respondeu")])
def test_a_reader_failure_is_said_in_words(code, words):
    def post(request, timeout):
        raise HTTPError(request.full_url, code, "x", {}, io.BytesIO(b"{}"))
    with pytest.raises(ReaderError, match=words):
        photo_list._gemini(Image.new("RGB", (50, 50)), "k" * 30, post=post)


def test_the_reader_key_stays_in_this_computer(tmp_path):
    from srstudio.diagnostics import backup
    key = ReaderKey(tmp_path / "leitor.json")
    with pytest.raises(ValueError):
        key.save("curta")
    key.save(" " + "A" * 39 + " ")
    assert key.value == "A" * 39 and {"leitor.json", "clube.json"} <= backup.SECRET
    key.save("")
    assert key.value == "" and not key.path.exists()
    with pytest.raises(ReaderError):
        read_photo(b"isto nao e foto")
    assert datetime.now()


# ---- O caminho inteiro -------------------------------------------------------------------
class Store(Link):
    """O CISS de mentira, com preço, custo e histórico."""

    def __init__(self) -> None:
        super().__init__()
        self.cost, self.retail = Decimal(10), Decimal(20)

    def ready(self, now=None):
        return True

    def prices(self, codes):
        from srstudio.products.ciss import Item
        return {code: Item(code, CATALOG[code][1], self.retail, self.cost, True, "KG" in CATALOG[code][1].split()) for code in codes if code in CATALOG}

    def deals(self, code):
        from srstudio.products.ciss import Deal
        return [Deal(date(2026, 12, 31), date(2027, 1, 1), Decimal(1)), Deal(date(2026, 12, 11), date(2026, 12, 12), Decimal("17.90"))]


class Club:
    def __init__(self, ready=True):
        self._ready = ready

    def ready(self):
        return self._ready

    def last(self, code):
        from srstudio.products.club import ClubPrice
        return ClubPrice(datetime(2026, 12, 11, 7), Decimal(20), Decimal("16.90"))


def data(tmp_path, club=True):
    from srstudio.products.promo_data import PromoData
    return PromoData(Store(), Club(club), Memory(tmp_path / "lista-aprendida.json"))


def test_the_last_promotion_is_the_one_before_this_list(tmp_path):
    service = data(tmp_path)
    [(made, _found)] = service.find(["Campari 998ml"])
    problem = service.lasts([made], "2026-12-31")
    assert (made.last_price, made.last_when, made.last_club, made.last_club_when) == ("17.90", "2026-12-11", "16.90", "2026-12-11") and made.checked and not problem.ciss
    assert made.variants[0].ean == CATALOG[BY_NAME["CAMPARI 998ML"]][0]


def test_one_site_down_does_not_stop_the_other(tmp_path):
    from srstudio.products.ciss import CissError
    service = data(tmp_path)
    [(made, _found)] = service.find(["Campari 998ml"])

    def down(_code):
        raise CissError("fora do ar")
    service.club.last = down
    problem = service.lasts([made], "2026-12-31")
    assert made.last_price == "17.90" and problem.club == "fora do ar" and not made.checked


import os  # noqa: E402

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def _until(root, ready, seconds: float = 8) -> None:
    import time
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "a tela não terminou"
        root.update()
        time.sleep(.01)


@needs_screen
def test_from_the_notebook_to_the_posters(tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import builder_view
    asked, opened = [], []
    monkeypatch.setattr(builder_view, "documents", lambda: tmp_path / "Promoções")
    monkeypatch.setattr(builder_view.messagebox, "askyesno", lambda title, *_args, **_kwargs: asked.append(title) or True)
    monkeypatch.setattr(builder_view.messagebox, "showwarning", lambda *args, **_kwargs: pytest.fail(str(args)))
    root, desk = tk.Tk(), {}
    try:
        root.geometry("1200x760")
        view = builder_view.BuilderView(root, tmp_path, data(tmp_path), desk=desk, on_posters=opened.append)
        root.update()
        assert view.entry.winfo_ismapped() and not view.table.winfo_ismapped()
        view.vars["start"].set("31/12/2026")
        view.vars["end"].set("01/01/2027")
        view.text.insert("1.0", "Campari 998ml\nDet. ypê\n\nPaçoca Hem 750gr\nCampari 998ml")
        view.find()
        _until(root, lambda: not view.busy and view.made.lines and view.made.lines[0].checked)
        assert [item.ready for item in view.made.lines] == [True, False, False] and (view.made.start, view.made.end) == ("2026-12-31", "2027-01-01")
        view.tree.selection_set(view.made.lines[2].id)
        view.remove()
        view.tree.selection_set(view.made.lines[1].id)
        view.choose()
        window = next(child for child in view.winfo_children() if isinstance(child, builder_view.ChooseProducts))
        assert len(window.marked) == 3
        window._use()
        _until(root, lambda: not view.busy and view.made.lines[1].ready and view.made.lines[1].checked)
        assert view.made.lines[1].name == "DET YPE 500ML SABORES"
        view.start_prices()
        root.update()
        assert view._cell == (view.made.lines[0].id, "promo")
        for text in ("9,90", "", "15,9", "14,90"):
            view.cell_value.set(text)
            view._next_cell(1)
            root.update()
        assert view._cell is None and [(item.promo, item.club) for item in view.made.lines] == [("9,90", ""), ("15,90", "14,90")]
        assert "vermelho" in view.status.cget("text") and "Abaixo do custo" in view.issue.cget("text")
        view._edit(view.made.lines[0].id, "promo")
        view.cell_value.set("18,90")
        view._close_cell(keep=True)
        view.save()
        assert asked == ["Planilha salva"] and len(opened) == 1 and opened[0].is_file()
        products = PromotionWorkbookImporter().import_file(opened[0]).products
        assert {(item.name, item.price, item.app_price) for item in products} == {("CAMPARI 998ML", Decimal("18.90"), None), ("DET YPE 500ML SABORES", Decimal("15.90"), Decimal("14.90"))}
        view.destroy()
        again = builder_view.BuilderView(root, tmp_path, data(tmp_path), desk=desk)
        assert again.made is desk["list"] and again.table.winfo_manager()
        again.destroy()
        fresh = builder_view.BuilderView(root, tmp_path, data(tmp_path), desk={})
        assert not fresh.made.lines and len(fresh.shelf.all()) == 1  # a que já virou planilha não volta sozinha
    finally:
        root.destroy()


def test_the_dates_of_the_notebook():
    from srstudio.app.builder_view import read_day
    assert read_day("31/12/2026") == "2026-12-31" and read_day("") == "" and read_day("abc") == ""
