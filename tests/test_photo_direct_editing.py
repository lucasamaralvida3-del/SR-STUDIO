"""Arrastar e aumentar a foto com o mouse, e encarte inteiro na tela."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from test_photo_clearance import _flyer, _photos  # noqa: E402

from srstudio.graphics2 import reference_flyers as ref  # noqa: E402
from srstudio.graphics2.command_router import GraphicsCommandRouter  # noqa: E402
from srstudio.graphics2.qt_image_provider import inject_preview_image_urls  # noqa: E402


def _first(session):
    _page, slot, image = next(iter(_photos(session)))
    return slot, image


def test_scaling_resizes_the_whole_photo_with_one_undo() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    _slot, image = _first(session)
    image.style["zoom"] = 2.4
    before = image.rect
    assert router.dispatch({"name": "scale_product_photo", "node_id": image.id, "x": before.x - 10, "y": before.y - 8,
                            "width": before.width + 20, "height": before.height + 16}).ok
    image = session.page.node(image.id)
    assert (image.transform.width, image.transform.height) == (before.width + 20, before.height + 16)
    assert image.style["zoom"] == 1.0
    assert router.dispatch({"name": "undo"}).ok
    image = session.page.node(image.id)
    assert image.transform.width == before.width and image.style["zoom"] == 2.4


def test_scaling_rejects_invalid_sizes_and_other_elements() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    slot, image = _first(session)
    good = {"name": "scale_product_photo", "node_id": image.id, "x": 1, "y": 1, "width": 50, "height": 50}
    for change in ({"width": 0}, {"height": -3}, {"x": "nan"}, {"y": None}, {"node_id": slot.node_by_role["name"]}):
        assert not router.dispatch({**good, **change}).ok


@pytest.mark.parametrize("model", ("original", "grade"))
def test_price_update_keeps_the_photo_the_user_adjusted(model: str) -> None:
    session = _flyer(9, model)
    router = GraphicsCommandRouter(session)
    slot, image = _first(session)
    rect = image.rect
    assert router.dispatch({"name": "scale_product_photo", "node_id": image.id, "x": rect.x + 25, "y": rect.y + 12,
                            "width": rect.width * 1.3, "height": rect.height * 1.3}).ok
    assert ref.bind_reference_product(session, slot.id, {**slot.metadata["original_product_snapshot"], "price": 1.23})
    assert session.page.node(image.id).transform.width == pytest.approx(rect.width * 1.3)
    assert router.dispatch({"name": "auto_fit_product_image", "node_id": image.id}).ok
    assert session.page.node(image.id).transform.width < rect.width * 1.2


def test_preview_url_does_not_change_while_resizing() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    _slot, image = _first(session)

    def url() -> str:
        scene = inject_preview_image_urls(router.payload(), session.document)
        return next(p["nodes"][image.id] for p in scene["pages"] if image.id in p["nodes"])["metadata"]["bound_image_source"]
    first = url()
    session.resize_node(image.id, width=333, height=222)
    session.page.node(image.id).style["zoom"] = 1.7
    assert url() == first


@pytest.fixture(scope="module")
def editor(tmp_path_factory):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtTest")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from test_graphics2_qml_load import _Bridge
    import json

    from PySide6.QtCore import Property, Slot
    from srstudio.graphics2 import qt_host

    class Bridge(_Bridge):
        def __init__(self) -> None:
            super().__init__()
            self.commands: list[dict] = []

        def _run(self, command: dict) -> str:
            self.commands.append(command)
            raw = self.router.dispatch_json(json.dumps(command), include_scene_payload=False)
            self.sceneChanged.emit()
            return raw

        @Slot(str, result=str)
        def dispatch(self, payload: str) -> str:
            return self._run(json.loads(payload))

        @Property(bool)
        def autoByCategory(self) -> bool:
            return False

        @Property(str)
        def libraryCatalogJson(self) -> str:
            from srstudio.graphics2.layout_library import layout_catalog, slot_catalog
            return json.dumps({"layouts": layout_catalog(), "slots": slot_catalog()})

        @Slot(bool)
        def shareWithApp(self, all_pages: bool) -> None:
            self.shared = [*getattr(self, "shared", []), all_pages]

        @Slot(result=str)
        def flyerCheckJson(self) -> str:
            from srstudio.graphics2.flyer_check import check_flyer
            return json.dumps(check_flyer(self.router.session.document))

        @Slot(result=str)
        def flyerLogosJson(self) -> str:
            from srstudio.graphics2.flyer_colors import logos
            return json.dumps([{key: row[key] for key in ("id", "name", "preview_url")} for row in logos()])

        @Slot(result=str)
        def layoutOptionsJson(self) -> str:
            from srstudio.graphics2.layout_swap import layout_options
            from srstudio.graphics2.page_lead import lead_options
            return json.dumps({**layout_options(self.router.session.page), 'lead': lead_options(self.router.session.page)})

        @Slot(int)
        def saveProductSidebarWidth(self, _width: int) -> None:
            pass

        @Slot(str, bool, bool)
        def selectNodeAdvanced(self, node_id: str, additive: bool, toggle: bool) -> None:
            self._run({"name": "select", "node_id": node_id, "additive": additive, "toggle": toggle,
                       "semantic": True, "semantic_scope": "auto"})

        @Slot(str, str)
        def editText(self, node_id: str, text: str) -> None:
            self._run({"name": "edit_text", "node_id": node_id, "text": text})

        @Slot(float, float, float)
        def moveSelectionAtZoom(self, dx: float, dy: float, zoom: float) -> None:
            self._run({"name": "move", "dx": dx, "dy": dy, "snap": True, "zoom": zoom})

    app = QGuiApplication.instance() or QGuiApplication([])
    bridge = Bridge()
    bridge.router = GraphicsCommandRouter(_flyer(11))
    engine = QQmlApplicationEngine()
    problems: list[str] = []
    engine.warnings.connect(lambda found: problems.extend(item.toString() for item in found))
    engine.rootContext().setContextProperty("sceneBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(Path(qt_host.__file__).with_name("qml") / "GraphicsEditor.qml")))
    assert engine.rootObjects(), problems
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    window.resize(1600, 950)
    window.show()
    yield app, window, bridge, problems, engine
    window.close()


def _wait(app, ms: int) -> None:
    from PySide6.QtTest import QTest
    QTest.qWait(ms)
    app.processEvents()


def _item(window, name: str):
    from PySide6.QtQuick import QQuickItem
    return next(item for item in _walk(window.contentItem()) if isinstance(item, QQuickItem) and item.objectName() == name)


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _center(item):
    from PySide6.QtCore import QPointF
    return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()


def test_page_opens_whole_and_centered(editor) -> None:
    from PySide6.QtCore import QPointF
    app, window, _bridge, _problems, _engine = editor
    _wait(app, 250)
    sheet, view = _item(window, "sheet"), _item(window, "pageViewport")
    for size in ((1600, 950), (1300, 760), (1900, 1000)):
        window.resize(*size)
        _wait(app, 250)
        corner = sheet.mapToItem(view, QPointF(0, 0))
        assert corner.x() >= 0 and corner.y() >= 0
        assert corner.x() + sheet.width() <= view.width() and corner.y() + sheet.height() <= view.height()
        assert abs(corner.x() - (view.width() - corner.x() - sheet.width())) <= 2
        assert sheet.height() > view.height() * .80 or sheet.width() > view.width() * .80


def test_manual_zoom_is_respected_until_fit_is_requested(editor) -> None:
    from PySide6.QtCore import QMetaObject
    app, window, _bridge, _problems, _engine = editor
    fitted = window.property("zoom")
    window.setProperty("zoom", 1.4)
    window.resize(1500, 900)
    _wait(app, 150)
    assert window.property("zoom") == pytest.approx(1.4)
    QMetaObject.invokeMethod(window, "fitPage")
    _wait(app, 100)
    assert window.property("zoom") < 1 and window.property("zoom") != pytest.approx(1.4)
    assert fitted > 0


def test_drag_follows_the_cursor_and_survives_a_scene_refresh(editor) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, _problems, _engine = editor
    _slot, image = _first(bridge.router.session)
    x_before = image.transform.x
    window.setProperty("snapEnabled", False)  # aqui interessa o cursor; o encaixe tem teste próprio
    zoom = window.property("zoom")
    item = _item(window, f"sceneNode-{image.id}")
    start, x0, y0 = _center(item), item.x(), item.y()
    bridge.commands.clear()
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 11):
        QTest.mouseMove(window, start + QPoint(4 * step, 3 * step))
        app.processEvents()
        if step >= 2:
            assert item.x() - x0 == pytest.approx(4 * step, abs=1.5)
            assert item.y() - y0 == pytest.approx(3 * step, abs=1.5)
        if step == 5:  # o salvamento automático publica a cena no meio do arraste
            bridge.sceneChanged.emit()
            app.processEvents()
    frame = _item(window, "selectionOverlay")
    assert frame.x() == pytest.approx(item.x(), abs=1.5)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, start + QPoint(40, 30))
    app.processEvents()
    moved = bridge.router.session.page.node(image.id)
    assert moved.transform.x - x_before == pytest.approx(40 / zoom, abs=2 / zoom)
    assert [c["name"] for c in bridge.commands].count("move") == 1
    assert _item(window, f"sceneNode-{image.id}") is item or item.x() - x0 == pytest.approx(40, abs=1.5)


def test_wheel_grows_the_whole_photo_and_commits_once(editor) -> None:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    app, window, bridge, _problems, _engine = editor
    _slot, image = _first(bridge.router.session)
    doc_width = image.transform.width
    bridge.selectNodeAdvanced(image.id, False, False)
    _wait(app, 50)
    item = _item(window, f"sceneNode-{image.id}")
    width, height, center = item.width(), item.height(), _center(item)
    bridge.commands.clear()
    for _ in range(4):
        event = QWheelEvent(QPointF(center), QPointF(window.mapToGlobal(center)), QPoint(0, 0), QPoint(0, 120),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        app.sendEvent(window, event)
        app.processEvents()
    assert item.width() == pytest.approx(width * 1.08 ** 4, rel=.01)
    assert not bridge.commands
    _wait(app, 400)
    grown = bridge.router.session.page.node(image.id)
    assert grown.transform.width / grown.transform.height == pytest.approx(width / height, rel=.01)
    assert grown.transform.width == pytest.approx(doc_width * 1.08 ** 4, rel=.01)
    assert [c["name"] for c in bridge.commands] == ["scale_product_photo"]
    after = _center(item)
    assert abs(after.x() - center.x()) <= 2 and abs(after.y() - center.y()) <= 2


def _drag(app, window, start, dx: int, dy: int, modifier=None, steps: int = 8, release: bool = True):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    modifier = modifier or Qt.NoModifier
    QTest.mousePress(window, Qt.LeftButton, modifier, start)
    for step in range(1, steps + 1):
        QTest.mouseMove(window, start + QPoint(round(dx * step / steps), round(dy * step / steps)))
        app.processEvents()
    if release:
        QTest.mouseRelease(window, Qt.LeftButton, modifier, start + QPoint(dx, dy))
        app.processEvents()


def test_guides_appear_and_the_item_lands_where_it_was_shown(editor) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, _problems, _engine = editor
    window.setProperty("snapEnabled", True)
    session = bridge.router.session
    node = session.add_text("LIVRE", x=300, y=300, width=200, height=60)
    node.z_index = 900
    bridge.sceneChanged.emit()
    _wait(app, 60)
    zoom = window.property("zoom")
    item = _item(window, f"sceneNode-{node.id}")
    start = _center(item)
    # 440 px do documento levam o centro do texto a 3 px do centro da página (540).
    dx = round((540 - 400 - 3) * zoom)
    _drag(app, window, start, dx, 0, release=False)
    assert window.property("guideX") == pytest.approx(540)
    shown = item.x()
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, start + QPoint(dx, 0))
    app.processEvents()
    assert item.x() == pytest.approx(shown, abs=.6)
    moved = session.page.node(node.id).transform
    assert moved.x + moved.width / 2 == pytest.approx(540, abs=.5)
    assert window.property("guideX") == -1
    session.select(node.id)
    session.delete_selected()
    bridge.sceneChanged.emit()


def test_double_click_edits_the_text_in_place(editor) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    app, window, bridge, _problems, _engine = editor
    session = bridge.router.session
    node = session.add_text("ANTES", x=380, y=420, width=260, height=70)
    node.z_index = 900
    bridge.sceneChanged.emit()
    _wait(app, 60)
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, f"sceneNode-{node.id}")))
    _wait(app, 60)
    field = _item(window, "inlineText")
    assert field.isVisible() and field.property("text") == "ANTES"
    field.setProperty("text", "DEPOIS")
    QTest.keyClick(window, Qt.Key_Return)
    _wait(app, 60)
    assert session.page.node(node.id).text == "DEPOIS" and not field.isVisible()
    session.select(node.id)
    session.delete_selected()
    bridge.sceneChanged.emit()


def test_marquee_arrows_and_escape(editor) -> None:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, _problems, _engine = editor
    session = bridge.router.session
    flyer = session.document.active_page_id
    assert bridge.router.dispatch({"name": "add_page"}).ok
    nodes = [session.add_text(f"M{i}", x=420 + i * 90, y=330, width=70, height=40) for i in range(2)]
    session.clear_selection()
    bridge.sceneChanged.emit()
    _wait(app, 60)
    sheet, zoom = _item(window, "sheet"), window.property("zoom")
    start = sheet.mapToScene(QPointF(405 * zoom, 318 * zoom)).toPoint()
    _drag(app, window, start, round(190 * zoom), round(66 * zoom))
    assert {node.id for node in nodes} <= set(session.selection)
    before = session.page.node(nodes[0].id).transform.x
    QTest.keyClick(window, Qt.Key_Right)
    QTest.keyClick(window, Qt.Key_Right, Qt.ShiftModifier)
    app.processEvents()
    assert session.page.node(nodes[0].id).transform.x == pytest.approx(before + 11)
    QTest.keyClick(window, Qt.Key_Delete)
    app.processEvents()
    assert all(session.page.node(node.id) is None for node in nodes)
    QTest.keyClick(window, Qt.Key_Escape)
    app.processEvents()
    assert not session.selection
    session.document.active_page_id = flyer
    bridge.sceneChanged.emit()
    _wait(app, 60)


def test_alt_drag_takes_a_copy_and_corner_scales_the_letter(editor) -> None:
    from PySide6.QtCore import QPointF, Qt
    app, window, bridge, _problems, _engine = editor
    window.setProperty("snapEnabled", False)
    session = bridge.router.session
    node = session.add_text("COPIA", x=400, y=360, width=200, height=60)
    node.z_index = 900
    bridge.sceneChanged.emit()
    _wait(app, 60)
    total = len(session.page.nodes)
    _drag(app, window, _center(_item(window, f"sceneNode-{node.id}")), 0, 90, Qt.AltModifier)
    assert len(session.page.nodes) == total + 1
    assert session.page.node(node.id).transform.y == pytest.approx(360)
    copy_node = session.page.node(next(iter(session.selection)))
    assert copy_node.transform.y > 420
    size, width = copy_node.style["font_size"], copy_node.transform.width
    frame = _item(window, "selectionOverlay")
    corner = frame.mapToScene(QPointF(frame.width(), frame.height())).toPoint()
    _drag(app, window, corner, round(frame.width() * .5), round(frame.height() * .5))
    grown = session.page.node(copy_node.id)
    assert grown.transform.width == pytest.approx(width * 1.5, rel=.06)
    assert grown.style["font_size"] / size == pytest.approx(grown.transform.width / width, rel=.02)
    for item in (node.id, copy_node.id):
        session.select(item)
        session.delete_selected()
    window.setProperty("snapEnabled", True)
    bridge.sceneChanged.emit()


def test_side_handle_crops_without_squeezing(editor) -> None:
    from PySide6.QtCore import QPointF
    app, window, bridge, _problems, _engine = editor
    session = bridge.router.session
    _slot, image = _first(session)
    bridge.selectNodeAdvanced(image.id, False, False)
    _wait(app, 60)
    width, height = image.transform.width, image.transform.height
    frame = _item(window, "selectionOverlay")
    handle = frame.mapToScene(QPointF(0, frame.height() / 2)).toPoint()
    _drag(app, window, handle, round(frame.width() * .25), 0)
    cut = session.page.node(image.id)
    assert cut.transform.height == pytest.approx(height)
    assert cut.transform.width == pytest.approx(width * .75, rel=.04)
    assert cut.style["crop"]["l"] > .1


def test_library_tabs_show_thumbnails_and_insert(editor) -> None:
    app, window, bridge, _problems, _engine = editor
    for section, name, at_least in ((1, "slotLibraryGrid", 30), (2, "layoutLibraryGrid", 100)):
        window.setProperty("studioSection", section)
        _wait(app, 500)
        grid = _item(window, name)
        assert grid.property("count") >= at_least
        shown = [item for item in _walk(grid) if "QQuickImage" in item.metaObject().className()]
        assert shown and all(float(item.property("paintedWidth") or 0) > 1 for item in shown[:4])
    window.setProperty("studioSection", 0)


def test_editor_has_no_qml_errors(editor) -> None:
    app, _window, _bridge, problems, _engine = editor
    _wait(app, 600)
    assert not [text for text in problems if ("Error" in text or "undefined" in text) and "of null" not in text], problems


def _errors(problems):
    return [p for p in problems if "Error" in p or "Unable to assign" in p]


def test_side_panel_is_closed_and_opens_on_request(editor) -> None:
    app, window, _bridge, problems, _engine = editor
    panel = _item(window, "advancedPanel")
    assert not panel.isVisible()
    window.setProperty("showAdvancedPanel", True)
    _wait(app, 80)
    assert panel.isVisible()
    window.setProperty("showAdvancedPanel", False)
    _wait(app, 80)
    assert not panel.isVisible() and not _errors(problems)


def test_double_click_on_price_edits_the_product(editor) -> None:
    from PySide6.QtCore import QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, problems, _engine = editor
    QMetaObject.invokeMethod(window, "fitPage")
    _wait(app, 150)
    session = bridge.router.session
    slot = next(s for s in session.page.slots.values() if s.product_id)
    point = _center(_item(window, f"sceneNode-{slot.node_by_role['price_reais']}"))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
    _wait(app, 250)
    dialog = window.findChild(QObject, "productEditor")
    assert dialog.property("visible") and dialog.property("slotId") == slot.id
    window.findChild(QObject, "editPrice").setProperty("text", "7,25")
    QMetaObject.invokeMethod(window, "saveProductEditor")
    _wait(app, 250)
    page = session.page
    slot = page.slots[slot.id]
    assert "7" in page.node(slot.node_by_role["price_reais"]).text
    assert "25" in page.node(slot.node_by_role["price_cents"]).text
    assert not dialog.property("visible") and not _errors(problems)


def test_each_sheet_section_gets_its_own_background_in_the_dialog(editor) -> None:
    import json

    from PySide6.QtCore import QMetaObject, QObject
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    names = (("OFERTAS DA LIMPEZA", "DETERGENTE"), ("OFERTA DAS CERVEJAS", "CERVEJA"))
    session.document.metadata["products"] = [
        {"id": f"{n}-{i}", "code": f"{n}{i}", "name": f"{word} MARCA{i}", "price": 2.5 + i, "unit": "UN",
         "metadata": {"section": title, "section_number": n}} for n, (title, word) in enumerate(names) for i in range(5)]
    bridge.commands.clear()
    QMetaObject.invokeMethod(window, "previewAutoPromotion")
    _wait(app, 400)
    assert window.property("autoBySection") is True
    window.findChild(QObject, "autoPromotionDialog").setProperty("moreOptions", True)  # Beta 1.37: fica em Mais opções
    assert window.findChild(QObject, "autoSectionChoice").property("visible")
    QMetaObject.invokeMethod(window, "confirmAutoPromotion")
    _wait(app, 300)
    QMetaObject.invokeMethod(window.findChild(QObject, "autoPromotionDialog"), "close")
    _wait(app, 300)
    command = next(c for c in bridge.commands if c["name"] == "apply_reference_promotion")
    assert command["by_section"] and [s["remember"] for s in command["sections"]] == [False, False]
    assert [page.name for page in session.document.pages][-2:] == ["Limpeza · 1", "Cervejas · 1"], json.dumps(command)
    assert not _errors(problems)


def test_page_layout_is_swapped_from_the_page_strip(editor) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    index = next(i for i, page in enumerate(session.document.pages) if any(s.product_id for s in page.slots.values()))
    page = session.document.pages[index]
    before = [s.product_id for s in page.slots.values()]
    bridge._run({"name": "select_page", "page_id": page.id})
    _wait(app, 600)
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, f"pageLayoutButton-{index}")))
    _wait(app, 700)
    assert window.property("studioSection") == 2 and window.property("swapMode") is True
    grid = _item(window, "swapGrid")
    assert grid.isVisible() and grid.property("count") >= 2
    assert not _item(window, "layoutLibraryGrid").isVisible()
    bridge.commands.clear()
    second = next(item for item in _walk(grid) if item.metaObject().className().startswith("QQuickItem")
                  and abs(item.width() - grid.property("cellWidth")) < 1 and item.x() > 10)
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(second))
    _wait(app, 400)
    assert [c["name"] for c in bridge.commands] == ["swap_page_layout"]
    page = session.document.pages[index]
    assert [s.product_id for s in page.slots.values()] == before
    assert page.metadata["reference_layout"]["source"] == "troca"
    window.setProperty("keepPageArt", False)
    _wait(app, 150)
    assert _item(window, "layoutLibraryGrid").isVisible()
    window.setProperty("keepPageArt", True)
    window.setProperty("studioSection", 0)
    assert not _errors(problems)


def test_check_panel_finds_goes_to_and_fixes_a_wrong_price(editor) -> None:
    from PySide6.QtCore import QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    window.resize(1600, 950)
    known = {str(p["id"]) for p in session.document.metadata["products"]}
    page = next(p for p in session.document.pages if any(s.product_id in known for s in p.slots.values()))
    bridge._run({"name": "select_page", "page_id": page.id})
    page = session.page
    slot = next(s for s in page.slots.values() if s.product_id)
    right = page.node(slot.node_by_role["price_reais"]).text
    QMetaObject.invokeMethod(window, "refreshCheck")
    already = window.property("checkErrors")
    bridge._run({"name": "edit_text", "node_id": slot.node_by_role["price_reais"], "text": "77"})
    _wait(app, 700)
    button = _item(window, "checkButton")
    assert button.property("badge") == already + 1
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(button))
    _wait(app, 250)
    assert _item(window, "checkPanel").isVisible()
    window.setProperty("pendingExport", "pdf")
    _wait(app, 80)
    assert _item(window, "exportAnywayButton").isVisible()
    window.setProperty("pendingExport", "")
    bridge._run({"name": "fix_from_sheet", "slot_id": slot.id})
    _wait(app, 700)
    assert button.property("badge") == already
    assert session.page.node(session.page.slots[slot.id].node_by_role["price_reais"]).text == right
    window.setProperty("showCheck", False)
    assert window.findChild(QObject, "priceUpdateDialog") is not None
    assert not _errors(problems)


def test_price_update_dialog_lists_changes_before_applying(editor, tmp_path) -> None:
    import json as _json

    from openpyxl import Workbook
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QUrl
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    placed = [s.metadata["product_snapshot"] for p in session.document.pages for s in p.slots.values() if s.product_id]
    book = Workbook()
    book.active.append(["CODIGO", "PRODUTO", "PROMOÇÃO"])
    for product in {p["code"]: p for p in placed}.values():
        book.active.append([product["code"], product["name"], 4.44])
    book.save(tmp_path / "nova.xlsx")
    url = QUrl.fromLocalFile(str(tmp_path / "nova.xlsx")).toString()
    QMetaObject.invokeMethod(window, "previewPriceUpdate", Qt.DirectConnection, Q_ARG("QVariant", url))
    _wait(app, 300)
    dialog = window.findChild(QObject, "priceUpdateDialog")
    assert dialog.property("visible") and not window.property("priceUpdateError")
    assert window.findChild(QObject, "priceChanges").property("count") > 0
    QMetaObject.invokeMethod(window, "confirmPriceUpdate")
    _wait(app, 400)
    assert not dialog.property("visible"), window.property("priceUpdateError")
    shown = {p.node(s.node_by_role["price_reais"]).text for p in session.document.pages for s in p.slots.values() if s.product_id}
    assert shown == {"4"}, _json.dumps(sorted(shown))
    assert not _errors(problems)


def test_sheet_update_dialog_explains_and_respects_each_choice(editor, tmp_path) -> None:
    from openpyxl import Workbook
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QUrl
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    placed = {p["code"]: p for page in session.document.pages for s in page.slots.values() if s.product_id
              for p in [s.metadata["product_snapshot"]]}
    gone = next(iter(placed))
    book = Workbook()
    book.active.append(["CODIGO", "PRODUTO", "PROMOÇÃO"])
    for code, product in placed.items():
        if code != gone:
            book.active.append([code, product["name"], 5.55])
    book.active.append(["987654", "PRODUTO BEM NOVO 1KG", 7.77])
    book.save(tmp_path / "nova.xlsx")
    url = QUrl.fromLocalFile(str(tmp_path / "nova.xlsx")).toString()
    QMetaObject.invokeMethod(window, "previewPriceUpdate", Qt.DirectConnection, Q_ARG("QVariant", url))
    _wait(app, 300)
    rows = window.property("updateRows")
    rows = rows.toVariant() if hasattr(rows, "toVariant") else rows
    assert {"Preço", "Novo", "Saiu"} <= {row["kind"] for row in rows}
    assert "produto novo" in window.findChild(QObject, "updateSummary").property("text")
    window.setProperty("updateRemoveGone", False)
    _wait(app, 60)
    QMetaObject.invokeMethod(window, "confirmPriceUpdate")
    _wait(app, 400)
    codes = [(s.metadata.get("product_snapshot") or {}).get("code") for p in session.document.pages for s in p.slots.values() if s.product_id]
    assert gone in codes, window.property("priceUpdateError")
    bridge._run({"name": "undo"})
    assert not _errors(problems)


def test_the_person_chooses_the_page_lead(editor) -> None:
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt
    app, window, bridge, problems, _engine = editor
    bridge._run({"name": "apply_reference_promotion", "by_section": True, "model": "original"})
    session = bridge.router.session
    from srstudio.graphics2.page_lead import lead_slots
    page = next(p for p in session.document.pages if lead_slots(p) and sum(bool(s.product_id) for s in p.slots.values()) > 3)
    bridge._run({"name": "select_page", "page_id": page.id})
    QMetaObject.invokeMethod(window, "openPageLayouts", Qt.DirectConnection, Q_ARG("QVariant", page.id))
    _wait(app, 400)
    assert window.findChild(QObject, "leadChoice").property("count") > 3
    leads = {s.id for s in lead_slots(page)}
    other = next(s for s in page.slots.values() if s.product_id and s.id not in leads)
    wanted = other.product_id
    QMetaObject.invokeMethod(window, "setPageLead", Qt.DirectConnection, Q_ARG("QVariant", other.id))
    _wait(app, 300)
    assert wanted in {s.product_id for s in lead_slots(session.document.page(page.id))}
    window.setProperty("studioSection", 0)
    assert not _errors(problems)


def test_request_typed_in_the_bar_changes_the_flyer(editor) -> None:
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt
    app, window, bridge, problems, _engine = editor
    session = bridge.router.session
    page = session.page
    slot = next(s for s in page.slots.values() if s.product_id and s.node_by_role.get("price_reais"))
    name = slot.metadata["product_snapshot"]["name"]
    QMetaObject.invokeMethod(window, "openTalk", Qt.DirectConnection)
    _wait(app, 200)
    assert window.findChild(QObject, "talkPopup").property("visible")
    QMetaObject.invokeMethod(window, "sendTalk", Qt.DirectConnection, Q_ARG("QVariant", f"{name} a 66,60"), Q_ARG("QVariant", {}))
    _wait(app, 300)
    lines = window.property("talkLines")
    lines = lines.toVariant() if hasattr(lines, "toVariant") else lines
    assert lines[0]["ok"], lines
    shown = {p.node(s.node_by_role["price_reais"]).text for p in session.document.pages for s in p.slots.values() if s.product_id}
    assert "66" in shown
    bridge._run({"name": "undo"})
    QMetaObject.invokeMethod(window, "sendTalk", Qt.DirectConnection, Q_ARG("QVariant", "exporta em vídeo"), Q_ARG("QVariant", {}))
    _wait(app, 300)
    assert window.property("exportFormat") == "video" and window.findChild(QObject, "exportDialog").property("visible")
    window.findChild(QObject, "exportDialog").setProperty("visible", False)
    window.setProperty("exportFormat", "jpg")
    _wait(app, 200)
    assert not _errors(problems)


def test_product_dragged_to_a_thumbnail_or_the_background_adapts_the_pages(editor) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    app, window, bridge, problems, _engine = editor
    window.setProperty("showCheck", False)
    window.setProperty("studioSection", 0)
    bridge._run({"name": "apply_reference_promotion", "by_section": True, "model": "original"})
    session = bridge.router.session
    if len(session.document.pages) < 2:
        bridge._run({"name": "duplicate_page"})
    pages = [p for p in session.document.pages if p.metadata.get("assembly_id") and p.slots][-2:]
    first, second = pages
    counts = len(first.slots), len(second.slots)
    bridge._run({"name": "select_page", "page_id": first.id})
    _wait(app, 700)
    _drag_offer(app, window, session, second)
    first, second = (session.document.page(p.id) for p in pages)
    assert (len(first.slots), len(second.slots)) == (counts[0] - 1, counts[1] + 1)
    assert bridge.commands[-1]["name"] == "send_to_page"
    assert session.document.active_page_id == second.id
    bridge._run({"name": "undo"})
    _wait(app, 300)
    assert [len(session.document.page(p.id).slots) for p in pages] == list(counts)
    # Botões do item: tirar da página fecha o espaço.
    page = session.page
    slot = next(s for s in page.slots.values() if s.product_id)
    bridge.selectNodeAdvanced(slot.node_by_role["name"], False, False)
    _wait(app, 250)
    assert _item(window, "movePageButton").isVisible()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, "removeOfferButton")))
    _wait(app, 300)
    assert len(session.page.slots) == len(page.slots) - 1 or slot.id not in session.page.slots
    assert QPoint is not None and not _errors(problems)


def _drag_offer(app, window, session, target):
    """Arrasta a foto ou o nome de uma oferta da página aberta até a miniatura da outra página."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(window, "fitPage")
    _wait(app, 250)
    slot = next(s for s in session.page.slots.values() if s.product_id)
    start = _center(_item(window, f"sceneNode-{slot.node_by_role['name']}"))
    index = [p.id for p in session.document.pages].index(target.id)
    end = _center(_item(window, f"pageLayoutButton-{index}"))
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 13):
        QTest.mouseMove(window, start + QPoint((end.x() - start.x()) * step // 12, (end.y() - start.y()) * step // 12))
        app.processEvents()
    assert window.property("manipulating"), (start, end, window.width(), window.height(), window.property("zoom"))
    assert window.property("dragHoverPage") == target.id, (start, end, index)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
    _wait(app, 500)
