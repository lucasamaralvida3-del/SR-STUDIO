"""Beta 2.01: a planilha igual à da loja, uma caixa por parte, as cervejas da última promoção e salvar sem imprimir. Produtos e preços inventados."""
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook
from test_montador_200 import BY_NAME, CATALOG, Club, Store, _until, line, promo

from srstudio.importers.shelf import SheetShelf
from srstudio.posters import last_beers
from srstudio.posters.importers import PromotionWorkbookImporter
from srstudio.posters.promo_list import CAMPAIGNS, ListShelf, block_of, check, file_name, part_tag, parts_of, read_tag, repeat, write_sheet
from srstudio.posters.promo_sheet import LOOKS, entry_of, last_text
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
BEER = "CERVEJA AMSTEL 350ML LAGER SLEEK LT"


def beer(promo_price="3,58", club="", **more):
    return line(BEER, promo_price, club, cost="2.99", retail="3.96", code="7", limit="6CX", **more)


# ---- A planilha da loja ----------------------------------------------------------------
def table(path):
    page = load_workbook(path).worksheets[0]
    return page, [[cell.value for cell in row] for row in page.iter_rows()]


def test_monday_is_like_the_one_of_the_store(tmp_path):
    made = promo("segunda", "2026-12-28", "2026-12-29", line("ARROZ PATOSUL 5KG", "21,87", code="3", last_price="21.87", last_when="2026-12-18"), beer(club="3,48"),
                 line("DET LIMPOL 500ML", "2,73", code="2", last_club="2.46", last_club_when="2026-12-21"))
    page, rows = table(write_sheet(made, tmp_path / file_name(made)))
    assert [row[0] for row in rows if row[0] and str(row[0]).startswith("OFERTAS")] == [
        "OFERTAS DA LIMPEZA SANJU 28 A 29/12/2026", "OFERTAS DA ECONOMIA SANJU 28 A 29/12/2026", "OFERTAS DAS CERVEJAS SANJU 28 A 29/12/2026"]
    assert rows[1] == ["CODIGOS", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "KD/BZ/SD", "ULTIMO SISTEMA", "ULTIMO CLUBE"]
    assert rows[2][8:] == [None, "2,46 em 21/12"] and rows[5][8:] == ["21,87 em 18/12", None]
    assert rows[7][7] == "LIMITE" and rows[8][1] == "LATA" and rows[8][7] == "6CX"  # nas cervejas, a coluna é o limite
    assert page["A1"].fill.fgColor.rgb.endswith("000000") and page["D3"].font.color.rgb.endswith("FF0000")
    products = PromotionWorkbookImporter().import_file(tmp_path / file_name(made)).products
    assert [(item.price, item.app_price, item.cpf_limit) for item in products if item.original_name == BEER] == [(Decimal("3.58"), Decimal("3.48"), "6CX")]


def test_last_price_columns_do_not_hide_the_club_price(tmp_path):
    for campaign in CAMPAIGNS:
        made = promo(campaign, "2026-12-31", "2026-12-31", line(promo="" if campaign == "clube" else "25,90", club="24,90", last_price="24.9", last_when="2026-12-01", last_club="23.9", last_club_when="2026-12-02"))
        result = PromotionWorkbookImporter().import_file(write_sheet(made, tmp_path / f"{campaign}.xlsx"))
        [item] = result.products
        assert (item.price if campaign == "clube" else item.app_price) == Decimal("24.90") and not result.warnings, (campaign, result.warnings)
    assert set(LOOKS) == set(CAMPAIGNS)


def test_the_words_of_the_store():
    assert last_text("7.26", "2026-12-24") == "7,26 em 24/12" and last_text("", "") is None and last_text("7.26", "") == "7,26"
    assert entry_of(line()) == "CADA" and entry_of(beer()) == "LATA" and entry_of(line("CERVEJA HEINEKEN 330ML LN")) == "CADA" and entry_of(line("LEITE CONDENSADO 395G LATA")) == "CADA"


