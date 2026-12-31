"""Beta 2.13: categoria pelo nome, foto do banco de imagens e limite em caixas virando unidades."""
from __future__ import annotations

import os
import tkinter as tk

import pytest
from clube_de_mentira import picture
from openpyxl import Workbook
from test_mandar_clube_212 import ALFAZEMA, COKE, Bank, listed, shop  # noqa: F401 - ``shop`` é a loja de mentira

from srstudio.products.club_list import Item, from_sheet, pack_of, parse, set_limit
from srstudio.products.club_photos import PhotoBank
from srstudio.products.club_send import CAROUSELS
from srstudio.products.club_shelf import shelf_of

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
BEER = ("7891000000999", "CERVEJA SKOL LATA 350ML", 3.99, 2.5)


# ---- Categoria -----------------------------------------------------------------------
@pytest.mark.parametrize(("name", "shelf"), [
    ("AMACIANTE DOWNY 1L SABORES", "Limpeza"), ("SAB LUX BOT ROSA 85G", "Higiene"), ("SAB PO TIXAN 1KG", "Limpeza"), ("CERVEJA AMSTEL LATA 12X1 350ML", "Bebidas Alcoólicas"), ("SKOL LATA 350ML", "Bebidas Alcoólicas"),
    ("GUARANA ANTARCTICA 2L", "Bebidas"), ("COCA COLA 2L", "Bebidas"), ("V BANANA PRATA", "Hortifruti"), ("PICANHA KG", "Açougue"), ("MUSSARELA KG", "Frios"), ("PIZZA SADIA 460G", "Ilha de Congelados"),
    ("FRALDA PAMPERS XG", "Baby / Infantil"), ("RACAO QUATREE 15KG", "Ração"), ("ARROZ PATOSUL 5KG", "Mercearia"), ("CARVAO 5KG", "Churrasco"), ("PAO FRANCES", "Padaria"), ("DES REXONA AEROSOL", "Higiene"), ("", "Promoções")])
def test_the_name_says_the_shelf(name, shelf):
    assert shelf_of(name) == shelf and shelf in CAROUSELS


def test_the_shelf_of_the_club_wins_only_when_it_says_what_the_product_is(shop):  # noqa: F811
    shop.app.add(77, name="DOWNY", codes=ALFAZEMA, carousel="3882")  # "Promoções" não diz o que é
    assert listed(shop, f"{ALFAZEMA} 24,90").items[0].carousel == "Limpeza"
    shop.app.add(78, name="DOWNY", codes=ALFAZEMA, carousel="3973")
    assert listed(shop, f"{ALFAZEMA} 24,90").items[0].carousel == "Utilidades"


def test_the_shelf_the_person_chose_is_remembered(shop):  # noqa: F811
    made = listed(shop, f"{COKE} 8,99")
    assert made.items[0].carousel == "Bebidas"
    made.items[0].carousel, made.items[0].shelved = "Especial", True
    made.send()
    assert shop.app.records[300000]["carousel"] == "3884" and listed(shop, f"{COKE} 7,99").items[0].carousel == "Especial"


# ---- Limite --------------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "limit", "boxes"), [("6 UN", "6", 0), ("10CX", "", 10), ("3 caixas", "", 3), ("2 FD", "", 2), (6, "6", 0), ("", "", 0), (None, "", 0), ("5 KG", "5", 0)])
def test_boxes_are_never_taken_for_units(text, limit, boxes):
    item = Item("x")
    set_limit(item, text)
    assert (item.limit, item.boxes) == (limit, boxes)


def test_how_many_come_in_the_box():
    assert [pack_of(name) for name in ("CERVEJA AMSTEL LATA 12X1 350ML", "SKOL C/18 350ML", "SKOL LATA 350ML", "LEITE COM 3L", "ABS COM 8 UN")] == [12, 18, 0, 0, 8]
    assert (parse("Skol 12X1 350ml 2,99 limite 6 cx")[0][0].boxes, parse("Skol 2,99 limite 6")[0][0].limit) == (6, "6")


def beer(shop, line: str):  # noqa: F811
    shop.store["900"] = BEER
    shop.units.add("900")
    made = listed(shop, line)
    return made, made.items[0]


def test_the_box_of_the_name_gives_the_units(shop):  # noqa: F811
    shop.app.add(77, name="CERVEJA SKOL LATA 12X1 350ML", codes=BEER[0], limit="72")
    made, item = beer(shop, f"{BEER[0]} 2,99 limite 6 cx")
    assert (item.limit, item.limit_note, made.missing(item)) == ("72", "", "")
    made, item = beer(shop, f"{BEER[0]} 2,99 limite 10 cx")  # a planilha de agora diz outra coisa
    assert item.limit == "120" and "10 CX de 12 são 120 unidades. No Clube antigo era 72" in made.warnings(item)[0]


