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

        @Slot(int)
        def saveProductSidebarWidth(self, _width: int) -> None:
            pass

        @Slot(str, bool, bool)
        def selectNodeAdvanced(self, node_id: str, additive: bool, toggle: bool) -> None:
            self._run({"name": "select", "node_id": node_id, "additive": additive, "toggle": toggle,
                       "semantic": True, "semantic_scope": "auto"})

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


def test_library_tabs_show_thumbnails_and_insert(editor) -> None:
    app, window, bridge, _problems, _engine = editor
    for section, name, at_least in ((1, "slotLibraryGrid", 30), (2, "layoutLibraryGrid", 100)):
        window.setProperty("studioSection", section)
        _wait(app, 500)
        grid = _item(window, name)
        assert grid.property("count") >= at_least
        shown = [item for item in _walk(grid) if "QQuickImage" in item.metaObject().className()]
        assert shown and all(int(item.property("status").value if hasattr(item.property("status"), "value")
                                 else item.property("status")) == 1 for item in shown[:4])
    window.setProperty("studioSection", 0)


def test_editor_has_no_qml_errors(editor) -> None:
    app, _window, _bridge, problems, _engine = editor
    _wait(app, 600)
    assert not [text for text in problems if ("Error" in text or "undefined" in text) and "of null" not in text], problems
