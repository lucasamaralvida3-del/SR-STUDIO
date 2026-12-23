"""Beta 1.23: todo tema e todo layout da TV com nome comprido, dois preços acima de mil, Clube e limite por CPF.

Os testes antigos usavam nomes curtos e um preço só: foi assim que o segundo preço saiu cortado e o nome sumiu na Tabela.
"""
from __future__ import annotations

import pytest
from PIL import Image
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_wall_beta99 import fake_drawing

from srstudio.graphics2 import tv_layouts, tv_plan
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.campaign_change import campaign_gallery
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.tv_layouts import LAYOUTS, Kit, Offer, Sheet, plan_of
from srstudio.graphics2.tv_type import slot_texts

LONG = "CAFÉ TORRADO E MOÍDO TRADICIONAL EXTRA FORTE PILÃO ALMOFADA 500G"
TEXTS = {"name": LONG, "currency": "R$", "integer": "1199", "cents": ",90", "unit": "CADA", "promo": "1299,90", "promo_unit": "CADA", "limit": "LIMITE 5 UN POR CPF"}


def hard_flyer(campaign: str = "quarta-cafe", count: int = 14) -> GraphicsCommandRouter:
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"H{i}", "name": f"{LONG} {i}" if i % 2 == 0 else "ÓLEO DE SOJA", "price": 1299.90 if i % 3 == 0 else 7.99,
         "app_price": 1199.90 if i % 3 == 0 else 6.89, "unit": "KG" if i % 4 == 0 else "UN", "cpf_limit": "5"} for i in range(count)]
    router = GraphicsCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "30, 31/12 E 01/01/2027"})
    assert result.ok, result.message
    return router


@pytest.mark.parametrize("campaign", [item["id"] for item in campaign_gallery()])
def test_every_theme_keeps_all_the_hard_offers(campaign: str) -> None:
    document = hard_flyer(campaign).session.document
    placed = []
    for page in document.pages:
        for slot in page.slots.values():
            if not slot.product_id:
                continue
            texts = slot_texts(page, slot)
            placed.append(slot.product_id)
            assert texts["name"] and texts["integer"], (campaign, texts)
            assert texts["promo"] and "LIMITE 5" in texts["limit"], (campaign, texts)
            for role in ("name", "price_reais"):
                rect = page.node(str(slot.node_by_role[role])).rect.normalized()
                assert rect.x >= -2 and rect.y >= -2 and rect.right <= page.width + 2 and rect.bottom <= page.height + 2, (campaign, role, rect)
        assert page.metadata.get("campaign_date_display") == "30, 31/12 E 01/01/2027"
    assert sorted(placed, key=int) == [str(i) for i in range(14)], campaign


class _Watched(Sheet):
    """Anota o que passaria da borda da TV em vez de só cortar."""

    lost: list = []

    def put(self, layer, image, x, y, *, ax=.5, ay=.5, angle=0.0) -> None:
        if image is not None and layer is self.price and not angle:
            box = image.getchannel("A").point(lambda v: 255 if v > 200 else 0).getbbox()
            if box is not None:
                left = round(x * self.kit.k - image.width * ax) + box[0]
                right = left - box[0] + box[2]
                top = round(y * self.kit.k - image.height * ay) + box[1]
                over = max(self.box[0] - left, right - self.box[2], self.box[1] - top, top - box[1] + box[3] - self.box[3])
                if over > 3:
                    _Watched.lost.append((round(over), round(x), round(y)))
        super().put(layer, image, x, y, ax=ax, ay=ay, angle=angle)


@pytest.mark.parametrize("layout", tuple(name for name, item in LAYOUTS.items() if item.draw is not None))
@pytest.mark.parametrize("count", (1, 2, 5, 9, 11))
def test_no_layout_cuts_a_price_or_loses_a_name(layout: str, count: int, monkeypatch) -> None:
    if count > LAYOUTS[layout].most:
        pytest.skip("não cabe neste layout")
    names = []
    real = Kit.name

    def name(self, text, w, h, *args, **kwargs):
        assert w > 0 and h > 0, (layout, count, w, h)
        made = real(self, text, w, h, *args, **kwargs)
        names.append(made.width / self.k)
        return made
    monkeypatch.setattr(Kit, "name", name)
    _Watched.lost = []
    kit = Kit(1 / 3, "#6B4430")
    photo = Image.new("RGBA", (300, 340), (210, 40, 40, 255))
    plan = plan_of(layout, count)
    for spot in plan.spots:
        LAYOUTS[layout].draw(_Watched(kit, spot.rect), spot, Offer(dict(TEXTS), photo))
    assert not _Watched.lost, (layout, count, _Watched.lost)
    assert len(names) == len(plan.spots) and min(names) >= 150, (layout, count, names)


def test_cart_and_giant_say_club_promotion_and_limit(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    document = hard_flyer(count=9).session.document
    monkeypatch.setattr(video.Cast, "cutout", lambda self, *_at: Image.new("RGBA", (300, 340), (210, 40, 40, 255)))
    program = video.make_program(document, video.Stage((960, 180)), tmp_path, sharp=1 / 6, options={**tv_plan.OPTIONS, "cart": True})
    show = program.cast.cart(program._picks, program.style.accent)
    assert show.picks and all(pick.tags is not None for pick in show.picks)
    for pick in show.picks:
        assert pick.tags.x - pick.tags.image.width / 2 >= 0 and pick.tags.x + pick.tags.image.width / 2 <= 960
    segment = next(s for s in program.segments if s.kind == "carrinho")
    assert program.frame(segment.start + 90).size == (960, 180)


def test_the_promotion_box_has_air_inside_the_giant_panel(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    cast = video.make_program(hard_flyer(count=9).session.document, video.Stage((1920, 360)), tmp_path, options=dict(tv_plan.OPTIONS)).cast
    giant = cast.giant(0, 0)
    _x, top, _w, tall = tv_plan_panel()
    k = 360 / tv_layouts.HEIGHT
    assert giant.digits.y - giant.digits.image.height / 2 >= (top + 30) * k
    assert giant.digits.y + giant.digits.image.height / 2 <= (top + tall - 30) * k


def tv_plan_panel() -> tuple[float, float, float, float]:
    from srstudio.graphics2.tv_motion import PLATE
    return PLATE
