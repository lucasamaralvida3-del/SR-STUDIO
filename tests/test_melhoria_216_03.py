"""A promoção do Montador chega igual em cada parte do programa (melhoria 216, agente 03)."""
from __future__ import annotations

import os
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_mandar_clube_212 import ALFAZEMA, BRISA, COKE, OTHER, Bank, root, shop  # noqa: F401
from test_montador_200 import _until, line
from test_montador_201 import screen, service  # noqa: F401

from srstudio.app import club_list_view
from srstudio.importers.shelf import SheetShelf
from srstudio.posters import last_beers
from srstudio.posters.promo_list import CAMPAIGNS, PromoList, Variant, write_sheet
from srstudio.products import club_list
from srstudio.products.club_list import from_sheet

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
TODAY = date.today()
FIRST, LAST, LONGER = TODAY + timedelta(days=5), TODAY + timedelta(days=6), TODAY + timedelta(days=8)


def day(value: date) -> str:
    return f"{value:%d/%m/%Y}"


def saved(folder: Path, *lines, campaign: str = "fds", first: date = FIRST, last: date = LAST) -> Path:
    made = PromoList(campaign, first.isoformat(), last.isoformat(), lines=list(lines))
    return write_sheet(made, folder / f"{campaign}-{first}.xlsx")


def coke(**more):
    return line("COCA COLA 2L", "9,99", "8,99", "8.00", "11.99", code="200", variants=[Variant("200", COKE, "REFRIGERANTE COCA COLA 2L", "11.99", "8.00")], **more)


# ---- Montador para o Clube ---------------------------------------------------------------
@pytest.mark.parametrize("campaign", CAMPAIGNS)
def test_the_product_that_is_valid_longer_keeps_its_date_in_the_club(campaign, tmp_path):
    items, days, _without = from_sheet(saved(tmp_path, line("ARROZ 5KG", "25,90", "24,90"), line("FEIJAO 1KG", "8,90", "7,90", code="2", until=LONGER.isoformat()), campaign=campaign))
    assert days == (FIRST, LAST)
    assert {item.typed: (item.start[:10], item.end[:10]) for item in items} == {"ARROZ 5KG": ("", ""), "FEIJAO 1KG": (day(FIRST), day(LONGER))}


@needs_screen
def test_a_second_sheet_keeps_its_own_date(root, shop, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(club_list, "PhotoBank", Bank)
    view = club_list_view.ClubListView(root, shop.data, shop.sender)
    view.open_sheet(str(saved(tmp_path, coke())))
    _until(root, lambda: "Nada foi para o Clube" in view.note.cget("text"))
    view.open_sheet(str(saved(tmp_path, line("DOWNY 1L", "26,90", "24,90", "19.00", "29.87", variants=[Variant("100", ALFAZEMA, "DOWNY", "29.87", "19")]), first=LONGER, last=LONGER)))
    _until(root, lambda: len(view.list.items) == 2 and not view.list.busy and all(item.found for item in view.list.items))
    assert [view.list.period(item)[1].date() for item in view.list.items] == [LAST, LONGER]
    _until(root, lambda: day(LONGER) in view.note.cget("text"))


def test_the_flavours_of_one_poster_go_together_even_without_a_price_chain(shop, tmp_path):  # noqa: F811
    shop.store["201"] = (OTHER, "REFRIGERANTE COCA COLA 2L ZERO", 11.99, 8)
    both = coke()
    both.variants.append(Variant("201", OTHER, "REFRIGERANTE COCA COLA 2L ZERO", "11.99", "8.00"))
    made = club_list.ClubList(shop.data, shop.sender, Bank())
    made.items = from_sheet(saved(tmp_path, both, line("DOWNY 1L", "26,90", "24,90", variants=[Variant("101", BRISA, "DOWNY", "29.87", "19")])))[0]
    made.resolve()
    codes = {item.typed: {row.code for row in item.codes} for item in made.items}
    assert codes["COCA COLA 2L"] == {COKE, OTHER} and OTHER not in codes["DOWNY 1L"] and len(codes["DOWNY 1L"]) == 3
    made.choose(made.items[0], shop.link.search("DOWNY")[0])  # trocou o produto: os sabores do outro não vão junto
    assert OTHER not in {row.code for row in made.items[0].codes}


# ---- Uma lista grande no Clube -------------------------------------------------------------
@needs_screen
def test_a_key_does_not_read_the_file_once_for_each_product(root, shop, monkeypatch):  # noqa: F811
    made = club_list.ClubList(shop.data, shop.sender, Bank())
    made.end_day = day(LAST)
    made.items = [club_list.Item(f"P{number}", name=f"PRODUTO {number}", code=str(number), codes=[club_list.Code(f"78900000{number:05d}")], found=SimpleNamespace(id="", running=()), normal="9,90", club="8,90") for number in range(60)]
    shop.sender.book.put(None, id="7", codes=["7890000000001"])
    view = club_list_view.ClubListView(root, shop.data, shop.sender, desk={"list": made})
    reads, whole = [], Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *args, **more: reads.append(self) or whole(self, *args, **more) if self == shop.sender.book.path else whole(self, *args, **more))
    root.update()  # escolhe a primeira linha
    view.vars["club"].set("8,80")
    assert view.list.items[0].club == "8,80" and len(reads) <= 1
    shop.sender.book.put(None, id="8", codes=["7890000000002"])  # o que acabou de ir aparece na hora
    assert [row["id"] for row in shop.sender.book.owners(["7890000000002"])] == ["8"]


