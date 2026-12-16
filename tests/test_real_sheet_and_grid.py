import json

import pytest
from openpyxl import Workbook

import srstudio.graphics2  # noqa: F401  (instala a importação de catálogo na sessão)
from srstudio.graphics2 import grid_flyers as grid
from srstudio.graphics2.catalog_identity import sheet_context, stabilize_product_ids
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import BindingRole, GraphicsDocument, GraphicsPage
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.product_bank import find_bank_photo, find_bank_photo_by_code
from srstudio.graphics2.product_image_library import store_product_image

# Estrutura da planilha real de 15/12/2026: título, "codigos" e aba de apoio.
ROWS = [
    (1287, "CADA", "ABACAXI", 9.64, 7.43), (40470, "KG", "ABÓBORA CABOTIÁ", 5.63, 3.99),
    (1309, "KG", "ALHO NACIONAL", 29.78, 22.74), (1317, "KG", "AMEIXA NACIONAL", 23.84, 12.86),
    (1351, "KG", "BANANA NANICA", 3.89, 2.87), (1368, "KG", "BANANA PRATA", 4.76, 3.58),
    (40497, "KG", "BATATA DOCE", 4.43, 2.87), (1392, "KG", "BATATA INGLESA", 7.69, 5.96),
    (40475, "KG", "CHUCHU", 4.53, 2.98), (1491, "CADA", "COCO VERDE", 4.89, 3.87),
    (1562, "KG", "LARANJA PERA", 3.29, 2.86), (1570, "KG", "LIMÃO", 4.87, 3.54),
    (1597, "KG", "MAÇÃ NACIONAL GALA", 8.84, 6.87), (1635, "KG", "MANGA", 6.87, 4.87),
    (1651, "KG", "MARACUJÁ", 8.66, 7.54), (1686, "KG", "MELÃO TRADICIONAL", 7.78, 5.43),
    (1694, "KG", "MEXERICA", 7.86, 5.88), (2332, "CADA", "MILHO VERDE ESPIGA", 1.39, 0.99),
    (1779, "KG", "PEPINO JAPONÊS", 4.87, 3.44), (40476, "KG", "PIMENTÃO VERDE", 8.76, 6.62),
    (534, "KG", "PITAYA", 18.63, 11.78), (1805, "KG", "TOMATE PERA", 17.83, 14.63),
    (4961, "CADA", "UVA VITÓRIA SEM SEMENTE BANDEJA 500G", 11.62, 9.86),
    (7897532501203, "CADA", "OVO CODORNA CARTELA 30X1", 7.99, 7.48),
]


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    for key in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path / "home"))
    monkeypatch.setenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", str(tmp_path / "bank"))