def test_a_list_without_price_can_be_saved(tmp_path):
    made = promo("terca", "2026-12-29", "2026-12-29", line("V BANANA PRATA", code="1368"))
    _page, rows = table(write_sheet(made, tmp_path / "x.xlsx"))
    assert rows[1] == ["CODIGOS", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO", "ULTIMO SISTEMA", "ULTIMO CLUBE"] and rows[2][4] is None


# ---- As partes -----------------------------------------------------------------------------
def test_the_chosen_part_wins_over_the_name():
    soap = line("SABONETE NIVEA 85G", code="5")
    made = promo("segunda", "2026-12-28", "2026-12-29", soap)
    assert block_of(made, soap) == "economia"
    soap.block = "limpeza"
    mark = made.mark
    assert block_of(made, soap) == "limpeza" and repeat(made).lines[0].block == "limpeza" and made.mark == mark
    made.campaign = "terca"
    assert block_of(made, soap) == "main"  # parte que esta promoção não tem
    assert parts_of("terca") == [] and [key for key, _label in parts_of("carnes")] == ["verduras", "carnes"]


def test_the_tag_of_the_notebook_photo_never_changes():
    assert part_tag("segunda", "cervejas") == "02" and part_tag("carnes", "carnes") == "51" and part_tag("clube", "") == "60"  # o celular já instalado usa estas letras
    for campaign in CAMPAIGNS:
        assert read_tag(part_tag(campaign, ""))[0] == campaign
        assert all(read_tag(part_tag(campaign, key)) == (campaign, key) for key, _label in parts_of(campaign))
    assert read_tag("") == read_tag("ff") == read_tag("xyz") == ("", "")


def test_beers_may_have_the_same_price_in_the_club():
    assert not [issue for issue in check(beer("3,58", "3,58")) if issue.tone == "danger"] and any("Clube" in issue.text for issue in check(beer("3,58", "3,68")))
    assert any("Clube tem que ser menor" in issue.text for issue in check(line(promo="25,90", club="25,90")))


# ---- As cervejas da última --------------------------------------------------------------------
def test_the_newest_promotion_with_beer_is_used(tmp_path):
    old, new, other = promo("segunda", "2026-12-21", "2026-12-22", beer("3,99")), promo("fds", "2026-12-25", "2026-12-27", beer(), line()), promo("quarta", "2026-12-30", "2026-12-30", line())
    found = last_beers.newest([old, new, other])
    assert found.where == "Fim de Semana, 25/12 a 27/12" and [(row.name, row.promo, row.limit, row.codes) for row in found.rows] == [(BEER, "3,58", "6CX", ("7",))]
    assert last_beers.newest([old, new], skip=new.id).day == date(2026, 12, 21)
    assert last_beers.newest([promo("fds", "2026-12-25", "2026-12-27", beer(""))]) is None  # sem preço não serve


def test_the_beers_can_come_from_a_kept_sheet(tmp_path):
    book = Workbook()
    page = book.active
    for row in (["OFERTAS DAS CERVEJAS 28 A 29/12/2026"], ["CODIGOS", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", None, "CLUBE", "KD/BZ/SD"],
                [7896045506934, "LATA", BEER, 2.99, 3.96, 3.58, None, 3.58, "6CX"], [None], ["OFERTAS SACN SANJU 28 A 29/12/2026"], ["CODIGOS", "ENTRADA", "PRODUTO", "PROMOÇÃO", "KD/BZ/SD"],
                [None, "LATA", "CERVEJA BRAHMA LATA 18X1 350ML", 3.39, "  10CX  "]):
        page.append(row)
    book.save(tmp_path / "segunda.xlsx")
    shelf = SheetShelf(tmp_path / "planilhas")
    shelf.keep(tmp_path / "segunda.xlsx", kind="promotion", titles=["OFERTAS DAS CERVEJAS"], validity="28 A 29/12/2026", products=2)
    found = last_beers.newest([promo("fds", "2026-12-25", "2026-12-27", beer("3,99"))], shelf)
    assert found.where == "planilha de 28/12 a 29/12" and [(row.ean, row.promo, row.club, row.limit) for row in found.rows] == [("7896045506934", "3,58", "3,58", "6CX")]  # Scantech, sem código, fica de fora
    assert last_beers.newest([promo("fds", "2026-12-30", "2026-12-30", beer("3,99"))], shelf).day == date(2026, 12, 30)


def service(tmp_path):
    return PromoData(Store(), Club(), Memory(tmp_path / "aprendida.json"))


def test_the_price_repeats_and_the_cost_is_the_one_of_today(tmp_path):
    code = BY_NAME["CAMPARI 998ML"]
    rows = (last_beers.Beer("CERVEJA UM", (code,), "", "3,58", "3,48", "6CX"), last_beers.Beer("CERVEJA DOIS", ("999999",), "", "2", "", ""), last_beers.Beer("CERVEJA TRÊS", (), CATALOG[code][0], "4.10", "", ""))
    lines, missing = service(tmp_path).again(last_beers.Beers("x", date(2026, 12, 25), rows))
    assert missing == ["CERVEJA DOIS"] and [(item.name, item.promo, item.club, item.limit, item.block, item.cost) for item in lines] == [
        ("CERVEJA UM", "3,58", "3,48", "6CX", "cervejas", Decimal(10)), ("CERVEJA TRÊS", "4,10", "", "", "cervejas", Decimal(10))]


# ---- A tela -------------------------------------------------------------------------------------
@pytest.fixture
def screen(tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import builder_view
    asked, answers = [], {}
    monkeypatch.setattr(builder_view, "documents", lambda: tmp_path / "Promoções")
    monkeypatch.setattr(builder_view, "open_file", lambda path: asked.append(("abriu", path.name)))
    monkeypatch.setattr(builder_view.messagebox, "askyesno", lambda title, *_args, **_kwargs: asked.append(title) or answers.get(title, True))
    monkeypatch.setattr(builder_view.messagebox, "askyesnocancel", lambda title, *_args, **_kwargs: asked.append(title) or answers.get(title))
    monkeypatch.setattr(builder_view.messagebox, "showwarning", lambda *args, **_kwargs: pytest.fail(str(args)))
    monkeypatch.setattr(builder_view.messagebox, "showerror", lambda *args, **_kwargs: pytest.fail(str(args)))
    root = tk.Tk()
    root.geometry("1200x760")

    def make(desk=None, **more):
        return builder_view.BuilderView(root, tmp_path, service(tmp_path), desk=desk if desk is not None else {}, **more)
    make.root, make.asked, make.answers = root, asked, answers
    yield make
    root.destroy()


@needs_screen
def test_each_box_is_a_part_of_the_sheet(screen, tmp_path):
    code = BY_NAME["CAMPARI 998ML"]
    ListShelf(tmp_path / "listas").save(before := promo("fds", "2026-12-25", "2026-12-27", line("CERVEJA CAMPARI LT", "18,90", "17,90", code=code, limit="6CX")))
    before.saved = "x.xlsx"
    ListShelf(tmp_path / "listas").save(before)
    opened = []
    view = screen(on_posters=opened.append)
    view.text.insert("1.0", "Toddy 370g")
    view.campaign.set("Segunda da Limpeza")
    view._head_changed()
    assert list(view.boxes) == ["limpeza", "economia", "cervejas"] and view.texts() == {"limpeza": "", "economia": "Toddy 370g", "cervejas": ""}  # o que estava escrito continua
    for key in ("start", "end"):
        view.vars[key].set("28/12/2026")
    view.boxes["limpeza"].insert("1.0", "Toddy 750g original")
    _until(screen.root, lambda: "1 cerveja de Fim de Semana, 25/12 a 27/12" in view.beer_note.cget("text"))
    view.use_last_beers()
    _until(screen.root, lambda: not view.busy and view.made.lines)
    assert "17,90" in view.made.lines[0].club and "1 já na lista" in view.box_counts["cervejas"].cget("text") and view.entry.winfo_manager()
    view.find()
    _until(screen.root, lambda: not view.busy and len(view.made.lines) == 3)
    assert {item.name: item.block for item in view.made.lines} == {"CERVEJA CAMPARI LT": "cervejas", "TODDY 750G ORIGINAL": "limpeza", "TODDY 370G": "economia"}
    rows = view.tree.get_children()
    assert [row for row in rows if row.startswith("parte-")] == ["parte-limpeza", "parte-economia", "parte-cervejas"] and view.tree.set("parte-limpeza", "name") == "LIMPEZA · 1"
    view.tree.selection_set("parte-limpeza")
    screen.root.update()
    view.remove()
    assert len(view.made.lines) == 3  # o título da parte não é um produto
    moved = next(item for item in view.made.lines if item.block == "limpeza")
    view.tree.selection_set(moved.id)
    view._fill_move()
    assert [view.move_menu.entrycget(index, "label") for index in range(view.move_menu.index("end") + 1)] == ["Economia", "Cervejas"]
    view.move("economia")
    assert "parte-limpeza" not in view.tree.get_children() and view.tree.selection() == (moved.id,)
    view.start_prices()
    assert view.made.lines[0].promo == "18,90" and view._cell[0] != view.made.lines[0].id  # começa no primeiro que falta, na ordem da tela


@needs_screen
def test_save_goes_to_the_computer_with_or_without_price(screen, tmp_path):
    opened = []
    view = screen(on_posters=opened.append)
    for key in ("start", "end"):
        view.vars[key].set("31/12/2026")
    view.text.insert("1.0", "Campari 998ml")
    view.find()
    _until(screen.root, lambda: not view.busy and view.made.lines and view.made.lines[0].checked)
    texts = [str(child.cget("text")) for child in view.save_button.master.winfo_children() if "text" in child.keys()]
    assert not [text for text in texts if "mprimir" in text or text == "PDF"]
    view.save()
    target = tmp_path / "Promoções" / file_name(view.made)
    assert screen.asked == ["Planilha salva", ("abriu", target.name)] and target.is_file() and not opened and view.made.draft and not view.made.saved
    assert screen({}).made.id == view.made.id  # sem preço, a lista volta sozinha
    view.made.lines[0].promo = "18,90"
    view.save()
    assert opened == [target] and view.made.saved == str(target)  # o arquivo ainda era o nosso: trocou sem perguntar
    assert PromotionWorkbookImporter().import_file(target).products[0].price == Decimal("18.90")
    target.write_bytes(target.read_bytes() + b"mexeram")
    screen.asked.clear()
    before = target.read_bytes()
    screen.answers["Esta planilha já existe"] = None
    view.save()
    assert screen.asked == ["Esta planilha já existe"] and target.read_bytes() == before
    screen.answers["Esta planilha já existe"] = False
    view.save()
    assert target.read_bytes() == before and opened[-1].name.endswith("(2).xlsx") and opened[-1].is_file()


@needs_screen
def test_the_phone_list_is_easy_to_find(screen, tmp_path):
    shelf = ListShelf(tmp_path / "listas")
    done = promo("quarta", "2026-12-30", "2026-12-30", line())
    done.saved = "x.xlsx"
    arrived = promo("fds", "2026-12-31", "2026-12-31", line())
    arrived.phone = "Ana mandou 1 produto para a lista Fim de Semana, 30/12 às 07:16."
    shelf.save(arrived)
    shelf.save(done)  # mudou depois, mas a que chegou é que abre
    view = screen()
    assert view.made.id == arrived.id and view.table.winfo_manager() and not next(made for made in shelf.all() if made.id == arrived.id).phone
    view.new()
    names = [child.cget("text") for child in view.recent.winfo_children()]
    assert names[0] == "Continuar:" and len(names) == 2 and "Fim de Semana · 31/12/2026 · 1 produto" in names[1]


@needs_screen
def test_what_was_typed_survives_another_tab(screen):
    desk: dict = {}
    view = screen(desk)
    view.boxes["cervejas"].insert("1.0", "Amstel lata")
    view.destroy()
    assert screen(desk).texts() == {"main": "", "cervejas": "Amstel lata"}


def test_the_central_says_a_list_arrived(tmp_path):
    from types import SimpleNamespace

    from srstudio.app.morning import Morning
    costs = SimpleNamespace(rows=lambda *_args, **_kwargs: [], updated_at=lambda *_args: "", all=lambda: [])
    shelf = ListShelf(tmp_path / "listas")
    made = promo("fds", "2026-12-31", "2026-12-31", line())
    shelf.save(made)
    app = SimpleNamespace(ciss=SimpleNamespace(address="", ready=lambda: True), costs=costs, data_dir=tmp_path, tv_site=SimpleNamespace(expired=lambda: []), project=SimpleNamespace(settings={}, products=[]))
    from srstudio.app import morning
    keep, morning.GreensBook = morning.GreensBook, lambda _path: SimpleNamespace(rows=lambda _book: [])
    try:
        assert Morning(app).items([]) == []
        made.phone = "Ana mandou 1 produto para a lista Fim de Semana, 30/12 às 07:16."
        shelf.save(made)
        [item] = Morning(app).items([])
    finally:
        morning.GreensBook = keep
    assert item.key == "phone_list" and item.title == "Chegou lista do celular" and item.action == "Abrir no Montador" and "Fim de Semana, 1 produto" in item.detail


def test_texts_that_push_each_other_come_to_rest(monkeypatch):
    """Na Central, três textos na mesma coluna se empurravam sem parar e a janela travava."""
    from types import SimpleNamespace

    from srstudio.app import fitting

    class Label:
        def __init__(self):
            self.widths, self.follow = [], None

        def configure(self, **given):
            if "wraplength" in given:
                self.widths.append(given["wraplength"])

        def bind(self, _event, follow, add=""):
            self.follow = follow
    clock = [10.0]
    monkeypatch.setattr(fitting, "monotonic", lambda: clock[0])
    label = Label()
    fitting.wrap(label)
    for width in (313, 287) * 20:
        label.follow(SimpleNamespace(width=width))
    assert label.widths == [309, 283]
    clock[0] += 5  # a pessoa aumentou a janela: aí sim o texto cresce
    label.follow(SimpleNamespace(width=420))
    assert label.widths[-1] == 416