# ---- Montador para os outros ------------------------------------------------------------------
@needs_screen
def test_a_price_changed_after_saving_does_not_go_out_old(screen, tmp_path):  # noqa: F811
    made, sent = PromoList("fds", FIRST.isoformat(), LAST.isoformat(), lines=[line(promo="25,90", club="24,90")]), []
    screen.answers["A lista mudou"] = True
    page = screen({"list": made}, on_studio=sent.append)
    page.save()
    page._send(page.on_studio)
    assert len(sent) == 1 and "A lista mudou" not in screen.asked
    made.lines[0].club = "23,90"
    page._send(page.on_studio)
    assert "A lista mudou" in screen.asked and len(sent) == 2 and from_sheet(sent[-1])[0][0].club == "23,90"
    page._send(page.on_studio)
    assert screen.asked.count("A lista mudou") == 1 and len(sent) == 3
    made.lines[0].club, screen.answers["A lista mudou"] = "22,90", None
    page._send(page.on_studio)
    assert len(sent) == 3  # cancelou


@needs_screen
def test_the_club_is_in_the_menu_of_the_montador_and_waits_for_a_busy_list(root, monkeypatch, tmp_path):  # noqa: F811
    from srstudio.app import workspace
    said, went = [], []
    monkeypatch.setattr(workspace.messagebox, "showinfo", lambda *args, **_more: said.append(args[0]))
    app = SimpleNamespace(navigate=went.append, _club_desk={"list": SimpleNamespace(busy="mandar")})
    open_sheet = next(kind.open_club_sheet for kind in vars(workspace).values() if hasattr(kind, "open_club_sheet"))
    open_sheet(app, tmp_path / "x.xlsx")
    assert said and not went and "sheet" not in app._club_desk
    app._club_desk["list"].busy = ""
    open_sheet(app, tmp_path / "x.xlsx")
    assert went == ["Clube SR"] and app._club_desk["sheet"].endswith("x.xlsx")


@needs_screen
def test_the_sheet_of_the_montador_opens_in_the_club_tab_and_nothing_is_sent(root, shop, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(club_list, "PhotoBank", Bank)
    desk = {"sheet": str(saved(tmp_path, coke()))}
    view = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    _until(root, lambda: view.list.items and not view.list.busy and all(item.found for item in view.list.items))
    assert [(item.codes[0].code, item.club) for item in view.list.items] == [(COKE, "8,99")] and view.list.end_day == day(LAST)
    assert not shop.app.writes() and "sheet" not in desk


def test_a_sheet_used_in_the_flyer_still_gives_the_beers(tmp_path):
    sheets, path = SheetShelf(tmp_path / "planilhas"), saved(tmp_path, line("CERVEJA SKOL 350ML", "3,49", "2,99", "2.00", "4.29"), first=TODAY, last=TODAY)
    for kind in ("promotion", "flyer"):  # Promoções e depois o Estúdio
        sheets.keep(path, kind=kind, titles=["OFERTA"], validity=day(TODAY), products=1)
    assert last_beers.newest([], sheets) is not None
