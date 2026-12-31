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
def test_a_sheet_used_in_the_flyer_still_gives_the_beers(tmp_path):
    sheets, path = SheetShelf(tmp_path / "planilhas"), saved(tmp_path, line("CERVEJA SKOL 350ML", "3,49", "2,99", "2.00", "4.29"), first=TODAY, last=TODAY)
    for kind in ("promotion", "flyer"):  # Promoções e depois o Estúdio
        sheets.keep(path, kind=kind, titles=["OFERTA"], validity=day(TODAY), products=1)
    assert last_beers.newest([], sheets) is not None
