"""Beta 1.43: tutorial do primeiro acesso, uma aba por vez, depois da pergunta da senha."""
from __future__ import annotations

import json

import pytest

from srstudio import access
from srstudio.app import tutorial_view as view
from srstudio.app.brand import brand_dir
from srstudio.app.design import NAV_SECTIONS


@pytest.fixture(autouse=True)
def _nobody():
    access.use(None)
    yield
    access.use(None)


def _names(steps) -> list[str]:
    return [step.target for step in steps]


def test_every_tab_of_the_menu_is_explained_with_its_picture() -> None:
    tabs = {"Promoções", "Atacado", *(label for _section, labels in NAV_SECTIONS for label in labels)}
    assert tabs <= set(_names(view.STEPS)) and len(view.STEPS) == len(tabs) + 3
    for step in view.STEPS:
        assert (brand_dir() / "tutorial" / f"{step.art}.webp").is_file(), step.title
        assert step.title and step.text and 2 <= len(step.tips) <= 3


def test_each_person_sees_only_what_the_account_opens() -> None:
    from srstudio.app.turbo_posters import PAGE_PERMISSIONS

    def steps(role: str) -> list[str]:
        access.use(access.Person("ana", "Ana Paula", role, access.permissions_of(role)))
        found = view.steps_for(lambda name: PAGE_PERMISSIONS.get(name) is None or access.can(PAGE_PERMISSIONS[name]), "Ana Paula")
        assert found[0].title == "Olá, Ana!" and found[-1].target == "@perfil"
        return _names(found)
    assert steps("owner") == _names(view.STEPS)
    assert "Encartes Studio" not in steps("operator") and "Promoções" in steps("operator")


def test_shows_once_for_each_person_and_not_to_who_already_used_this_pc(tmp_path) -> None:
    door = access.Door(tmp_path / "acesso.json")
    door.remember(access.Person("lucas", "Lucas", "owner"), "1234")
    seen = view.SeenTutorial(door)
    assert not seen.pending("lucas") and seen.pending("ana") and not seen.pending("")
    door.remember(access.Person("ana", "Ana", "operator"), "1234")
    assert view.SeenTutorial(door).pending("ana")  # entrou, mas fechou o programa antes de ver
    seen.done("ana")
    again = view.SeenTutorial(door)
    assert not again.pending("ana") and json.loads(again.path.read_text(encoding="utf-8")) == {"seen": ["ana", "lucas"]}
    again.path.write_text("quebrado", encoding="utf-8")
    assert not view.SeenTutorial(door).pending("ana")


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_card_fits_its_text_and_buttons(scale) -> None:
    for index, step in enumerate(view.STEPS):
        card = view.draw_card(step, index, len(view.STEPS), scale)
        width, height = card.image.size
        assert set(card.buttons) == {"next"} | ({"back"} if index else set()) | ({"skip"} if index < len(view.STEPS) - 1 else set())
        boxes = sorted(card.buttons.values())
        assert all(0 < left < right <= width and bottom < height for left, _top, right, bottom in boxes)
        assert all(first[2] <= second[0] for first, second in zip(boxes, boxes[1:]))
        assert height < 560 * scale


def test_card_stays_inside_the_window() -> None:
    for window in ((1920, 1040), (1366, 700), (1100, 640)):
        for target in (None, (10, 60, 230, 110), (10, 560, 230, 600), (window[0] - 200, 16, window[0] - 60, 54)):
            x, y = view.place_card((440, 420), window, target)
            assert 0 <= x <= window[0] - 440 and 0 <= y <= window[1] - 420
            if target:
                assert x >= target[2] or y >= target[3]  # não cobre a aba explicada


def test_tutorial_walks_back_and_forth_and_ends_once(monkeypatch) -> None:
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except (tk.TclError, AttributeError):
        pytest.skip("sem tela")
    if not hasattr(root, "tk"):
        pytest.skip("sem tela")
    fired, ended = [], []
    try:
        root.geometry("1100x700+0+0")
        root.bind_all("<Control-s>", lambda _event: fired.append("salvar"))
        button = tk.Frame(root, width=200, height=40)
        button.place(x=10, y=100)
        root.update()
        guide = view.Tutorial(root, list(view.STEPS[:3]), lambda name: button if name == "Promoções" else None, lambda: ended.append(True))
        guide.back()
        assert guide.index == 0
        guide.next()
        assert guide.corner[0] >= 210 and guide._spot(guide.step) == (10, 100, 210, 140)
        left, top, right, bottom = guide.card.buttons["back"]
        event = type("Event", (), {"x": guide.corner[0] + (left + right) // 2, "y": guide.corner[1] + (top + bottom) // 2})
        guide._move(event)
        assert guide.hover == "back"
        guide._click(event)
        assert guide.index == 0
        guide.canvas.focus_force()
        root.update()
        guide.canvas.event_generate("<Control-s>")
        root.update()
        assert not fired  # os atalhos do programa esperam o tutorial terminar
        for _ in range(3):
            guide.next()
        guide.close()
        assert guide.closed and ended == [True] and not guide.canvas.winfo_exists()
    finally:
        root.destroy()


def test_no_photo_of_the_window_still_explains(monkeypatch) -> None:
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except (tk.TclError, AttributeError):
        pytest.skip("sem tela")
    if not hasattr(root, "tk"):
        pytest.skip("sem tela")

    def refused(*_args, **_options):
        raise OSError("sem foto da tela")
    monkeypatch.setattr(view.ImageGrab, "grab", refused)
    try:
        root.geometry("1100x700+0+0")
        guide = view.Tutorial(root, list(view.STEPS[:2]), lambda _name: None, lambda: None)
        guide.next()
        assert not guide.closed and guide.card is not None
        guide.close()
    finally:
        root.destroy()
