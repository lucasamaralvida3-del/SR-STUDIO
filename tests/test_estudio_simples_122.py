"""Beta 1.22: excluir páginas, Estúdio simples, validade sempre legível na TV e o carrinho de comercial."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_wall_beta99 import fake_drawing

from srstudio.graphics2 import ready_texts, tv_commercial, tv_motion, tv_plan, tv_seal, wall_export
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.campaign_change import campaign_gallery
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.tv_layouts import YELLOW, Kit
from srstudio.graphics2.tv_styles import STYLES

QML = Path(video.__file__).with_name("qml")
SMALL = (960, 180)


def _router(tmp_path: Path, count: int = 24) -> GraphicsCommandRouter:
    return _flyer(tmp_path, count)


# ---- Páginas ----------------------------------------------------------------
def test_any_page_can_go_and_the_last_one_becomes_blank(tmp_path) -> None:
    router = _router(tmp_path)
    session = router.session
    count = len(session.document.pages)
    assert count > 1
    first = session.document.pages[0].id
    result = router.dispatch({"name": "delete_page", "page_id": first, "blank": True})
    assert result.ok and result.changed and first not in [page.id for page in session.document.pages]
    assert result.message.startswith("Página 1 excluída")
    while len(session.document.pages) > 1:
        assert router.dispatch({"name": "delete_page", "page_id": session.document.pages[0].id, "blank": True}).ok
    assert router.dispatch({"name": "delete_page", "blank": True}).changed
    assert len(session.document.pages) == 1 and not session.document.pages[0].nodes and not session.document.pages[0].slots
    again = router.dispatch({"name": "delete_page", "blank": True})
    assert again.ok and not again.changed  # já está vazio: nada para desfazer
    for _ in range(count):
        assert router.dispatch({"name": "undo"}).changed
    assert len(session.document.pages) == count and session.document.pages[0].id == first


def test_all_pages_go_in_one_action_and_the_products_stay(tmp_path) -> None:
    router = _router(tmp_path)
    before = [page.id for page in router.session.document.pages]
    products = len(router.session.document.metadata["products"])
    result = router.dispatch({"name": "delete_all_pages"})
    assert result.changed and result.payload["removed"] == len(before) and str(len(before)) in result.message
    assert len(router.session.document.pages) == 1 and not router.session.page.nodes
    assert len(router.session.document.metadata["products"]) == products
    assert router.dispatch({"name": "undo"}).changed
    assert [page.id for page in router.session.document.pages] == before


@pytest.mark.parametrize("text", ("apague todas as páginas", "excluir todas as paginas", "limpar o encarte inteiro"))
def test_asking_in_words_deletes_everything(text: str) -> None:
    from srstudio.graphics2 import talk
    session = GraphicsSession(GraphicsDocument())
    session.add_text("oi", x=0, y=0, width=50, height=20)
    assert [talk.understand(session, part).commands for part in talk.split_requests(text)] == [[{"name": "delete_all_pages"}]]


@pytest.mark.parametrize("model", ("original", "grade"))
def test_new_flyer_can_take_the_place_of_the_old_one(tmp_path, model: str) -> None:
    router = _router(tmp_path)
    old = {page.id for page in router.session.document.pages}
    base = {"name": "apply_reference_promotion", "campaign_id": "terca-verde", "city": "santa-juliana", "date": "23/12/2026", "model": model}
    assert router.dispatch({**base, "replace_pages": True}).ok
    now = [page.id for page in router.session.document.pages]
    assert now and not old & set(now) and router.session.document.active_page_id in now
    assert router.dispatch({"name": "undo"}).changed
    assert {page.id for page in router.session.document.pages} == old
    assert router.dispatch(base).ok  # sem marcar, as páginas novas entram depois, como sempre foi
    assert old < {page.id for page in router.session.document.pages}


# ---- Estúdio ------------------------------------------------------------------
def test_campaign_gallery_shows_every_campaign_with_its_picture(tmp_path) -> None:
    rows = campaign_gallery()
    assert len(rows) >= 41 and len({row["id"] for row in rows}) == len(rows)
    for row in rows:
        assert row["label"] and row["preview"].startswith("file:")
        x, y, width, height = row["box"]
        assert not row["seal"] or (0 <= x < 1 and 0 <= y < 1 and 0 < width <= 1 and 0 < height <= 1)
    router = _router(tmp_path)
    assert router.dispatch({"name": "change_campaign", "campaign_id": rows[0]["id"], "page_ids": []}).ok


@pytest.mark.parametrize("key", tuple(ready_texts.READY))
def test_ready_text_lands_inside_the_page(key: str) -> None:
    router = GraphicsCommandRouter(GraphicsSession(GraphicsDocument()))
    router.session.page.metadata["campaign_date_display"] = "23/12/2026"
    result = router.dispatch({"name": "add_ready_text", "text_id": key, "x": 1070, "y": 5})
    assert result.ok, result.message
    node, page = router.session.page.node(result.payload["node_id"]), router.session.page
    r = node.rect
    assert r.x >= 0 and r.y >= 0 and r.right <= page.width + .01 and r.bottom <= page.height + .01
    assert node.text and "{" not in node.text and (key != "validade" or "23/12/2026" in node.text)
    assert router.dispatch({"name": "undo"}).changed and not router.session.page.nodes


def test_simple_mode_hides_what_is_not_for_every_day() -> None:
    source = (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")
    rail = source[source.index("id: railItems"):source.index("delegate: Item {\n                                    id: railItem")]
    for title in ("Slots", "Camadas"):
        line = rail[rail.index(f'title:"{title}"'):]
        assert "extra:true" in line[:line.index("}")]
    assert "window.advancedTools || !item.extra" in rail
    for name in ("pageDeleteButton-", "deleteAllButton", "deleteAllConfirm", "noticeUndo", "helpButton", "advancedToggle", "pageMenu", "replacePagesChoice", "emptyImport"):
        assert name in source, name
    host = Path(video.__file__).with_name("host_bridge.py").read_text(encoding="utf-8")
    assert "def advancedTools" in host and "def saveAdvancedTools" in host
    for name in ("CampaignGallery.qml", "StudioHelp.qml"):
        assert (QML / name).is_file()


# ---- Validade na TV -------------------------------------------------------------
def test_the_plate_reads_on_any_background() -> None:
    assert tv_seal.contrast(tv_seal.DARK, tv_seal.LIGHT) > 10
    assert tv_seal.when("23/12/2026") == "QUARTA, 23/12/2026" and tv_seal.when("16 a 18/12/2026") == "DE 16 A 18/12/2026"
    assert tv_seal.when("31/02/2026") == "31/02/2026" and tv_seal.seal("", 80) is None
    for text in ("23/12/2026", "16 A 18/12/2026", "ENQUANTO DURAREM OS ESTOQUES DA LOJA DE SANTA JULIANA"):
        plate = tv_seal.seal(text, 74, width=820)
        assert plate.size == (820, 74)
        colors = {color[:3] for _count, color in plate.getcolors(1 << 20) if color[3] == 255}
        assert tv_motion.rgb(tv_seal.DARK) in colors and tv_motion.rgb(tv_seal.LIGHT) in colors


@pytest.mark.parametrize("color", ("#DB1F2E", "#714A33", "#F0A400", "#D2B48C", "#39A7E0", "#0B4EA2", "#101010", "#FFFFFF", "#7BC043"))
def test_name_and_price_read_in_every_campaign_color(color: str) -> None:
    kit = Kit(1.0, color)
    assert tv_seal.contrast(kit.digits, YELLOW) >= 6 or kit.digits == "#1A1208"
    assert tv_seal.contrast(kit.digits, YELLOW) >= 4.5
    assert tv_seal.contrast(kit.color, "#FFFFFF") >= 4.2 and tv_seal.contrast(kit.bright, "#FFFFFF") >= 3.7
    assert min(tv_seal.contrast(kit.accent, ground) for ground in (kit.color, kit.bright, kit.deep)) >= 2.4  # preço amarelo direto na cor
    front = tv_commercial.front_color(color)
    assert tv_seal.contrast(front, "#FFFFFF") >= 4.5
    assert tv_seal.contrast(tv_commercial.price_ink(color, "#FFD23F"), front) >= 3


def _yellow(image, box: tuple[float, float, float, float]) -> float:
    """Quanto da área é o amarelo da placa."""
    kx, ky = image.width / wall_export.WIDTH, image.height / wall_export.HEIGHT
    part = image.crop((round(box[0] * kx), round(box[1] * ky), round(box[2] * kx), round(box[3] * ky))).convert("RGB")
    wanted = tv_motion.rgb(tv_seal.LIGHT)
    hits = sum(count for count, color in part.getcolors(1 << 22) if max(abs(a - b) for a, b in zip(color, wanted, strict=True)) < 40)
    return hits / (part.width * part.height)


def test_validity_is_in_every_kind_of_scene(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    router = _router(tmp_path, 11)
    document = router.session.document
    assert wall_export.until_of(document.pages[0])
    program = video.make_program(document, video.Stage((1920, 360)), tmp_path, bank=video.preview_bank(), sharp=1 / 3,
                                 options={**tv_plan.OPTIONS, "duel": True, "cart": True})
    where = {"gigante": (300, 900, 1620, 1040), "duelo": (2300, 920, 3460, 1060), "carrinho": (400, 20, 1520, 150)}
    for kind, box in where.items():
        segment = next(s for s in program.segments if s.kind == kind)
        image = program.frame(segment.start + round(segment.frames * (.85 if kind == "duelo" else .6)))
        assert _yellow(image, box) > .12, kind


def test_the_flyer_art_gets_the_plate_right_above_the_highlight(tmp_path, monkeypatch) -> None:
    document = _router(tmp_path, 11).session.document
    monkeypatch.setattr(wall_export, "_render", lambda _document, _index, width, _folder: Image.new("RGB", (width, round(width * 1.25)), "#2B4C6F"))
    made = wall_export.wall_document(document, tv_plan.plan_walls(document)[0])
    scene, art = wall_export.build_ground(made, tmp_path, size=.5)
    top = wall_export.wall_top(made)
    assert art.size == (432, 540) and scene.until
    box = tuple(round(value * .5) for value in (22, top - wall_export.SEAL, 842, top - 12))
    part = art.crop(box)
    assert _yellow(part.resize((wall_export.WIDTH // 8, wall_export.HEIGHT // 8)), (0, 0, wall_export.WIDTH, wall_export.HEIGHT)) > .3
    assert art.getpixel((200, box[1] - 6)) == art.getpixel((200, 10))  # a arte de cima não foi tocada
    assert scene.header.height == round(scene.header.width * top / wall_export.ART_W)  # a abertura leva a placa junto


def test_without_a_date_nothing_is_written_and_the_highlight_keeps_its_place(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    router = _router(tmp_path, 11)
    with_date = video.make_program(router.session.document, video.Stage(SMALL), tmp_path, sharp=1 / 6).cast.ground(0)[2]
    for page in router.session.document.pages:
        node = page.node(str(page.metadata.get("campaign_date_node") or ""))
        if node is not None:
            node.text = ""
    program = video.make_program(router.session.document, video.Stage(SMALL), tmp_path, sharp=1 / 6)
    assert program.cast.ground(0)[2] == pytest.approx(with_date - wall_export.SEAL)
    assert tv_commercial.make_cart(video.Stage(SMALL), [], "#7F1022", "").signs == []


# ---- Carrinho e peças de filme ---------------------------------------------------
def test_cart_images_are_light_and_transparent_where_they_must_be() -> None:
    sizes = {path.stem: path.stat().st_size for path in tv_commercial.FOLDER.glob("*.webp")}
    assert set(sizes) == {"balcao", "balcao-cor", "carrinho-chao", "carrinho-frente", "carrinho-fundo", "corredor"}
    assert sum(sizes.values()) < 1_000_000
    for name in ("carrinho-frente", "carrinho-fundo"):
        with Image.open(tv_commercial.FOLDER / f"{name}.webp") as image:
            alpha = image.convert("RGBA").getchannel("A")
            assert image.size == tv_commercial.SHEET and alpha.getextrema() == (0, 255)
            assert alpha.histogram()[0] > alpha.width * alpha.height * .5  # grade vazada: os produtos aparecem por trás


def test_every_product_lands_in_the_cart(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    router = _router(tmp_path, 11)
    program = video.make_program(router.session.document, video.Stage(SMALL), tmp_path, sharp=1 / 6, options={**tv_plan.OPTIONS, "cart": True})
    segment = next(s for s in program.segments if s.kind == "carrinho")
    show = program.cast.cart(program._picks, program.style.accent)
    assert 3 <= len(show.picks) <= 9 and len(show.signs) == 3
    for number, pick in enumerate(show.picks):
        x, base, _row = tv_commercial._seat(number)
        land = tv_commercial._pass(pick.x - x)
        assert tv_commercial.HOP < land < tv_commercial.STOP  # dá tempo de pular, e o carrinho ainda está na tela
        assert abs(tv_commercial._place(land) + x - pick.x) < 1  # cai bem embaixo de onde ele estava
        assert tv_commercial.BASE - tv_commercial.TALL < base < tv_commercial.BASE
        assert pick.small.image.height < pick.photo.image.height
    first, last = program.frame(segment.start + 40), program.frame(segment.start + segment.frames - 3)
    middle = program.frame(segment.start + segment.frames // 2)
    assert first.size == last.size == middle.size == SMALL and middle.tobytes() != last.tobytes()


@pytest.mark.parametrize("key", ("filme", "cubo", "rastro"))
def test_film_passages_start_on_the_old_screen_and_end_on_the_new_one(key: str) -> None:
    look = tv_motion.Look(tv_motion.Stage(SMALL))
    old, new = Image.new("RGB", SMALL, "#204080"), Image.new("RGB", SMALL, "#802040")
    draw = tv_motion.TRANSITIONS[key][1]
    for t, wanted in ((0.0, old), (.9999, new)):
        image = draw(look, old, new, t)
        assert image.size == SMALL
        for at in ((40, 90), (480, 90), (920, 90)):
            assert max(abs(a - b) for a, b in zip(image.getpixel(at), wanted.getpixel(at), strict=True)) <= 14, (key, t, at)
    half = draw(look, old, new, .5)
    assert half.size == SMALL and half.tobytes() not in (old.tobytes(), new.tobytes())


def test_new_styles_are_offered_first() -> None:
    assert list(STYLES)[:3] == ["comercial", "cinema", "impacto"] and len(STYLES) >= 25
