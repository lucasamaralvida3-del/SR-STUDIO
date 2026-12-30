from __future__ import annotations

"""Manda para a tela só o que mudou no encarte.

Mover um item mexe em uma peça, mas a tela recebia as oito páginas de novo. ``SceneUpdates`` guarda
o que já foi entregue e devolve a diferença; ``applySceneUpdate`` (GraphicsEditor.qml) junta com o
que a tela já tem. As peças iguais continuam sendo os mesmos objetos, então não são refeitas.

Formato: ``{"full": cena}`` ou ``{"set": {...}, "drop": [...], "editor": {...}, "editor_drop": [...],
"pages": [página, ...]}``, em que cada página é ``{"id"}`` (igual), ``{"id", "full"}`` ou
``{"id", "set", "nodes", "gone"}``.
"""

import json
import math
from typing import Any

from .model import plain_copy

# A tela troca a seleção sozinha entre uma entrega e outra: estes campos vão sempre.
ALWAYS = ("selection", "anchor_id")


def _changes(new: dict[str, Any], old: dict[str, Any], skip: tuple[str, ...] = ()) -> tuple[dict[str, Any], list[str]]:
    changed = {key: value for key, value in new.items()
               if key not in skip and (key not in old or type(old[key]) is not type(value) or old[key] != value)}
    return changed, [key for key in old if key not in new]


def _page_update(new: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
    if old is None:
        return {"id": new["id"], "full": new}
    if new is old:
        return {"id": new["id"]}
    changed, dropped = _changes(new, old, ("nodes",))
    nodes, before = new["nodes"], old["nodes"]
    fresh, gone = _changes(nodes, before)
    if dropped:
        return {"id": new["id"], "full": new}
    # Peças na mesma camada são desenhadas na ordem da lista: se a ordem mudou, a página vai inteira.
    if fresh or gone:
        kept = [key for key in before if key in nodes]
        if list(nodes) != kept + [key for key in nodes if key not in before]:
            return {"id": new["id"], "full": new}
    elif not changed:
        if list(nodes) == list(before):
            return {"id": new["id"]}
        return {"id": new["id"], "full": new}
    return {"id": new["id"], "set": changed, "nodes": fresh, "gone": gone}


class SceneUpdates:
    def __init__(self) -> None:
        self._sent: dict[str, Any] | None = None

    def reset(self) -> None:
        """A próxima entrega vai completa."""
        self._sent = None

    def turn_page(self, page_id: str, editor: dict[str, Any]) -> str:
        """Só trocou a página aberta: as peças já estão na tela, então nada é lido do encarte de novo.

        Devolve vazio quando a tela ainda não tem o encarte ou não conhece a página; aí vale o caminho comum.
        """
        sent = self._sent
        if sent is None or not isinstance(sent.get("editor"), dict) or page_id not in {page["id"] for page in sent["pages"]}:
            return ""
        known = {key: value for key, value in editor.items() if key in sent["editor"]}  # nem toda janela recebe todos os campos
        return self.pack({**sent, "active_page_id": page_id, "editor": {**sent["editor"], **known}})

    def pack(self, scene: dict[str, Any]) -> str:
        """``scene`` passa a ser guardada: quem chama não pode mexer nela depois."""
        if isinstance(scene.get("editor"), dict):
            # A lista de produtos é a mesma do projeto, que muda por dentro: sem cópia, a diferença se perderia.
            scene["editor"] = plain_copy(scene["editor"])
        old, self._sent = self._sent, scene
        if old is None or not isinstance(scene.get("editor"), dict):
            return _dumps({"full": scene})
        top, dropped = _changes(scene, old, ("pages", "editor"))
        editor, editor_dropped = _changes(scene["editor"], old.get("editor") or {})
        editor.update({key: scene["editor"][key] for key in ALWAYS if key in scene["editor"]})
        pages = {page["id"]: page for page in old.get("pages") or []}
        return _dumps({"set": top, "drop": dropped, "editor": editor, "editor_drop": editor_dropped,
                       "pages": [_page_update(page, pages.get(page["id"])) for page in scene["pages"]]})


def apply_update(scene: dict[str, Any] | None, raw: str) -> dict[str, Any]:
    """O mesmo que a tela faz, para conferir nos testes."""
    update = json.loads(raw)
    if "full" in update:
        return update["full"]
    assert scene is not None
    result = {key: value for key, value in {**scene, **update["set"]}.items() if key not in update["drop"]}
    result["editor"] = {key: value for key, value in {**scene["editor"], **update["editor"]}.items()
                        if key not in update["editor_drop"]}
    known = {page["id"]: page for page in scene["pages"]}
    pages = []
    for item in update["pages"]:
        old = known.get(item["id"])
        if "full" in item:
            pages.append(item["full"])
        elif "set" not in item:
            pages.append(old)
        else:
            nodes = {key: value for key, value in {**old["nodes"], **item["nodes"]}.items() if key not in item["gone"]}
            pages.append({**old, **item["set"], "nodes": nodes})
    result["pages"] = pages
    return result


def _dumps(value: Any) -> str:
    """Um número sem valor (infinito, "nan") em uma peça deixava a tela inteira sem conseguir ler o encarte."""
    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError:
        return json.dumps(_finite(value), ensure_ascii=False, separators=(",", ":"))


def _finite(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return 0.0 if isinstance(value, float) and not math.isfinite(value) else value


scene_json = _dumps
