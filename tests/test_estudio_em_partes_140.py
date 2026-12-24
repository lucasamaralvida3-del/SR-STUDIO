"""Beta 1.40: a tela do Estúdio em peças, sem mudar nada do que ela faz."""
from __future__ import annotations

import re

from studio_qml import PARTS, QML, editor_source
from test_photo_direct_editing import _errors, _wait, editor  # noqa: F401


def test_every_part_is_used_exactly_once() -> None:
    texts = {path.stem: path.read_text(encoding="utf-8") for path in QML.glob("*.qml")}
    for name in PARTS:
        places = [stem for stem, text in texts.items() if stem != name and re.search(rf"^ *(?:\w+: )?{name} \{{", text, re.M)]
        assert len(places) == 1 and places[0] in ("GraphicsEditor", *PARTS), (name, places)
    whole = editor_source()
    assert not re.search(rf"\b({'|'.join(PARTS)}) \{{", whole)  # todas voltaram para o lugar
    assert whole.count("{") == whole.count("}")


def test_names_kept_inside_the_parts_reach_the_window(editor) -> None:  # noqa: F811
    """As funções da janela chamam estes itens pelo nome; sem o atalho elas falhariam caladas."""
    from PySide6.QtQml import QQmlExpression
    app, window, _bridge, problems, engine = editor
    text = (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")
    names = re.findall(r"^    property alias (\w+): (\w+)\.\1$", text, re.M)
    assert len(names) == 18
    for name, _part in names:
        ask = QQmlExpression(engine.contextForObject(window), window, f"window.{name} !== null && window.{name} !== undefined && {name} === window.{name}")
        assert ask.evaluate() in (True, (True, False)) and not ask.hasError(), name
    for section in (1, 2, 3, 4, 5, 6, 0):  # abre cada aba (a da TV tem os testes dela): ligação quebrada vira aviso do Qt
        window.setProperty("studioSection", section)
        _wait(app, 60)
    assert not _errors(problems)
