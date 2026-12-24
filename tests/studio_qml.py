"""O texto da tela do Estúdio inteira: GraphicsEditor.qml com as peças dele no lugar onde aparecem (Beta 1.40).

Os testes que procuram um trecho da tela leem daqui; assim não importa em qual arquivo ele mora.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / "src" / "srstudio" / "graphics2" / "qml"
PARTS = ("ProductsPanel", "ProductPhotosPanel", "LayoutsPanel", "SlotsPanel", "GroundPanel", "StudioSidebar", "SceneNodeItem", "SlotOverlay",
         "SelectionOverlay", "QuickBar", "StudioWorkspace", "AdvancedPanel", "PagesBar")
_PLACE = re.compile(rf"^( *)(\w+: )?({'|'.join(PARTS)}) \{{(?: id: \w+ )?\}}$", re.M)
_SHARED = re.compile(r"^    // (?:Usados pelo resto do Estúdio|Peças da tela que ficam em outros).*\n(?:    property alias \w+: [\w.]+\n)+", re.M)


@lru_cache(maxsize=1)
def editor_source() -> str:
    def put(match: re.Match) -> str:
        indent, role, name = match.groups()
        text = (QML / f"{name}.qml").read_text(encoding="utf-8").rstrip("\n")
        lines = _open(_SHARED.sub("", text[re.search(r"^[A-Z][\w.]* \{$", text, re.M).start():])).split("\n")
        lines[0] = (role or "") + lines[0]
        return "\n".join(indent + line if line else "" for line in lines)

    def _open(text: str) -> str:
        return _PLACE.sub(put, text)

    return _open(_SHARED.sub("", (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")))
