"""Beta 1.37: escolher o encarte por tipo, com miniatura, em Montar encarte."""
from __future__ import annotations

import json

import pytest

from srstudio.graphics2 import flyer_themes, layout_memory
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.layout_memory import learned_campaigns
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.reference_flyers import CAMPAIGN_STYLE
from test_photo_direct_editing import _center, _errors, _item, _wait, editor  # noqa: F401


@pytest.fixture(autouse=True)
def _no_choice_remembered_from_before(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _products(*titles: str) -> list[dict]:
    return [{"id": f"{n}-{i}", "code": f"{n}{i}", "name": f"PRODUTO {n} MARCA{i}", "price": 2.5 + i, "unit": "UN",
             "metadata": {"section": title, "section_number": n} if len(titles) > 1 else {}}
            for n, title in enumerate(titles) for i in range(5)]


def test_every_flyer_has_a_type_and_a_picture() -> None:
    themes = flyer_themes.flyer_themes()
    ids = [row["id"] for row in themes]
    assert len(ids) == len(set(ids)) and set(ids) == set(CAMPAIGN_STYLE) | set(learned_campaigns())
    placed = {row[0] for rows in flyer_themes.THEMES.values() for row in rows}
    builtin = set(ids) - layout_memory.own_style_ids()
    assert placed == builtin, "encarte novo: diga o tipo dele em flyer_themes.THEMES"
    assert all(row["picture"] and row["name"] and row["tag"] for row in themes)
    # Mesmo nome e mesma etiqueta no mesmo tipo não dá para distinguir.
    assert len({(row["group"], row["name"], row["tag"]) for row in themes}) == len(themes)


def test_types_come_together_and_christmas_stays_in_each_theme() -> None:
    themes = flyer_themes.flyer_themes()
    groups = [row["group"] for row in themes]
    assert groups == sorted(groups, key=list(dict.fromkeys(groups)).index)
    where = {row["id"]: (row["group"], row["tag"]) for row in themes}
    assert where["quinta-file-natal"] == ("Quinta Filé", "Natal")
    assert where["hortifruti-natal"] == ("Terça Verde", "Natal")
    assert where["terca-verde"] == ("Terça Verde", "Novo") and where["terca-verde-hortifruti"] == ("Terça Verde", "Antigo")


def test_flyer_without_a_type_and_own_styles_are_never_lost(monkeypatch) -> None:
    from srstudio.graphics2 import campaign_change
    rows = [{"id": key, "label": key, "preview": "file:///x.webp", "seal": "", "box": [0, 0, 0, 0]} for key in ("tema-novo-natal", "meu", "limpeza")]
    monkeypatch.setattr(campaign_change, "campaign_gallery", lambda: rows)
    monkeypatch.setattr(layout_memory, "own_style_ids", lambda: {"meu"})
    assert [(row["id"], row["group"], row["tag"]) for row in flyer_themes.flyer_themes()] == [
        ("limpeza", "Limpeza", "Antigo"), ("tema-novo-natal", "Outros", "Natal"), ("meu", "Meus estilos", "Seu")]


@pytest.mark.parametrize("titles", [("",), ("OFERTAS DA LIMPEZA", "OFERTA DAS CERVEJAS")])
def test_the_preview_carries_the_themes_once(titles) -> None:
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = _products(*titles)
    payload = GraphicsCommandRouter(session).dispatch({"name": "preview_reference_promotion"}).payload
    assert {row["id"] for row in payload["themes"]} == {row["id"] for row in payload["campaigns"]}
    assert all("themes" not in part for part in payload.get("sections", []))


def _open(editor, *titles):  # noqa: F811
    from PySide6.QtCore import QMetaObject, QObject
    app, window, bridge, problems, _engine = editor
    window.resize(1600, 950)
    bridge.router.session.document.metadata["products"] = _products(*titles)
    bridge.commands.clear()
    problems.clear()
    QMetaObject.invokeMethod(window, "previewAutoPromotion")
    _wait(app, 500)
    return app, window, bridge, problems, window.findChild(QObject, "autoPromotionDialog"), window.findChild(QObject, "themePicker")


def _click(app, window, name: str) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, name)))
    _wait(app, 300)