def test_without_the_box_size_the_old_limit_is_used_and_said(shop):  # noqa: F811
    shop.app.add(76, name="SKOL LATA", codes=BEER[0], limit="0")
    shop.app.add(75, name="SKOL LATA", codes=BEER[0], limit="90")
    made, item = beer(shop, f"{BEER[0]} 2,99 limite 5 cx")
    assert item.limit == "90" and "igual ao do Clube antigo (a planilha diz 5 CX)" in made.warnings(item)[0]
    made.send()
    assert shop.app.records[300000]["limit"] == "90"


def test_without_any_of_them_it_does_not_go(shop):  # noqa: F811
    made, item = beer(shop, f"{BEER[0]} 2,99 limite 5 cx")
    assert "em caixas (5 CX)" in made.missing(item) and made.waiting() == []
    item.limit = "60"
    assert made.waiting() == [item]


def test_the_loose_box_of_the_monday_sheet(tmp_path):
    book = Workbook()
    for row in (["OFERTAS DAS CERVEJAS SANJU 11/01/2027"], ["CÓDIGO", "ENTRADA", "PRODUTOS", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE", "KD"],
                [int(BEER[0]), "CADA", "SKOL LATA 12X1", 2.5, 3.99, 3.19, 2.99, None, "6CX"], [int(COKE), "CADA", "COCA COLA 2L", 8, 11.99, 9.99, 8.99, "10 CX", None]):
        book.active.append(row)
    book.save(tmp_path / "x.xlsx")
    assert [(item.limit, item.boxes) for item in from_sheet(tmp_path / "x.xlsx")[0]] == [("", 6), ("", 10)]


# ---- Foto -------------------------------------------------------------------------------------
@pytest.fixture
def photos(monkeypatch, tmp_path):
    from srstudio.graphics2 import product_image_library
    monkeypatch.setattr(product_image_library, "library_root", lambda: tmp_path / "fotos")
    return PhotoBank()


def test_the_bank_gives_the_same_product_and_shows_the_alike(photos):
    assert photos.exact(["NOME QUE NÃO EXISTE", "AMACIANTE DOWNY 1L SABORES"]).sure
    assert photos.exact(["SABONETE LUX 85G ORQUIDEA NEGRA"]) is None
    alike = photos.like("SABONETE LUX 85G ORQUIDEA NEGRA")
    assert alike and alike[0].origin == "Parecida: SABONETE LUX 85G" and not any(photo.sure for photo in alike)
    assert photos.ranked("REFRIGERANTE COCA COLA 2L")[0].name == "REFRIGERANTE COCA COLA 2L" and photos.like("XYZW QUE NAO EXISTE") == []


def test_an_alike_photo_never_goes_alone(shop):  # noqa: F811
    made = listed(shop, "")
    made.bank, made.items = Bank(False, 3), parse(f"{COKE} 8,99")[0]
    made.resolve()
    made.look()
    (item,) = made.items
    assert len(item.photos) == 3 and item.photo is None and "escolha uma das parecidas" in made.missing(item) and made.waiting() == []
    item.photo = item.photos[1]
    assert made.waiting() == [item]


@needs_screen
def test_the_photo_window_searches_and_the_click_uses_it(photos, tmp_path, monkeypatch):
    from test_montador_200 import _until

    from srstudio.app import club_photo_view
    root = tk.Tk()
    try:
        used = []
        window = club_photo_view.PhotoChooser(root, photos, "AMACIANTE DOWNY 1L", used.append)
        _until(root, lambda: window.grid_part.winfo_children())
        window.grid_part.winfo_children()[0].winfo_children()[0].event_generate("<Button-1>")
        root.update()
        assert used[0].sure and "AMACIANTE DOWNY" in used[0].origin and not window.winfo_exists()
        window = club_photo_view.PhotoChooser(root, photos, "xyzw", used.append)
        _until(root, lambda: "Nenhuma foto" in window.note.cget("text"))
        monkeypatch.setattr(club_photo_view, "clipboard_picture", lambda: None)
        window.paste()
        assert "Copie uma foto" in window.note.cget("text") and len(used) == 1
        (tmp_path / "foto.png").write_bytes(picture())
        window.from_file(str(tmp_path / "foto.png"))
        assert used[1].origin == "Do computador"
    finally:
        root.destroy()