def _sheet(path, rows=ROWS, title="OFERTA TERÇA VERDE SANJU 15/12/2026", other=()):
    book = Workbook()
    main = book.active
    main.append([title])
    main.append(["codigos", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO"])
    for row in rows:
        main.append(list(row))
    if other:
        extra = book.create_sheet("COMO VEIO")
        extra.append(["ESCRITO NA LISTA", "CÓDIGO", "PRODUTO NA CISS"])
        for row in other:
            extra.append(list(row))
    book.save(path)
    return path


def _session():
    document = GraphicsDocument()
    if not document.pages:
        document.add_page(GraphicsPage())
    return GraphicsSession(document)


def _photo(tmp_path, name="foto.png", color="red"):
    from PIL import Image
    path = tmp_path / name
    Image.new("RGBA", (300, 200), color).save(path)
    return str(path)


def test_title_gives_date_city_and_column_codes(tmp_path):
    session = _session()
    result = session.import_product_catalog(str(_sheet(tmp_path / "planilha.xlsx")))
    products = session.document.metadata["products"]
    assert [p["code"] for p in products][:2] == ["1287", "40470"]
    assert products[-1]["ean"] == "7897532501203"
    assert result["images_missing"] == 2  # só ameixa e pitaya não têm foto no banco
    preview = GraphicsCommandRouter(session).dispatch({"name": "preview_reference_promotion"}).payload
    assert (preview["date"], preview["city"]) == ("15/12/2026", "santa-juliana")


def test_next_sheet_does_not_inherit_date_or_city(tmp_path):
    session = _session()
    session.import_product_catalog(str(_sheet(tmp_path / "a.xlsx")))
    session.import_product_catalog(str(_sheet(tmp_path / "b.xlsx", title="OFERTAS")))
    preview = GraphicsCommandRouter(session).dispatch({"name": "preview_reference_promotion"}).payload
    assert (preview["date"], preview["city"]) == ("", "nova-ponte")


@pytest.mark.parametrize("title, filename, expected", [
    ("OFERTA TERÇA VERDE SANJU 15/12/2026", "", ("15/12/2026", "", "santa-juliana")),
    ("OFERTAS NOVA PONTE 16 A 18/12/2026", "", ("", "16 A 18/12/2026", "nova-ponte")),
    ("", "OFERTA_TERÇA_VERDE_SANJU_15-12-2026.xlsx", ("15/12/2026", "", "santa-juliana")),
    ("OFERTAS SANJU E NOVA PONTE", "", ("", "", "")),
    ("PRODUTOS", "lista.xlsx", ("", "", "")),
])
def test_sheet_context(title, filename, expected):
    context = sheet_context(title, filename)
    assert (context["date"], context["period"], context["city"]) == expected


def test_chosen_photo_survives_new_spreadsheet(tmp_path):
    session = _session()
    session.import_product_catalog(str(_sheet(tmp_path / "a.xlsx")))
    plum = next(p for p in session.document.metadata["products"] if p["original_name"] == "AMEIXA NACIONAL")
    entry = store_product_image(plum["id"], plum["original_name"], _photo(tmp_path))
    later = _session()  # outra semana, outro encarte
    later.import_product_catalog(str(_sheet(tmp_path / "b.xlsx")))
    again = next(p for p in later.document.metadata["products"] if p["original_name"] == "AMEIXA NACIONAL")
    assert again["id"] == plum["id"] == "1317" and again["image_path"] == entry["image_path"]
    # Mesmo produto vindo com outro código também reaproveita a foto.
    moved = _session()
    moved.import_product_catalog(str(_sheet(tmp_path / "c.xlsx", rows=[(99, "KG", "AMEIXA NACIONAL", 9, 8)])))
    assert moved.document.metadata["products"][0]["image_path"] == entry["image_path"]


def test_other_sheet_names_help_to_find_photo(tmp_path):
    session = _session()
    rows = [(777, "KG", "AB. CAMBUTIA", 5, 4)]
    session.import_product_catalog(str(_sheet(tmp_path / "a.xlsx", rows, other=[("AB", 777, "V ABOBORA CABOTIA")])))
    product = session.document.metadata["products"][0]
    assert product["image_linked_by"] == "sr_bank_other_name" and product["image_bank_name"] == "ABOBORA CABOTIA"


def test_store_code_needs_compatible_name():
    assert find_bank_photo("ALHO NACIONAL") is None
    assert find_bank_photo_by_code("1309", ["ALHO NACIONAL"])["name"] == "ALHO GRANEL"
    assert find_bank_photo_by_code("1309", ["SABAO EM PO"]) is None
    assert find_bank_photo_by_code("4961", ["UVA VITORIA BANDEJA 1KG"]) is None


def test_ids_are_unique_even_with_repeated_codes():
    products = [{"code": "1", "original_name": "A"}, {"code": "1", "original_name": "B"}, {"original_name": "C"},
                {"code": "1", "original_name": "B", "id": "x"}]
    stabilize_product_ids(products)
    assert len({p["id"] for p in products}) == 4 and products[0]["id"] == "1"


def test_grid_reproduces_reference_pages(tmp_path):
    """Mesma divisão do encarte enviado: 8 + 8 + 5 e três ofertas em destaque."""
    session = _session()
    session.import_product_catalog(str(_sheet(tmp_path / "a.xlsx")))
    photo = _photo(tmp_path)
    for product in session.document.metadata["products"]:
        if not product.get("image_path"):
            product["image_path"] = product["image"] = photo
    router = GraphicsCommandRouter(session)
    preview = router.dispatch({"name": "preview_reference_promotion"}).payload
    names = {p["id"]: p["original_name"] for p in session.document.metadata["products"]}
    pages = preview["grid_pages"]["highlight"]
    assert preview["model"] == "grade" and [p["count"] for p in pages] == [8, 8, 5, 1, 1, 1]
    assert {names[p["product_ids"][0]] for p in pages[3:]} == {"MILHO VERDE ESPIGA", "PITAYA", "AMEIXA NACIONAL"}
    assert [names[p["product_ids"][0]] for p in pages[:3]] == ["ABACAXI", "COCO VERDE", "PEPINO JAPONÊS"]
    before = json.dumps(session.document.to_dict(), sort_keys=True)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": "terca-verde", "model": "grade",
                              "auto_highlight": True, "city": preview["city"], "date": ""})
    assert result.ok and len(session.document.pages) == 6, result.message
    text = " ".join(n.text for n in session.document.pages[0].nodes.values() if n.visible)
    assert "CADA" in text and "SANTA JULIANA" in text and "15/12/2026" in text
    session.undo()
    assert json.dumps({**session.document.to_dict()}, sort_keys=True).count("ABACAXI") == before.count("ABACAXI")
    assert len(session.document.pages) == 1


@pytest.mark.parametrize("total", range(1, 60))
def test_grid_pages_place_everything_once(total):
    sizes = grid.grid_page_sizes(total)
    assert sum(sizes) == total and max(sizes) <= 8
    assert total <= 8 or min(sizes) >= 4


@pytest.mark.parametrize("count", range(1, 9))
def test_grid_texts_and_prices_stay_inside_their_slot(count):
    from srstudio.graphics2.reference_flyers import apply_reference_art, bind_reference_product
    session = _session()
    apply_reference_art(session, "quinta-file", city="nova-ponte", date="16/12/2026", multi=True)
    slots = grid.build_grid_slots(session, count, "quinta-file")
    assert len(slots) == count
    for index, slot in enumerate(slots):
        assert bind_reference_product(session, slot.id, {
            "id": str(index), "name": "FRANGO EMPANADO PERDIGÃO BIG CHICKEN QUEIJO 1KG", "unit": "UN",
            "price": 134.59, "club_price": 129.9, "cpf_limit": 6})
        page = session.page
        root = page.node(slot.metadata["root_node_id"]).rect
        texts = [n for n in page.nodes.values() if n.parent_id == slot.metadata["root_node_id"]
                 and n.kind.value == "text" and n.visible and n.text]
        for node in texts:
            assert root.x - 14 <= node.rect.center_x <= root.right + 14, (count, node.name)
            assert 0 <= node.rect.center_y <= 1300, (count, node.name)
        shown = " ".join(n.text for n in texts).replace("\n", " ")
        assert "129" in shown and "NA PROMOÇÃO R$ 134 ,59 CADA" in shown and "LIMITE 6 UN POR CPF" in shown
        assert page.node(slot.node_by_role[BindingRole.UNIT.value]).text == "CADA"
