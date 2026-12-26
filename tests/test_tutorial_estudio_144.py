"""Beta 1.44: tutorial do Estúdio de Encartes, na primeira vez da pessoa neste PC."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image

from srstudio import access
from srstudio.tutorial_seen import SeenTutorial

QML = Path(access.__file__).parent / "graphics2" / "qml"
SOURCE = (QML / "StudioTutorial.qml").read_text(encoding="utf-8")
STEPS = re.findall(r'\{"id": "(\w+)", "art": "([\w-]+)", "tone": "(#\w{6})"(?:, "target": "(\w+)")?', SOURCE)


def test_every_step_has_a_picture_and_a_place_on_the_screen() -> None:
    assert [step[0] for step in STEPS][:8] == ["ola", "planilha", "gerar", "categoria", "ajustar", "paginas", "conferir", "exportar"]
    parts = "\n".join(path.read_text(encoding="utf-8") for path in QML.glob("*.qml") if path.name != "StudioTutorial.qml")
    for name, art, _tone, target in STEPS:
        with Image.open(QML / "tutorial" / f"{art}.webp") as picture:
            assert picture.size == (880, 280), name
        assert not target or f'objectName: "{target}"' in parts or target.startswith("rail_") and 'objectName: "rail_" + modelData.section' in parts, name
    assert {path.stem for path in (QML / "tutorial").glob("*.webp")} == {step[1] for step in STEPS}


def test_words_match_the_buttons_of_the_studio() -> None:
    parts = "\n".join(path.read_text(encoding="utf-8") for path in QML.glob("*.qml") if path.name != "StudioTutorial.qml")
    for label in ("Montar automaticamente", "Separar por categoria", "Trocar encarte", "Montar encarte", "Conferir", "Exportar", "Compartilhar com o app", "Abrir encarte salvo", "Planilha mudou", "Pedir"):
        assert f'"{label}' in parts, label
    for label in ("Montar automaticamente", "Trocar encarte", "Montar encarte", "Compartilhar com o app", "Abrir encarte salvo"):
        assert label in SOURCE, label


def test_the_two_tutorials_share_the_file_without_erasing_each_other(tmp_path) -> None:
    door = access.Door(tmp_path / "acesso.json")
    door.remember(access.Person("lucas", "Lucas", "owner"), "1234")
    program, studio = SeenTutorial(door), SeenTutorial(door, key="studio")
    door.remember(access.Person("ana", "Ana", "operator"), "1234")
    assert program.pending("ana") and studio.pending("ana") and not studio.pending("lucas") and not studio.pending("")
    studio.done("ana")
    program.done("bia")  # o programa estava aberto quando o Estúdio gravou
    assert json.loads(program.path.read_text(encoding="utf-8")) == {"seen": ["bia", "lucas"], "studio": ["ana", "lucas"]}
    assert SeenTutorial(door).pending("ana") and not SeenTutorial(door, key="studio").pending("ana")


def test_coming_from_143_only_new_people_see_the_studio_tutorial(tmp_path) -> None:
    door = access.Door(tmp_path / "acesso.json")
    door.remember(access.Person("lucas", "Lucas", "owner"), "1234")
    (tmp_path / "tutorial.json").write_text('{"seen": ["lucas"]}', encoding="utf-8")
    studio = SeenTutorial(door, key="studio")
    assert not studio.pending("lucas") and studio.pending("ana")
    assert not SeenTutorial(door).pending("lucas")


def test_help_reopens_it_and_the_program_prepares_the_list_before_login() -> None:
    help_text = (QML / "StudioHelp.qml").read_text(encoding="utf-8")
    assert '"Ver o tutorial"' in help_text and "help.tutorialAsked()" in help_text
    assert "onTutorialAsked: studioTutorial.start(true)" in (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")
    program = (QML.parents[1] / "app" / "turbo_posters.py").read_text(encoding="utf-8")
    assert program.index('SeenTutorial(self._door, key="studio")') < program.index("self._ask_who()")
