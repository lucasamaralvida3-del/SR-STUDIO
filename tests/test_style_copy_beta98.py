"""Copiar o estilo de um encarte pela foto: ler, salvar, usar e apagar."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_talk_beta97 import _flyer

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import style_copy
from srstudio.graphics2.layout_library import layout_catalog
from srstudio.graphics2.reference_flyers import PAGE_H, PAGE_W, _assets_root
from srstudio.graphics2.style_reader import read_style
from graphics_sources import host_source

RED, YELLOW, INK = "#E30613", "#FFE100", "#B00018"


def _font(name: str, size: float):
    return ImageFont.truetype(str(_assets_root() / "fonts" / name), int(size))


def _price(pen, x: float, y: float, h: float, fill, ink: str, whole: str, radius: float, spot: str) -> None:
    big, small, tiny = (_font("ArchivoBlack-Regular.ttf", h * k) for k in (.95, .42, .28))
    w = pen.textlength("R$", tiny) + pen.textlength(whole, big) + pen.textlength(",98", small) + h * .5
    x = {"left": x, "right": x - w, "center": x - w / 2}[spot]
    if fill:
        pen.rounded_rectangle((x, y, x + w, y + h), radius, fill=fill)
    at = x + h * .2
    pen.text((at, y + h * .52), "R$", font=tiny, fill=ink)
    at += pen.textlength("R$", tiny) + h * .05
    pen.text((at, y + h / 2), whole, font=big, fill=ink, anchor="lm")
    at += pen.textlength(whole, big) + h * .02
    pen.text((at, y + h * .10), ",98", font=small, fill=ink)
    pen.text((at + h * .1, y + h * .62), "un", font=tiny, fill=ink)


def flyer_photo(path: Path, columns: int = 3, rows: int = 3, *, size=(1080, 1350), background=RED, card="white", fill=YELLOW, ink=INK,
                spot="right", pill=False) -> Path:
    """Encarte inventado, no jeito dos que circulam no WhatsApp."""
    image = Image.new("RGB", size, background)
    pen = ImageDraw.Draw(image)
    width, height = size
    top = height * .24
    pen.text((width / 2, top * .45), "SUPER OFERTAS", font=_font("ArchivoBlack-Regular.ttf", width * .09), fill="white", anchor="mm")
    wide, tall = (width - 30 - 15 * (columns - 1)) / columns, (height - top - 90 - 15 * (rows - 1)) / rows
    for row in range(rows):
        for column in range(columns):
            x, y = 15 + column * (wide + 15), top + row * (tall + 15)
            if card:
                pen.rounded_rectangle((x, y, x + wide, y + tall), 24, fill=card)
            pen.text((x + wide / 2, y + tall * .09), "ARROZ TIPO 1 5KG", font=_font("RobotoCondensed-Regular.ttf", tall * .085),
                     fill="#222222" if card else "white", anchor="mm")
            pen.ellipse((x + wide * .3, y + tall * .2, x + wide * .7, y + tall * .62), fill=("#3B7A2A", "#8A4B2A", "#2A5C8A")[(row + column) % 3])
            h = min(tall * .27, wide * .27)
            _price(pen, {"left": x + 8, "right": x + wide - 8, "center": x + wide / 2}[spot], y + tall - h - 8, h, fill, ink,
                   ("24", "9", "17")[(row * 2 + column) % 3], h / 2 if pill else h * .18, spot)
    image.save(path, quality=88)
    return path


@pytest.fixture(autouse=True)
def _fresh_lists(isolated_home):  # noqa: F811
    memory.refresh_memory()
    yield
    memory.refresh_memory()


def _near(color: str, wanted: str, reach: int = 34) -> bool:
    a, b = (tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for v in (color, wanted))
    return max(abs(x - y) for x, y in zip(a, b)) <= reach


def test_reads_places_colors_and_price_from_the_photo(tmp_path) -> None:
    found = read_style(flyer_photo(tmp_path / "a.jpg"))
    assert found["found"] and len(found["cells"]) == 9
    assert _near(found["colors"]["background"], RED) and _near(found["colors"]["price"], YELLOW) and _near(found["colors"]["price_text"], INK)
    assert _near(found["colors"]["card"], "#FFFFFF")
    assert found["price"]["spot"] == "right" and found["price"]["shape"] in {"round", "box"}
    first, second, last = found["cells"][0], found["cells"][1], found["cells"][8]
    assert first[0] < second[0] < last[0] + .01 and first[1] < last[1]
    for x, y, w, h in found["cells"]:
        assert .28 < w < .34 and .18 < h < .26


@pytest.mark.parametrize("columns, rows, changes, shape, spot", (
    (2, 3, {"size": (1000, 1500), "background": "#003DA5", "fill": "#E30613", "ink": "#FFFFFF", "spot": "center", "pill": True}, "pill", "center"),
    (3, 2, {"background": "#1B1464", "card": "", "fill": "#F7931E", "ink": "#1B1464"}, "round", "right"),
    (3, 4, {"size": (1080, 1440), "background": "#FFFFFF", "card": "", "fill": None, "ink": "#D0021B", "spot": "center"}, "none", "center"),
    (2, 4, {"size": (720, 1280), "background": "#F2F2F2", "fill": "#7B1FA2", "ink": "#FFEB3B", "spot": "left", "pill": True}, "pill", "left"),
))
def test_other_kinds_of_flyer(tmp_path, columns: int, rows: int, changes: dict, shape: str, spot: str) -> None:
    found = read_style(flyer_photo(tmp_path / "b.jpg", columns, rows, **changes))
    assert len(found["cells"]) == columns * rows, found["cells"]
    assert found["price"]["spot"] == spot
    assert found["price"]["shape"] == shape or {found["price"]["shape"], shape} == {"round", "box"}


def test_photo_without_prices_still_gives_a_start(tmp_path) -> None:
    Image.new("RGB", (800, 1000), "#20508A").save(tmp_path / "liso.png")
    found = read_style(tmp_path / "liso.png")
    assert not found["found"] and len(found["cells"]) == 6
    (tmp_path / "x.jpg").write_text("não é imagem", encoding="utf-8")
    for bad in (tmp_path / "x.jpg", tmp_path / "nada.png"):
        with pytest.raises(ValueError, match="Não consegui abrir"):
            read_style(bad)
    Image.new("RGB", (3000, 400)).save(tmp_path / "faixa.png")
    with pytest.raises(ValueError, match="Recorte"):
        read_style(tmp_path / "faixa.png")


def _style(tmp_path, name="Super Sexta", **extra) -> dict:
    return {**read_style(flyer_photo(tmp_path / "a.jpg")), "name": name, "title": "", "seal": "", "name_place": "top", **extra}


def test_saved_style_becomes_a_campaign_everywhere(tmp_path) -> None:
    router = _flyer(tmp_path, left_out=())
    session = router.session
    before = {s.product_id for s in session.page.slots.values()}
    saved = router.dispatch({"name": "save_style", "style": _style(tmp_path), "use": True})
    assert saved.ok and saved.changed, saved.message
    style_id = saved.payload["id"]
    assert session.page.metadata["campaign_id"] == style_id
    assert {s.product_id for p in session.document.pages for s in p.slots.values() if s.product_id} == before
    assert next(iter(memory.learned_campaigns())) == style_id  # os da pessoa vêm primeiro
    assert any(row["group"] == "Super Sexta" for row in layout_catalog())
    preview = router.dispatch({"name": "preview_reference_promotion"}).payload
    assert any(row == {"id": style_id, "label": "Super Sexta"} for row in preview["campaigns"])
    assert preview["previews"][style_id].endswith("thumb.webp")
    assert router.dispatch({"name": "undo"}).ok
    assert session.page.metadata["campaign_id"] == "quinta-file"
    # A frase também entende o nome novo.
    assert router.dispatch({"name": "talk", "text": "muda o fundo para super sexta"}).ok
    assert session.page.metadata["campaign_id"] == style_id


def test_automatic_flyer_prefers_the_layout_of_the_photo(tmp_path) -> None:
    style_id = style_copy.save_style(_style(tmp_path))
    codes = [str(i) for i in range(18)]
    plan = memory.plan_learned_pages(style_id, codes)
    assert [page["count"] for page in plan] == [9, 9] and {page["layout"] for page in plan} == {f"{style_id}-9"}
    for total in range(1, 40):
        pages = memory.plan_learned_pages(style_id, [str(i) for i in range(total)])
        assert [c for page in pages for c in page["product_ids"]] == [str(i) for i in range(total)]
    assert max(page["count"] for page in memory.plan_learned_pages(style_id, [str(i) for i in range(39)])) <= 12


@pytest.mark.parametrize("shape", ("box", "round", "pill", "circle", "none"))
@pytest.mark.parametrize("place", ("top", "bottom"))
def test_nothing_leaves_the_offer(tmp_path, shape: str, place: str) -> None:
    clean = style_copy._clean({**_style(tmp_path), "name_place": place, "price": {"shape": shape, "spot": "right", "width": .6, "height": .3}})
    for count in range(1, 13):
        for cell in style_copy.even_cells(count, 1.0) if count != 9 else style_copy.photo_cells(clean):
            assert cell.x >= 0 and cell.right <= PAGE_W and cell.y >= 440 and cell.bottom <= 1286
            spec = style_copy.offer_spec(cell, clean)
            for key in ("name", "currency", "integer", "cents", "unit"):
                box = memory._spec_rect(spec[key])
                assert box.x >= cell.x - 1 and box.right <= cell.right + 1 and box.y >= cell.y - 1 and box.bottom <= cell.bottom + 1, (key, count)
            x, y, w, h = spec["image"]
            assert w > 60 and h > 40 and x >= cell.x and y >= cell.y and x + w <= cell.right + 1 and y + h <= cell.bottom + 1
            if len(spec["plates"]) > 1:
                assert spec["plates"][-1]["rect"][0] >= cell.x - 1


def test_text_is_always_readable(tmp_path) -> None:
    clean = style_copy._clean({**_style(tmp_path), "colors": {"background": "#FFFFFF", "background2": "#EEEEEE", "price": "#FFFF66", "price_text": "#FFFFFF", "card": "#FFFFFF"}})
    spec = style_copy.offer_spec(style_copy.even_cells(4, 1.0)[0], clean)
    assert spec["integer"]["color"] != "#FFFFFF" and spec["name"]["color"] != "#FFFF66"
    assert all(text["color"] == "#1A1A1A" for text in style_copy._page_texts(clean))


def test_names_mistakes_and_delete(tmp_path) -> None:
    router = _flyer(tmp_path, left_out=())
    for change, message in (({"name": " "}, "nome"), ({"name": "quinta filé"}, "Já existe"), ({"cells": []}, "pelo menos uma"),
                            ({"cells": [[0, 0, .1, .1]] * 18}, "no máximo"), ({"colors": {"background": "azul"}}, "Cor inválida")):
        result = json.loads(router.dispatch_json(json.dumps({"name": "save_style", "style": {**_style(tmp_path), **change}})))
        assert not result["ok"] and message in result["message"], result
    assert not style_copy.user_styles()
    style_id = router.dispatch({"name": "save_style", "style": _style(tmp_path), "use": True}).payload["id"]
    background = memory.user_styles_root() / style_id / f"{style_id}.webp"
    assert [row["id"] for row in style_copy.user_styles()] == [style_id]
    assert router.dispatch({"name": "delete_style", "id": style_id}).ok
    assert not style_copy.user_styles() and background.is_file()
    page = router.session.page
    assert Path(router.session.document.assets[page.node(page.metadata["campaign_background_node"]).asset_id].source) == background.resolve()
    assert router.dispatch({"name": "layout_options"}).ok  # encarte feito com o estilo apagado continua editável
    for other in ("quinta-file", "quinta-do-file", "", "../x"):
        assert not json.loads(router.dispatch_json(json.dumps({"name": "delete_style", "id": other})))["ok"]


def test_broken_style_file_does_not_hide_the_campaigns(tmp_path) -> None:
    style_id = style_copy.save_style(_style(tmp_path))
    broken = memory.user_styles_root() / "estilo-quebrado"
    broken.mkdir()
    (broken / "style.json").write_text("{", encoding="utf-8")
    (memory.user_styles_root() / style_id / f"{style_id}.webp").unlink()
    memory.refresh_memory()
    assert style_id not in memory.learned_campaigns() and "quinta-do-file" in memory.learned_campaigns()


def test_preview_and_photo_for_the_screen(tmp_path) -> None:
    found = style_copy.read_photo(flyer_photo(tmp_path / "foto do zap.jpg"))
    assert found["photo"].startswith("file:")
    shown = style_copy.preview({**found, "name": ""})
    assert shown["count"] == 9 and shown["background"].startswith("file:")
    with Image.open(Path(shown["background"].removeprefix("file://").lstrip("/") if ":" in shown["background"][8:12] else shown["background"][7:])) as image:
        assert image.size == (round(PAGE_W / 2), round(PAGE_H / 2))


def test_scene_is_cleared_before_the_screen_is_told() -> None:
    """O QML reage ao sinal antes das funções Python: limpar depois mostrava a cena antiga na primeira mudança."""
    from srstudio.graphics2 import qt_host
    source = host_source()
    assert source.count("self.sceneChanged.emit()") == 1 and "sceneChanged.connect" not in source
    publish = source[source.index("def _publish_scene"):]
    assert publish.index("self._scene_json_cache = None") < publish.index("self.sceneChanged.emit()")