def _names(picker) -> list[str]:
    value = picker.property("shown")
    return [row["id"] for row in (value.toVariant() if hasattr(value, "toVariant") else value)]


def test_one_section_changes_its_flyer_by_the_picture(editor) -> None:  # noqa: F811
    from PySide6.QtCore import QMetaObject
    app, window, bridge, problems, dialog, picker = _open(editor, "OFERTAS DA LIMPEZA", "OFERTA DAS CERVEJAS")
    _click(app, window, "changeTheme_" + str(_sections(window)[1]["key"]))
    assert dialog.property("picking") and picker.property("title") == "Encarte para Cervejas"
    assert picker.property("group") == "Bebidas"  # abre no tipo do encarte em uso
    _click(app, window, "themeGroup_Terça Verde")
    assert _names(picker) == ["terca-verde", "ofertas-hortifruti", "terca-verde-ano-novo", "ofertas-hortifruti-ano-novo", "hortifruti-natal", "terca-verde-hortifruti"]
    _click(app, window, "theme_hortifruti-natal")
    assert dialog.property("visible") and not dialog.property("picking")
    QMetaObject.invokeMethod(window, "confirmAutoPromotion")
    _wait(app, 300)
    QMetaObject.invokeMethod(dialog, "close")
    _wait(app, 200)
    command = next(c for c in bridge.commands if c["name"] == "apply_reference_promotion")
    first, second = command["sections"]
    assert not first["remember"] and second["campaign_id"] == "hortifruti-natal" and second["remember"]
    assert not _errors(problems)


def _sections(window) -> list[dict]:
    value = window.property("autoSections")
    return value.toVariant() if hasattr(value, "toVariant") else value


def test_search_and_going_back_keep_the_choice(editor) -> None:  # noqa: F811
    from PySide6.QtCore import QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest
    app, window, _bridge, problems, dialog, picker = _open(editor, "")
    before = window.property("autoCampaign")
    _click(app, window, "changeTheme_")
    window.findChild(QObject, "themeSearch").setProperty("text", "cafe natal")
    _wait(app, 200)
    assert _names(picker) == ["quarta-cafe-natal", "cafe-natal"]
    window.findChild(QObject, "themeSearch").setProperty("text", "xyz")
    _wait(app, 200)
    assert window.findChild(QObject, "themeEmpty").property("visible")
    QTest.keyClick(window, Qt.Key_Escape)  # volta para a janela, sem fechar
    _wait(app, 300)
    assert dialog.property("visible") and not dialog.property("picking") and window.property("autoCampaign") == before
    _click(app, window, "changeTheme_")
    _click(app, window, "themeGroup_Quinta Filé")
    _click(app, window, "theme_quinta-file")
    assert window.property("autoCampaign") == "quinta-file"
    QMetaObject.invokeMethod(dialog, "close")
    _wait(app, 200)
    assert not _errors(problems), json.dumps(problems)


@pytest.mark.parametrize("size", [(1600, 950), (1100, 680)])
def test_the_window_fits_and_category_choice_is_in_sight(editor, size) -> None:  # noqa: F811
    from PySide6.QtCore import QMetaObject
    app, window, _bridge, problems, dialog, _picker = _open(editor, *[f"OFERTAS GRUPO {n}" for n in range(6)])
    window.resize(*size)
    _wait(app, 300)
    assert dialog.property("width") <= window.width() and dialog.property("height") <= window.height()
    assert _item(window, "autoCategoryDialogChoice").isVisible()
    assert _item(window, "cardConfirm").isVisible()
    _click(app, window, "cardCancel")
    QMetaObject.invokeMethod(dialog, "close")
    window.resize(1600, 950)
    _wait(app, 200)
    assert not _errors(problems)
