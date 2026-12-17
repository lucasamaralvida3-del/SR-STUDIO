from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4
import copy
import json
import math

from .drop_target import find_drop_target
from .geometry import SnapEngine, SnapSettings
from .id_repair import repair_legacy_cross_page_ids
from .image_replace import replace_image_source
from .import_bridge import CanvaBindingService
from .model import GraphicsNode, NodeKind, Transform, _id
from .operations import GraphicsSession
from .semantic_blocks import semantic_block, semantic_member_ids, semantic_owner
from .smart_slot_manual import (
    mark_slot_non_product,
    merge_slot_manually,
    restore_auto_slot_bounds,
    set_manual_slot_bounds,
    snap_bounds_to_grid,
)


@dataclass(slots=True)
class CommandResult:
    ok: bool
    changed: bool = False
    message: str = ""
    payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "changed": self.changed, "message": self.message, "payload": self.payload or {}}


class GraphicsCommandRouter:
    """Contrato de comandos único para UI, atalhos, SR IA e automações."""

    def __init__(self, session: GraphicsSession) -> None:
        self.session = session
        # Open-time migration is deliberately outside the undo stack.
        self.integrity_repair = repair_legacy_cross_page_ids(self.session.document)
        from .flyer_check import remember_sheet_values
        from .sheet_sections import adopt_studio_sheet
        adopt_studio_sheet(self.session.document)
        remember_sheet_values(self.session.document.metadata.get("products") or [])
        # Non-destructive Beta63 -> Beta64 compatibility: old Individual
        # sheets kept a visible repeated PNG without any explicit user choice.
        # Keep the node/asset for the context-menu toggle, just hide the copy.
        for old_page in self.session.document.pages:
            for slot in old_page.slots.values():
                if slot.metadata.get("preset_id") != "individual-beta44" or "image_count" in slot.metadata:
                    continue
                slot.metadata["image_count"] = 1
                duplicate = old_page.node(str(slot.metadata.get("image_repeat_node_id") or ""))
                if duplicate is not None:
                    duplicate.visible = False
        self.snap = SnapSettings()
        self._clipboard: dict[str, Any] | None = None
        self._campaign_assets_cache: list[dict] | None = None

    def payload(self) -> dict[str, Any]:
        from .auto_promotion import HighlightStore
        scene = self.session.document.to_dict()
        # A lista que espera decisão não é desenhada: a tela só precisa saber que ela existe.
        scene["metadata"] = {key: value for key, value in scene["metadata"].items() if key != "pending_products"}
        page = self.session.page
        selected = set(self.session.selection)
        page_index = [item["id"] for item in scene["pages"]].index(page.id)
        for node in scene["pages"][page_index]["nodes"].values():
            node["selected"] = node["id"] in selected
        scene["editor"] = {
            "selection": sorted(selected),
            "anchor_id": self.session.anchor_id or "",
            "sheet_waiting": bool(self.session.document.metadata.get("pending_products")),
            "can_undo": self.session.history.can_undo,
            "can_redo": self.session.history.can_redo,
            "undo_label": self.session.history.undo_label,
            "redo_label": self.session.history.redo_label,
            "clipboard_available": bool(self._clipboard),
            "snap": asdict(self.snap),
            "products": list(self.session.document.metadata.get("products") or []),
            "highlighted_product_ids": sorted(HighlightStore().codes()),
            "inactive_product_codes": sorted(set(self.session.document.metadata.get("inactive_product_codes") or [])),
            "integrity_repair": self.integrity_repair.to_dict(),
        }
        if self._campaign_assets_cache is None:
            from .campaign_asset_library import list_campaign_assets
            self._campaign_assets_cache = list_campaign_assets()
        scene["editor"]["campaign_assets"] = list(self._campaign_assets_cache)
        from .flyer_gallery import gallery_items
        scene["editor"]["flyer_gallery"] = [
            {key: item[key] for key in ("id", "kind", "name", "preview_url")} for item in gallery_items()]
        return scene

    def _panel(self, name: str, command: dict[str, Any]) -> CommandResult:
        """Aba TV: cada escolha é uma ação que dá para desfazer."""
        from . import tv_plan as plan
        session, key = self.session, str(command.get("key") or "")
        actions = {
            "tv_set": lambda: plan.set_options(session, dict(command.get("values") or {})),
            "tv_lead": lambda: plan.make_lead(session, key),
            "tv_giant": lambda: plan.set_giant(session, key, bool(command.get("on", True))),
            "tv_duel": lambda: plan.set_duel(session, key, bool(command.get("on", True))),
            "tv_hide": lambda: plan.hide(session, key),
            "tv_show": lambda: plan.show(session, key),
            "tv_swap": lambda: plan.swap(session, key, str(command.get("other") or "")),
            "tv_move": lambda: plan.move(session, key, int(command.get("screen") or 0)),
            "tv_reset": lambda: plan.reset(session, everything=bool(command.get("everything"))),
        }
        if name not in actions:
            return CommandResult(False, False, "Comando do painel desconhecido.")
        try:
            return CommandResult(True, True, actions[name]())
        except ValueError as exc:
            return CommandResult(False, False, str(exc))

    def dispatch_json(self, raw: str, *, include_scene_payload: bool = True) -> str:
        try:
            command = json.loads(raw)
            if not isinstance(command, dict):
                raise ValueError("Comando JSON deve ser um objeto.")
            result = self.dispatch(command)
        except Exception as exc:
            result = CommandResult(False, False, f"Erro: {exc}")
        # QML already receives sceneJson through sceneChanged. Serializing the full
        # document again into every command response doubles release-path work and
        # used to discard command-specific payloads such as Smart Slot bounds.
        if include_scene_payload:
            result.payload = self.payload()
        return json.dumps(result.to_dict(), ensure_ascii=False, separators=(",", ":"))

    def _promotion_by_section(self, command: dict[str, Any], name: str, sections: list[dict[str, Any]]) -> CommandResult:
        """Um grupo de páginas por enunciado da planilha, cada um com o seu fundo."""
        if name == "preview_reference_promotion":
            whole = self.dispatch({**command, "_section": ""})
            if not whole.ok:
                return whole
            rows = []
            for section in sections:
                part = self.dispatch({"name": name, "_section": section["key"]})
                if not part.ok:  # todos os produtos deste enunciado estão inativos
                    continue
                shared = {"campaigns", "previews", "cities", "models", "layout_sources"}
                rows.append({**{key: value for key, value in part.payload.items() if key not in shared},
                             "key": section["key"], "title": section["title"], "label": section["label"],
                             "count": part.payload["total"]})
            whole.payload["sections"] = rows
            return whole
        chosen = {str(item.get("key")): item for item in command.get("sections") or [] if isinstance(item, dict)}
        page_ids: list[str] = []
        missing: list[str] = []
        with self.session.transaction("Montar encarte por enunciado"):
            assembly = uuid4().hex
            for section in sections:
                option = chosen.get(section["key"], {})
                part = self.dispatch({**command, "by_section": False, "_section": section["key"], "_assembly": assembly,
                                      "campaign_id": str(option.get("campaign_id") or ""),
                                      "remember_campaign": bool(option.get("remember"))})
                if part.ok:
                    page_ids += part.payload["page_ids"]
                    missing += part.payload["missing_price"]
                elif "Nenhum produto ativo" not in part.message:
                    raise ValueError(f"{section['label']}: {part.message}")
            if not page_ids:
                raise ValueError("Nenhum produto ativo para a montagem automática.")
            self.session.document.active_page_id = page_ids[0]
            self.session.clear_selection()
        message = f"Encarte montado: {len(page_ids)} páginas em {len(sections)} enunciados."
        if missing:
            message += f" ATENÇÃO: {len(missing)} produto(s) sem preço."
        return CommandResult(True, True, message, {"page_ids": page_ids, "missing_price": missing})

    def _release_other_slots(self, target) -> int:
        """O produto arrastado sai do slot em que estava, dentro do mesmo encarte."""
        from .reference_flyers import is_reference_slot, release_reference_slot
        product_id = str(target.product_id or "")
        current = self.session.page
        assembly = str(current.metadata.get("assembly_id") or "")
        count = 0
        for page in self.session.document.pages:
            if page is not current and not (assembly and page.metadata.get("assembly_id") == assembly):
                continue
            for slot in page.slots.values():
                if slot.id != target.id and slot.product_id == product_id and product_id and not slot.locked \
                        and is_reference_slot(slot):
                    release_reference_slot(self.session, page, slot)
                    count += 1
        return count

    def dispatch(self, command: dict[str, Any]) -> CommandResult:
        name = str(command.get("name") or "").strip().lower()
        if not name:
            return CommandResult(False, False, "Comando vazio.")
        try:
            if name == "select":
                node_id = str(command.get("node_id") or "")
                if not node_id:
                    return CommandResult(False, False, "node_id ausente.")
                if self.session.page.node(node_id) is None:
                    return CommandResult(False, False, "Elemento inexistente.")
                semantic = bool(command.get("semantic", False))
                scope = str(command.get("semantic_scope") or ("auto" if semantic else "node")).lower()
                node_ids, block_id = self._selection_target(node_id, scope)
                self._apply_selection(
                    node_ids,
                    anchor_id=node_id,
                    additive=bool(command.get("additive", False)),
                    toggle=bool(command.get("toggle", False)),
                )
                block = semantic_block(self.session.page, block_id) if block_id else None
                kind = str(block.get("kind") or "") if block else ""
                message = "PriceBlock selecionado." if kind == "price_block" else "ProductCard selecionado." if kind == "product_card" else "Seleção atualizada."
                return CommandResult(
                    True,
                    False,
                    message,
                    {"selection": sorted(self.session.selection), "semantic_block_id": block_id, "semantic_kind": kind},
                )
            if name == "clear_selection":
                self.session.clear_selection()
                return CommandResult(True, False, "Seleção limpa.")
            if name == "move":
                dx = float(command.get("dx") or 0); dy = float(command.get("dy") or 0)
                if not self.session.selection:
                    return CommandResult(True, False, "Nada selecionado.")
                if bool(command.get("snap", True)):
                    result = SnapEngine.snap_move(self.session.page, self.session.selection, dx, dy, zoom=float(command.get("zoom") or 1.0), settings=self.snap)
                    dx, dy = result.dx, result.dy
                    guides = {"x": result.guide_x, "y": result.guide_y, "source_x": result.source_x, "source_y": result.source_y}
                else:
                    guides = {}
                self.session.move_selected(dx, dy, clamp=bool(command.get("clamp", False)))
                return CommandResult(True, bool(dx or dy), "Elementos movidos.", {"guides": guides})
            if name == "resize":
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                if not node_id:
                    return CommandResult(False, False, "Nenhum elemento selecionado.")
                if self.session.page.node(node_id) is None:
                    return CommandResult(False, False, "Elemento inexistente.")
                self.session.resize_node(node_id, x=_optional_float(command, "x"), y=_optional_float(command, "y"), width=_optional_float(command, "width"), height=_optional_float(command, "height"), min_size=float(command.get("min_size") or 1.0))
                return CommandResult(True, True, "Elemento redimensionado.")
            if name == "resize_handle":
                return self._resize_handle(command)
            if name == "rotate":
                self.session.rotate_selected(float(command.get("angle") or 0), relative=bool(command.get("relative", False)), snap=_optional_float(command, "snap"))
                return CommandResult(True, bool(self.session.selection), "Rotação aplicada.")
            if name == "opacity":
                self.session.set_opacity(float(command.get("value", 1.0)))
                return CommandResult(True, bool(self.session.selection), "Opacidade atualizada.")
            if name == "lock":
                self.session.lock_selected(bool(command.get("value", True)))
                return CommandResult(True, bool(self.session.selection), "Bloqueio atualizado.")
            if name == "hide":
                self.session.hide_selected(bool(command.get("value", True)))
                return CommandResult(True, bool(self.session.selection), "Visibilidade atualizada.")
            if name == "layer":
                self.session.layer_selected(str(command.get("mode") or "front"))
                return CommandResult(True, bool(self.session.selection), "Camada atualizada.")
            if name == "align":
                self.session.align_selected(str(command.get("mode") or "left"))
                return CommandResult(True, len(self.session.selection) >= 2, "Alinhamento aplicado.")
            if name == "distribute":
                self.session.distribute_selected(str(command.get("axis") or "horizontal"))
                return CommandResult(True, len(self.session.selection) >= 3, "Distribuição aplicada.")
            if name == "group":
                group_id = self.session.group_selected(str(command.get("name_value") or "Grupo"))
                return CommandResult(True, bool(group_id), "Elementos agrupados." if group_id else "Selecione dois ou mais elementos.", {"group_id": group_id})
            if name == "ungroup":
                count = self.session.ungroup_selected()
                return CommandResult(True, count > 0, "Grupo desfeito." if count else "Nenhum grupo selecionado.", {"count": count})
            if name == "duplicate":
                created, slot_ids = self._duplicate_selected_with_semantics(
                    20.0 if command.get("dx") in (None, "") else float(command["dx"]),
                    20.0 if command.get("dy") in (None, "") else float(command["dy"]),
                )
                return CommandResult(
                    True,
                    bool(created),
                    "Elementos duplicados." if created else "Nada para duplicar.",
                    {"node_ids": created, "slot_ids": slot_ids},
                )
            if name == "copy":
                count = self._copy_selection()
                return CommandResult(
                    True,
                    False,
                    f"{count} elemento(s) copiado(s)." if count else "Nada selecionado para copiar.",
                    {"count": count, "clipboard_available": bool(self._clipboard)},
                )
            if name == "paste":
                if not self._clipboard:
                    return CommandResult(False, False, "A área de transferência está vazia.")
                dx = 20.0 if command.get("dx") in (None, "") else float(command["dx"])
                dy = 20.0 if command.get("dy") in (None, "") else float(command["dy"])
                created, slot_ids = self._paste_clipboard(dx, dy)
                return CommandResult(
                    True,
                    bool(created),
                    "Elementos colados." if created else "Nada para colar.",
                    {"node_ids": created, "slot_ids": slot_ids},
                )
            if name == "delete":
                count = self.session.delete_selected()
                return CommandResult(True, count > 0, "Elementos excluídos." if count else "Nada selecionado.", {"count": count})
            if name == "edit_text":
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                self.session.set_text(node_id, str(command.get("text") or ""))
                return CommandResult(True, bool(node_id), "Texto atualizado.")
            if name == "add_text":
                node = self.session.add_text(str(command.get("text") or "Texto"), x=float(command.get("x") or 0), y=float(command.get("y") or 0), width=float(command.get("width") or 220), height=float(command.get("height") or 60), name=str(command.get("name_value") or "Texto"))
                return CommandResult(True, True, "Texto adicionado.", {"node_id": node.id})
            if name == "add_rect":
                node = GraphicsNode(kind=NodeKind.RECT, name=str(command.get("name_value") or "Retângulo"), transform=Transform(x=float(command.get("x") or 0), y=float(command.get("y") or 0), width=float(command.get("width") or 180), height=float(command.get("height") or 120)), style={"fill": str(command.get("fill") or "#FFFFFF"), "stroke": str(command.get("stroke") or "transparent"), "stroke_width": float(command.get("stroke_width") or 0), "radius": float(command.get("radius") or 0)})
                self.session.add_node(node, label="Adicionar forma")
                return CommandResult(True, True, "Forma adicionada.", {"node_id": node.id})
            if name == "crop":
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                node = self.session.page.node(node_id)
                if node is None or node.kind not in {NodeKind.IMAGE, NodeKind.BACKGROUND}:
                    return CommandResult(False, False, "Selecione uma imagem editável.")
                if self.session.effective_locked(node_id):
                    return CommandResult(False, False, "A imagem está bloqueada.")
                self.session.set_image_crop(
                    node_id,
                    fit=str(command["fit"]) if "fit" in command else None,
                    focus_x=_optional_float(command, "focus_x"),
                    focus_y=_optional_float(command, "focus_y"),
                    zoom=_optional_float(command, "zoom"),
                    flip_x=_optional_bool(command, "flip_x"),
                    flip_y=_optional_bool(command, "flip_y"),
                    crop_left=_optional_float(command, "crop_left"),
                    crop_top=_optional_float(command, "crop_top"),
                    crop_right=_optional_float(command, "crop_right"),
                    crop_bottom=_optional_float(command, "crop_bottom"),
                    crop_reset=bool(command.get("crop_reset", False)),
                )
                return CommandResult(True, True, "Enquadramento e crop atualizados.", {"node_id": node_id})
            if name == "replace_image":
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                if not node_id:
                    return CommandResult(False, False, "Nenhuma imagem selecionada.")
                with self.session.transaction("Substituir imagem"):
                    replacement = replace_image_source(
                        self.session,
                        node_id,
                        str(command.get("source") or ""),
                    )
                    from .direct_edit import refit_replaced_photo
                    refit_replaced_photo(self.session, node_id)
                return CommandResult(
                    True,
                    True,
                    "Imagem substituída.",
                    {
                        "node_id": replacement.node_id,
                        "asset_id": replacement.asset_id,
                        "source": replacement.source,
                        "reused_asset": replacement.reused_asset,
                    },
                )
            if name in {"add_page", "duplicate_page"}:
                page_id = self.session.add_page(name=str(command.get("name_value") or "") or None, duplicate_active=name == "duplicate_page")
                return CommandResult(True, True, "Página criada.", {"page_id": page_id})
            if name == "select_page":
                page_id = str(command.get("page_id") or "")
                if self.session.document.page(page_id) is None:
                    return CommandResult(False, False, "Página inexistente.")
                self.session.document.active_page_id = page_id; self.session.clear_selection()
                return CommandResult(True, False, "Página selecionada.")
            if name == "delete_page":
                document = self.session.document
                if len(document.pages) <= 1:
                    return CommandResult(False, False, "O projeto precisa manter pelo menos uma página.")
                page_id = str(command.get("page_id") or document.active_page_id or "")
                page_index = next((index for index, page in enumerate(document.pages) if page.id == page_id), -1)
                if page_index < 0:
                    return CommandResult(False, False, "Página inexistente.")
                with self.session.transaction("Excluir página"):
                    document.pages.pop(page_index)
                    if document.active_page_id == page_id:
                        next_index = min(page_index, len(document.pages) - 1)
                        document.active_page_id = document.pages[next_index].id
                self.session.clear_selection()
                return CommandResult(
                    True,
                    True,
                    "Página excluída.",
                    {
                        "page_id": page_id,
                        "active_page_id": document.active_page_id,
                        "page_ids": [page.id for page in document.pages],
                    },
                )
            if name == "reorder_page":
                document = self.session.document
                pages = document.pages
                if len(pages) < 2:
                    return CommandResult(True, False, "Há somente uma página.")
                page_id = str(command.get("page_id") or document.active_page_id or "")
                current_index = next((index for index, item in enumerate(pages) if item.id == page_id), -1)
                if current_index < 0:
                    return CommandResult(False, False, "Página inexistente.")
                mode = str(command.get("mode") or "").strip().lower()
                if "target_index" in command or "index" in command:
                    raw_index = command.get("target_index", command.get("index"))
                    target_index = int(raw_index)
                elif mode in {"previous", "prev", "left", "up"}:
                    target_index = current_index - 1
                elif mode in {"next", "right", "down"}:
                    target_index = current_index + 1
                elif mode == "first":
                    target_index = 0
                elif mode == "last":
                    target_index = len(pages) - 1
                else:
                    return CommandResult(False, False, "Informe mode ou target_index para reordenar a página.")
                target_index = max(0, min(len(pages) - 1, target_index))
                if target_index == current_index:
                    return CommandResult(True, False, "Página já está nessa posição.", {"page_id": page_id, "index": current_index})
                with self.session.transaction("Reordenar página"):
                    page = pages.pop(current_index)
                    pages.insert(target_index, page)
                    document.active_page_id = page_id
                return CommandResult(
                    True,
                    True,
                    "Página reordenada.",
                    {"page_id": page_id, "index": target_index, "page_ids": [item.id for item in pages]},
                )
            if name == "add_guide":
                axis = str(command.get("axis") or "x").lower(); value = float(command.get("value") or 0)
                with self.session.transaction("Adicionar guia"):
                    target = self.session.page.guides_x if axis in {"x", "v", "vertical"} else self.session.page.guides_y
                    if value not in target:
                        target.append(value); target.sort()
                return CommandResult(True, True, "Guia adicionada.")
            if name == "remove_guide":
                axis = str(command.get("axis") or "x").lower(); value = float(command.get("value") or 0); tolerance = float(command.get("tolerance") or 0.5); changed = False
                with self.session.transaction("Remover guia"):
                    target = self.session.page.guides_x if axis in {"x", "v", "vertical"} else self.session.page.guides_y
                    match = next((item for item in target if abs(item - value) <= tolerance), None)
                    if match is not None:
                        target.remove(match); changed = True
                return CommandResult(True, changed, "Guia removida." if changed else "Guia não encontrada.")
            if name == "set_snap":
                for key in ("enabled", "snap_page", "snap_objects", "snap_guides", "grid_enabled"):
                    if key in command:
                        setattr(self.snap, key, bool(command[key]))
                if "grid_spacing" in command:
                    self.snap.grid_spacing = max(0.1, float(command["grid_spacing"]))
                if "tolerance_screen_px" in command:
                    self.snap.tolerance_screen_px = max(0.1, float(command["tolerance_screen_px"]))
                return CommandResult(True, False, "Snap atualizado.", {"snap": asdict(self.snap)})
            if name == "add_item_slot":
                from .item_slots import create_item_slot
                preset_id = str(command.get("preset_id") or "individual-beta44")
                x = _optional_float(command, "x")
                y = _optional_float(command, "y")
                if preset_id == "limpeza-blue-v1":
                    from .slot_limpeza_blue import create_limpeza_blue_slot
                    slot = create_limpeza_blue_slot(self.session, x=x, y=y)
                    from .campaign_tools import apply_default_slot_theme
                    apply_default_slot_theme(self.session, [slot.id])
                else:
                    slot = create_item_slot(self.session, preset_id, x=x, y=y)
                return CommandResult(True, True, "Smart Slot adicionado.", {"slot_id": slot.id})
            if name == "add_multi_item_slot":
                from .multi_item_strip import create_multi_item_strip
                result = create_multi_item_strip(
                    self.session, count=int(command.get("count") or 5),
                    price_mode=str(command.get("price_mode") or "auto"),
                    x=_optional_float(command, "x"), y=_optional_float(command, "y"))
                return CommandResult(True, True, "Faixa Multi adicionada.", result)
            if name == "set_multi_item_count":
                from .multi_item_strip import set_multi_item_count
                root_id = str(command.get("root_node_id") or "")
                requested = command.get("count")
                if isinstance(requested, bool) or not isinstance(requested, int):
                    raise ValueError("Informe um número inteiro entre 2 e 8.")
                updated = set_multi_item_count(self.session, root_id, requested)
                return CommandResult(
                    True, True, f"Faixa Multi ajustada para {requested} produtos.",
                    updated,
                )
            if name == "duplicate_slot":
                slot_id = str(command.get("slot_id") or "")
                slot = self.session.page.slots.get(slot_id)
                if slot is None:
                    return CommandResult(False, False, "Selecione um Smart Slot para duplicar.")
                # A Multi is ONE visual strip. Clone the actual parent group,
                # not a lone cell with a disconnected price ribbon.
                root_id = str(slot.metadata.get("multi_parent_id")
                              or slot.metadata.get("root_node_id") or "")
                if not self.session.page.node(root_id):
                    return CommandResult(False, False, "Grupo visual do Smart Slot não encontrado.")
                self.session.selection = {root_id}
                self.session.anchor_id = root_id
                clones, clone_slots = self._duplicate_selected_with_semantics(
                    float(command.get("dx", 22)), float(command.get("dy", 22)))
                return CommandResult(True, bool(clones), "Smart Slot duplicado.",
                                     {"root_node_ids": clones, "slot_ids": clone_slots})
            if name == "set_item_price_mode":
                from .item_slots import set_reference_price_mode
                slot_id = str(command.get("slot_id") or "")
                if slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                updated = set_reference_price_mode(
                    self.session, [slot_id], str(command.get("mode") or "auto"))
                return CommandResult(True, bool(updated), "Modo de preço atualizado.", {"slot_ids": updated})
            if name == "apply_promotion_layout":
                from .promotion_layouts import plan_promotion
                from .promotion_composition import apply_slot_composition
                from .campaign_tools import logo_safe_reserve
                effective_reserve = logo_safe_reserve(
                    self.session.page, float(command.get("logo_reserved", .24)),
                    document=self.session.document)
                plan = plan_promotion(
                    str(command.get("mode") or "auto"),
                    count=int(command["count"]) if command.get("count") is not None else None,
                    logo_reserved=effective_reserve,
                    variation=int(command.get("variation") or 0))
                layout = apply_slot_composition(
                    self.session, plan,
                    price_mode=str(command.get("price_mode") or "auto"),
                    reuse_existing=bool(command.get("reuse_existing", True)))
                return CommandResult(True, True, "Layout aplicado com Smart Slots reais.", {
                    "slot_ids": list(layout.slot_ids),
                    "reused_slot_ids": list(layout.reused_slot_ids),
                    "created_slot_ids": list(layout.created_slot_ids),
                    "root_node_ids": list(layout.root_node_ids)})
            if name in {"preview_auto_promotion", "apply_auto_promotion"}:
                from .auto_promotion import HighlightStore, apply_promotion, propose_promotion
                products = [p for p in self.session.document.metadata.get("products", []) if isinstance(p, dict)]
                proposal = propose_promotion(
                    products, HighlightStore().codes(),
                    source=str(self.session.document.metadata.get("product_catalog_source") or ""),
                    existing_campaign=str(self.session.page.metadata.get("campaign_id") or ""),
                    excluded_codes=set(self.session.document.metadata.get("inactive_product_codes") or []))
                if name == "preview_auto_promotion":
                    return CommandResult(True, False, "Prévia da montagem preparada.", proposal.as_dict())
                page_ids = apply_promotion(self.session, proposal, products)
                return CommandResult(True, True, "Montagem criada em páginas editáveis.",
                                     {**proposal.as_dict(), "page_ids": page_ids})
            if name in {"preview_reference_promotion", "apply_reference_promotion"}:
                from dataclasses import replace

                from .auto_promotion import HighlightStore, ProposedPage, propose_promotion
                from .layout_memory import (
                    apply_learned_promotion, is_learned_campaign, learned_campaigns, learned_preview,
                    plan_learned_pages,
                )
                from .grid_flyers import (
                    MODELS, apply_grid_promotion, default_model, plan_grid_pages, suggest_highlights,
                )
                from .reference_flyers import (
                    CAMPAIGN_STYLE, CITIES, LAYOUTS, _is_price, apply_reference_promotion, city_key,
                    reference_campaign_assets, reference_prices, sheet_validity, suggest_campaign,
                )
                document = self.session.document
                from .sheet_sections import adopt_studio_sheet, left_out_of_posters, section_campaign, split_sections
                adopt_studio_sheet(document)
                sections = split_sections(document)
                section = next((item for item in sections if item["key"] == command.get("_section")), None)
                if len(sections) > 1 and "_section" not in command and (
                        name == "preview_reference_promotion" or command.get("by_section")):
                    return self._promotion_by_section(command, name, sections)
                products = [p for p in document.metadata.get("products", []) if isinstance(p, dict)]
                source = str(document.metadata.get("product_catalog_source") or "")
                if section is not None:
                    mine = set(section["ids"])
                    products = [p for p in products if str(p.get("id") or p.get("product_id") or "") in mine]
                proposal = propose_promotion(
                    products, HighlightStore().codes(), source=source,
                    excluded_codes=set(document.metadata.get("inactive_product_codes") or []))
                used = {pid for page in proposal.pages for pid in page.product_ids}
                active = [p for p in products if str(p.get("id") or p.get("product_id") or "") in used]
                campaign = str(command.get("campaign_id") or "")
                if campaign not in CAMPAIGN_STYLE and not is_learned_campaign(campaign):
                    from .reference_flyers import hinted_campaign
                    if section is not None:
                        campaign = section_campaign(section["title"], active)
                    elif len(sections) == 1 and not hinted_campaign(Path(source).stem):
                        campaign = section_campaign(sections[0]["title"], active)
                    else:
                        campaign = suggest_campaign(active, source)
                shown_date = str(command.get("date") or "").strip() or (section or {}).get("date") or ""
                featured = [pid for page in proposal.pages if page.featured for pid in page.product_ids]
                ordinary = [pid for page in proposal.pages if not page.featured for pid in page.product_ids]
                learned = learned_campaigns()
                city = city_key(command.get("city") or (section or {}).get("city") or document.metadata.get("product_catalog_city")
                                or document.metadata.get("reference_city"))
                by_category = bool(command.get("by_category", document.metadata.get("reference_by_category")))
                # Sem estrela marcada, o modelo Grade destaca as melhores ofertas.
                automatic = [] if featured else suggest_highlights(active)
                model = str(command.get("model") or "")
                unpriced = [str(p.get("display_name") or p.get("name") or p.get("original_name") or "")
                            for p in active if not _is_price(reference_prices(p)[0])]
                payload = {
                    **proposal.as_dict(), "campaign_id": campaign, "city": city, "missing_price": unpriced,
                    "promo_missing": [str(p.get("display_name") or p.get("name") or p.get("original_name") or "")
                                      for p in active if (p.get("metadata") or {}).get("promo_missing")],
                    "left_out": left_out_of_posters(document) if name == "preview_reference_promotion" else [],
                    "date": (section or {}).get("date") or sheet_validity(document),
                    "background_id": f"ref:{campaign}:background",
                    "campaigns": [{"id": key, "label": value["label"]} for key, value in CAMPAIGN_STYLE.items()]
                                 + [{"id": key, "label": value["label"]} for key, value in learned.items()],
                    "cities": [{"id": key, "label": value.title()} for key, value in CITIES.items()],
                    "previews": {**{a["campaign_id"]: a["preview_url"] for a in reference_campaign_assets()
                                    if a["kind"] == "background"},
                                 **{key: learned_preview(key) for key in learned}},
                    # Cada campanha aprendida tem os seus próprios layouts e páginas.
                    "learned_pages": {key: plan_learned_pages(key, ordinary, featured) for key in learned},
                    "models": [{"id": key, "label": value} for key, value in MODELS.items()],
                    "model": default_model(campaign, str(document.metadata.get("reference_model") or "")),
                    "auto_highlights": len(automatic),
                    "grid_pages": {
                        "highlight": plan_grid_pages([pid for pid in ordinary if pid not in automatic],
                                                     featured or automatic),
                        "plain": plan_grid_pages(ordinary, featured),
                    },
                    "layout_sources": {str(key): value.source for key, value in LAYOUTS.items()},
                }
                from .product_categories import original_pages, plan_by_category, split_by_category
                wanted = name == "preview_reference_promotion" or by_category
                groups = split_by_category(active, [pid for pid in (
                    str(p.get("id") or p.get("product_id") or "") for p in active) if pid in used]) if wanted else []
                stars, best = set(featured), set(featured or automatic)

                def learned_plan(key: str) -> list[dict]:
                    turn: dict[int, int] = {}
                    return plan_by_category(groups, stars,
                                            lambda common, starred: plan_learned_pages(key, common, starred, turn=turn))
                if wanted:
                    payload["by_category"] = by_category
                    payload["categories"] = {
                        "groups": [{"label": group["label"], "count": len(group["ids"])} for group in groups],
                        "pages": plan_by_category(groups, stars, original_pages),
                        "grid_pages": {"highlight": plan_by_category(groups, best, plan_grid_pages),
                                       "plain": plan_by_category(groups, stars, plan_grid_pages)},
                        "learned_pages": {key: learned_plan(key) for key in (
                            learned if name == "preview_reference_promotion" else [campaign] if campaign in learned else [])},
                    }
                if name == "preview_reference_promotion":
                    return CommandResult(True, False, "Prévia da montagem preparada.", payload)
                # Modelo lembrado e páginas formam uma só ação: refazer devolve os dois.
                with self.session.transaction("Montar encarte automático"):
                    chosen = payload["categories"] if by_category else None
                    if is_learned_campaign(campaign):
                        page_ids = apply_learned_promotion(
                            self.session, products, campaign_id=campaign, ordinary=ordinary, featured=featured, city=city,
                            date=shown_date,
                            plan=chosen["learned_pages"][campaign] if chosen else None)
                    elif model == "grade":
                        highlight = bool(command.get("auto_highlight")) and bool(automatic)
                        if highlight:
                            ordinary = [pid for pid in ordinary if pid not in automatic]
                            featured = automatic
                        page_ids = apply_grid_promotion(
                            self.session, products, campaign_id=campaign, ordinary=ordinary, featured=featured, city=city,
                            date=shown_date,
                            plan=chosen["grid_pages"]["highlight" if highlight else "plain"] if chosen else None)
                    else:
                        if chosen:
                            proposal = replace(proposal, pages=tuple(ProposedPage(
                                page["mode"], tuple(page["product_ids"]), page["featured"], page["label"])
                                for page in chosen["pages"]))
                        page_ids = apply_reference_promotion(
                            self.session, proposal, products, campaign_id=campaign, city=city,
                            date=shown_date)
                    # Páginas montadas juntas: arrastar um produto só mexe dentro deste encarte.
                    assembly = str(command.get("_assembly") or uuid4().hex)
                    for item in document.pages:
                        if item.id in page_ids:
                            item.metadata["assembly_id"] = assembly
                            if section is not None:
                                item.name = f"{section['label']} · {item.name.removeprefix('Encarte ')}"
                    if model in MODELS and not is_learned_campaign(campaign):
                        self.session.document.metadata["reference_model"] = model
                    if by_category or "reference_by_category" in self.session.document.metadata:
                        self.session.document.metadata["reference_by_category"] = by_category
                if section is not None or len(sections) == 1:
                    from .sheet_sections import remember_campaign
                    if command.get("remember_campaign"):
                        remember_campaign((section or sections[0])["title"], campaign)
                message = "Encarte montado no padrão original."
                if unpriced:
                    message += f" ATENÇÃO: {len(unpriced)} produto(s) sem preço."
                return CommandResult(True, True, message, {**payload, "page_ids": page_ids})
            if name == "set_reference_city":
                from .reference_flyers import city_key, set_reference_city
                pages = [p for p in self.session.document.pages if p.metadata.get("reference_flyer")]
                if not pages:
                    return CommandResult(False, False, "Esta cidade só se aplica a encartes no padrão original.")
                with self.session.transaction("Trocar cidade da oferta"):
                    for item in pages:
                        set_reference_city(item, str(command.get("city") or ""))
                    self.session.document.metadata["reference_city"] = city_key(command.get("city"))
                return CommandResult(True, True, "Cidade atualizada em todas as páginas.")
            if name == "set_product_active":
                from .auto_promotion import product_code
                product_id = str(command.get("product_id") or "")
                product = next((p for p in self.session.document.metadata.get("products", [])
                                if isinstance(p, dict) and str(p.get("id") or p.get("product_id") or "") == product_id), None)
                if product is None:
                    return CommandResult(False, False, "Produto não encontrado na planilha.")
                code = product_code(product)
                if not code:
                    return CommandResult(False, False, "Produto sem código estável.")
                active = bool(command.get("active", True))
                disabled = set(self.session.document.metadata.get("inactive_product_codes") or [])
                already_active = code not in disabled
                if already_active == active:
                    return CommandResult(True, False, "Estado do produto preservado.",
                                         {"product_id": product_id, "code": code, "active": active})
                with self.session.transaction("Ativar produto" if active else "Inativar produto neste encarte"):
                    if active:
                        disabled.discard(code)
                    else:
                        disabled.add(code)
                    self.session.document.metadata["inactive_product_codes"] = sorted(disabled)
                return CommandResult(True, True, "Produto reativado." if active else "Produto inativado neste encarte.",
                                     {"product_id": product_id, "code": code, "active": active})
            if name == "toggle_product_highlight":
                from .auto_promotion import HighlightStore, product_code
                product_id = str(command.get("product_id") or "")
                product = next((p for p in self.session.document.metadata.get("products", [])
                                if isinstance(p, dict) and str(p.get("id") or p.get("product_id") or "") == product_id), None)
                if product is None:
                    return CommandResult(False, False, "Produto não encontrado na planilha.")
                code = product_code(product)
                store = HighlightStore()
                selected = not store.contains(code)
                store.set(code, selected)
                return CommandResult(True, False, "Destaque atualizado.",
                                     {"product_id": product_id, "code": code, "highlighted": selected})
            if name == "set_product_image_count":
                slot_id = str(command.get("slot_id") or "")
                slot = self.session.page.slots.get(slot_id)
                if slot is None or str(slot.metadata.get("preset_id") or "") != "individual-beta44":
                    return CommandResult(False, False, "Selecione um Slot Individual válido.")
                count = int(command.get("count", 1))
                if count not in {1, 2}:
                    return CommandResult(False, False, "Escolha uma ou duas imagens.")
                from .model import BindingRole
                primary_id = str(slot.node_by_role.get(BindingRole.IMAGE.value) or "")
                primary = self.session.page.node(primary_id)
                repeated = self.session.page.node(str(slot.metadata.get("image_repeat_node_id") or ""))
                if primary is None or repeated is None:
                    return CommandResult(False, False, "As imagens deste slot não estão disponíveis.")
                with self.session.transaction("Uma imagem" if count == 1 else "Duas imagens"):
                    slot.metadata["image_count"] = count
                    repeated.visible = bool(count == 2 and primary.visible and
                                            (primary.asset_id or primary.metadata.get("bound_image_source")))
                    repeated.style["fit"] = primary.style.get("fit", "contain")
                    repeated.style["zoom"] = primary.style.get("zoom", 1.0)
                    repeated.style["focus_x"] = primary.style.get("focus_x", 0.5)
                    repeated.style["focus_y"] = primary.style.get("focus_y", 0.5)
                    if primary.style.get("crop"):
                        repeated.style["crop"] = copy.deepcopy(primary.style["crop"])
                    else:
                        repeated.style.pop("crop", None)
                return CommandResult(True, True, "Quantidade de imagens atualizada.",
                                     {"slot_id": slot_id, "count": count})
            if name == "select_many":
                ids = [str(item) for item in command.get("node_ids") or []]
                ids = [item for item in ids if self.session.page.node(item) is not None
                       and not self.session.effective_locked(item)]
                if not command.get("additive"):
                    self.session.clear_selection()
                for item in ids:
                    self.session.select(item, additive=True)
                return CommandResult(True, False, f"{len(ids)} elemento(s) selecionado(s).", {"count": len(ids)})
            if name == "scale_element":
                from .direct_edit import scale_element
                scale_element(self.session, str(command.get("node_id") or ""), command)
                return CommandResult(True, True, "Tamanho atualizado.")
            if name == "text_style":
                from .direct_edit import update_text_style
                count = update_text_style(self.session, command)
                return CommandResult(True, True, "Texto formatado.", {"count": count})
            if name == "add_shape":
                from .direct_edit import top_layer
                from .vector_shapes import shape_node
                node = shape_node(str(command.get("shape") or ""), float(command.get("x") or self.session.page.width / 2), float(command.get("y") or self.session.page.height / 2),
                                  max(8.0, float(command.get("size") or self.session.page.width / 4)), str(command.get("fill") or "#E11D2E"))
                node.z_index = top_layer(self.session.page) + 1
                self.session.add_node(node, label="Adicionar forma")
                return CommandResult(True, True, f"{node.name} na página.", {"node_id": node.id})
            if name == "add_drawing":
                from .direct_edit import top_layer
                from .vector_shapes import pen_node
                node = pen_node(command.get("points"), bool(command.get("closed")), command.get("style"))
                node.z_index = top_layer(self.session.page) + 1
                self.session.add_node(node, label="Desenhar com a caneta")
                return CommandResult(True, True, "Desenho na página.", {"node_id": node.id})
            if name == "edit_drawing":
                from .direct_edit import _editable
                from .vector_shapes import draw_anchors
                node = _editable(self.session, str(command.get("node_id") or ""))
                if not node.metadata.get("custom_path"):
                    raise ValueError("Este item não é um desenho.")
                with self.session.transaction("Mexer no desenho"):
                    draw_anchors(node, command.get("points"), bool(command.get("closed")))
                return CommandResult(True, True, "Desenho atualizado.", {"node_id": node.id})
            if name == "shape_style":
                from .effects_desk import SHAPES, targets
                nodes = [node for node in targets(self.session) if node.kind in SHAPES or node.kind is NodeKind.LINE]
                if not nodes:
                    raise ValueError("Selecione uma forma.")
                last = self.session.history.last
                with self.session.transaction("Mudar a forma"):
                    for node in nodes:
                        for key in ("fill", "stroke"):
                            if command.get(key):
                                node.style[key] = str(command[key])
                                if key == "fill":
                                    node.style.pop("gradient", None)
                        if command.get("stroke_width") is not None:
                            node.style["stroke_width"] = max(0.0, min(60.0, float(command["stroke_width"])))
                self.session.history.join(str(command.get("drag") or ""), since=last)
                return CommandResult(True, True, "Forma atualizada.", {"count": len(nodes)})
            if name == "set_opacity":
                from .effects_desk import targets
                nodes, value = targets(self.session), max(0.0, min(1.0, float(command.get("opacity") or 0)))
                if not nodes:
                    raise ValueError("Selecione um item.")
                last = self.session.history.last
                with self.session.transaction("Transparência"):
                    for node in nodes:
                        node.opacity = value
                self.session.history.join(str(command.get("drag") or ""), since=last)
                return CommandResult(True, True, f"Transparência: {round(100 - value * 100)}%.", {"count": len(nodes)})
            if name == "add_psd_page":
                from .psd_pages import add_psd_page
                page_id, count = add_psd_page(self.session, dict(command.get("found") or {}))
                return CommandResult(True, True, f"PSD aberto em uma página nova, com {count} camadas." if count != 1 else "PSD aberto em uma página nova.", {"page_id": page_id, "count": count})
            if name == "psd_text":
                from .psd_pages import text_from_layer
                node_id = text_from_layer(self.session, str(command.get("node_id") or self.session.anchor_id or ""))
                return CommandResult(True, True, "Agora é texto: dê dois cliques para escrever.", {"node_id": node_id})
            if name == "set_effects":
                from .effects_desk import apply
                last = self.session.history.last
                count = apply(self.session, command)
                self.session.history.join(str(command.get("drag") or ""), since=last)
                return CommandResult(True, True, "Efeito aplicado." if count == 1 else f"Efeito aplicado em {count} itens.", {"count": count})
            if name == "crop_photo":
                from .direct_edit import crop_photo
                crop_photo(self.session, str(command.get("node_id") or ""), command)
                return CommandResult(True, True, "Imagem cortada.")
            if name == "apply_photo_edit":
                from .direct_edit import apply_photo_edit
                apply_photo_edit(self.session, str(command.get("node_id") or ""), str(command.get("source") or ""), str(command.get("original") or ""))
                return CommandResult(True, True, "Foto editada.", {"node_id": str(command.get("node_id") or "")})
            if name == "add_image":
                from .direct_edit import add_image
                node = add_image(self.session, str(command.get("source") or ""),
                                 x=_optional_float(command, "x"), y=_optional_float(command, "y"))
                return CommandResult(True, True, "Imagem adicionada.", {"node_id": node.id})
            if name == "remove_white_background":
                import os

                from .direct_edit import refit_replaced_photo, white_background_removed
                from .image_autofit import fitted_product_source
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                node = self.session.page.node(node_id)
                if node is None or node.kind is not NodeKind.IMAGE:
                    return CommandResult(False, False, "Selecione uma imagem.")
                folder = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SRStudio" / "Cache" / "WhiteBackground"
                output = white_background_removed(fitted_product_source(self.session.document, node), folder)
                with self.session.transaction("Tirar fundo branco"):
                    replace_image_source(self.session, node_id, str(output))
                    refit_replaced_photo(self.session, node_id)
                return CommandResult(True, True, "Fundo branco removido.", {"node_id": node_id})
            if name == "add_library_slot":
                from .layout_library import add_library_slot
                slots = add_library_slot(self.session, str(command.get("library_id") or ""),
                                         x=_optional_float(command, "x"), y=_optional_float(command, "y"))
                return CommandResult(True, True, "Slot adicionado. Arraste um produto para dentro dele.",
                                     {"slot_ids": [slot.id for slot in slots]})
            if name in {"preview_sheet_update", "apply_sheet_update", "keep_flyer_as_is"}:
                from . import sheet_update
                from .product_data_runtime import _source_path
                raw = str(command.get("path") or "")
                source = _source_path(raw) if raw else ""
                if name == "preview_sheet_update":
                    return CommandResult(True, False, "", sheet_update.preview(self.session.document, source))
                if name == "keep_flyer_as_is":
                    sheet_update.keep_flyer(self.session)
                    return CommandResult(True, True, "Encarte mantido. Use Conferir para ver o que está diferente da planilha.")
                found = sheet_update.apply(self.session, source, add_new=bool(command.get("add_new", True)),
                                           remove_gone=bool(command.get("remove_gone", True)))
                return CommandResult(True, True, sheet_update.message(found), found)
            if name in {"preview_price_update", "apply_price_update"}:
                from .flyer_check import apply_price_update, preview_price_update
                from .product_data_runtime import _source_path
                source = _source_path(str(command.get("path") or ""))
                if name == "preview_price_update":
                    return CommandResult(True, False, "", preview_price_update(self.session.document, source))
                found = apply_price_update(self.session, source)
                count = len(found["changes"])
                return CommandResult(True, True, (f"{count} oferta{'s atualizadas' if count != 1 else ' atualizada'} no encarte."
                                                  if count else "Os preços do encarte já estavam iguais aos da planilha.")
                                     + " Layout, fotos e ajustes foram mantidos.", found)
            if name == "fix_from_sheet":
                from .flyer_check import use_sheet_prices
                fixed = use_sheet_prices(self.session, slot_id=str(command.get("slot_id") or ""),
                                         page_id=str(command.get("page_id") or ""), kinds=command.get("kinds") or ())
                text = "1 item corrigido" if fixed == 1 else f"{fixed} itens corrigidos"
                return CommandResult(True, bool(fixed), f"{text} pela planilha.", {"fixed": fixed})
            if name in {"send_to_page", "remove_from_page"}:
                from .layout_swap import remove_from_page, send_to_page
                try:
                    if name == "remove_from_page":
                        found = remove_from_page(self.session, str(command.get("slot_id") or ""))
                        message = f"{found['name']} saiu da página."
                    else:
                        found = send_to_page(self.session, page_id=str(command.get("page_id") or ""),
                                             product_id=str(command.get("product_id") or ""),
                                             slot_id=str(command.get("slot_id") or ""))
                        message = f"{found['name']} entrou na página, agora com {found['count']} produto{'s' if found['count'] > 1 else ''}."
                except ValueError as exc:
                    return CommandResult(False, False, str(exc))
                if found["removed_page"]:
                    message += f" A página \"{found['removed_page']}\" ficou vazia e saiu do encarte."
                return CommandResult(True, True, message, found)
            if name == "talk":
                from .talk import talk
                found = talk(self, str(command.get("text") or ""), dict(command.get("picked") or {}))
                done = [line["text"] for line in found["lines"]]
                return CommandResult(True, bool(found["changed"]), " ".join(done)[:240], found)
            if name in {"set_offer_price", "scale_offer_photo", "replace_offer", "swap_offers", "next_page_layout", "change_campaign",
                        "set_flyer_date"}:
                from .talk import run_own
                return CommandResult(True, True, run_own(self.session, {**command, "name": name}))
            if name == "save_style":
                from .campaign_change import change_campaign
                from .style_copy import save_style
                style_id = save_style(dict(command.get("style") or {}))
                if not command.get("use"):
                    return CommandResult(True, False, "Estilo salvo. Ele aparece na lista de campanhas.", {"id": style_id})
                try:
                    found = change_campaign(self.session, style_id)
                except ValueError as exc:
                    return CommandResult(True, False, f"Estilo salvo, mas o encarte não mudou: {exc}", {"id": style_id})
                return CommandResult(True, True, f"Estilo salvo e usado em {found['pages'] + found['extra_pages']} página(s).", {"id": style_id, **found})
            if name == "delete_style":
                from .style_copy import delete_style
                delete_style(str(command.get("id") or ""))
                return CommandResult(True, False, "Estilo apagado. Os encartes já feitos com ele continuam iguais.")
            if name == "set_page_lead":
                from .page_lead import make_lead
                found = make_lead(self.session, str(command.get("slot_id") or ""), instead_of=str(command.get("instead_of") or ""))
                return CommandResult(True, found["changed"], f"{found['name']} é o destaque da página." if found["changed"]
                                     else f"{found['name']} já é o destaque.", found)
            if name.startswith("tv_"):
                return self._panel(name, command)
            if name == "suggest_page_leads":
                from .page_lead import lead_every_page
                found = lead_every_page(self.session)
                return CommandResult(True, bool(found["pages"]), f"Destaque trocado em {found['pages']} página(s), pelo maior desconto."
                                     if found["pages"] else "Os maiores descontos já estão em destaque.", found)
            if name == "layout_options":
                from .layout_swap import layout_options
                return CommandResult(True, False, "", layout_options(self.session.page))
            if name == "swap_page_layout":
                from .layout_swap import swap_page_layout
                page_id = str(command.get("page_id") or "")
                if page_id and not any(item.id == page_id for item in self.session.document.pages):
                    return CommandResult(False, False, "Página não encontrada.")
                found = swap_page_layout(self.session, str(command.get("layout_id") or ""), page_id=page_id)
                return CommandResult(True, True, "Layout trocado. Fundo, logo, produtos e fotos foram mantidos.", found)
            if name == "apply_library_layout":
                from .layout_library import apply_library_layout
                found = apply_library_layout(self.session, str(command.get("layout_id") or ""),
                                             fill=bool(command.get("fill", True)))
                message = "Layout aplicado."
                if found["pages"] > 1:
                    message = f"Layout aplicado em {found['pages']} páginas para não perder nenhum produto."
                return CommandResult(True, True, message, found)
            if name == "scale_product_photo":
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                node = self.session.page.node(node_id)
                if node is None or node.kind is not NodeKind.IMAGE or not node.metadata.get("manual_item_slot_child"):
                    return CommandResult(False, False, "Selecione a foto de um produto.")
                if self.session.effective_locked(node_id):
                    return CommandResult(False, False, "A imagem está bloqueada.")
                bounds = [_optional_float(command, key) for key in ("x", "y", "width", "height")]
                if any(value is None or not math.isfinite(value) for value in bounds) or min(bounds[2:]) <= 0:
                    return CommandResult(False, False, "Tamanho de foto inválido.")
                with self.session.transaction("Tamanho da foto"):
                    t = node.transform
                    t.x, t.y, t.width, t.height = bounds[0], bounds[1], max(4.0, bounds[2]), max(4.0, bounds[3])
                    # A foto inteira muda de tamanho: não sobra ampliação dentro da caixa.
                    node.style["zoom"] = 1.0
                return CommandResult(True, True, "Tamanho da foto atualizado.", {"node_id": node_id})
            if name == "auto_fit_product_image":
                from .image_autofit import fitted_product_source, visible_product_crop
                node_id = str(command.get("node_id") or self.session.anchor_id or "")
                node = self.session.page.node(node_id)
                if node is None or node.kind is not NodeKind.IMAGE or not node.metadata.get("manual_item_slot_child"):
                    return CommandResult(False, False, "Selecione a imagem de um produto.")
                if self.session.effective_locked(node_id):
                    return CommandResult(False, False, "A imagem está bloqueada.")
                from .image_autofit import product_content_crop
                from .reference_flyers import is_reference_slot
                owner = next((item for item in self.session.page.slots.values()
                              if item.node_by_role.get("image") == node_id), None)
                measure = product_content_crop if is_reference_slot(owner) else visible_product_crop
                crop = measure(fitted_product_source(self.session.document, node))
                node.metadata.pop("manual_crop", None)
                with self.session.transaction("Autoajustar imagem do produto"):
                    if crop:
                        node.style["crop"] = crop
                    else:
                        node.style.pop("crop", None)
                    node.style["fit"] = "contain"
                    node.style["zoom"] = 1.0
                    node.style["focus_x"] = 0.5
                    node.style["focus_y"] = 0.5
                    slot = next((item for item in self.session.page.slots.values()
                                 if item.node_by_role.get("image") == node_id), None)
                    if slot is not None:
                        from .photo_clearance import place_product_photo
                        place_product_photo(self.session.document, self.session.page, slot)
                return CommandResult(True, True, "Enquadramento calculado pela transparência.",
                                     {"node_id": node_id, "crop": crop})
            if name == "set_slot_theme":
                from .campaign_tools import apply_slot_theme
                all_slots = bool(command.get("entire_page", False))
                slot_id = str(command.get("slot_id") or "")
                if not all_slots and slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Selecione um Smart Slot válido.")
                count = apply_slot_theme(
                    self.session, str(command.get("theme") or "azul"),
                    slot_ids=None if all_slots else [slot_id], entire_page=all_slots)
                return CommandResult(True, bool(count), "Cores dos Smart Slots atualizadas.", {"count": count})
            if name == "apply_campaign_preset":
                from .campaign_tools import apply_campaign_preset
                result = apply_campaign_preset(
                    self.session, str(command.get("background_id") or ""))
                return CommandResult(True, True,
                    "Campanha aplicada: fundo completo, logo e cores automáticas.",
                    result)
            if name == "insert_gallery_art":
                from .flyer_gallery import insert_gallery_art
                node_id = insert_gallery_art(self.session, str(command.get("art_id") or ""))
                return CommandResult(True, True, "Arte inserida na página.", {"node_id": node_id})
            if name == "apply_campaign_seal":
                from .campaign_tools import apply_campaign_seal
                result = apply_campaign_seal(
                    self.session, str(command.get("seal_id") or ""))
                return CommandResult(True, True,
                    "Selo alterado e posicionado automaticamente.", result)
            if name == "import_campaign_pack":
                from .campaign_asset_library import import_campaign_pack, list_campaign_assets
                stats = import_campaign_pack(str(command.get("path") or ""))
                self._campaign_assets_cache = list_campaign_assets()
                return CommandResult(True, False,
                    f'Acervo promocional importado: {stats["imported"]} imagens.',
                    stats)
            if name == "set_campaign_art":
                from .campaign_tools import apply_campaign_art
                node_id = apply_campaign_art(
                    self.session, str(command.get("kind") or ""),
                    str(command.get("path") or ""),
                    campaign_id=command.get("campaign_id"))
                return CommandResult(True, True, "Arte promocional aplicada.", {"node_id": node_id})
            if name == "set_campaign_date":
                from .campaign_tools import set_campaign_date
                displayed = set_campaign_date(
                    self.session, mode=str(command.get("mode") or "auto"),
                    value=command.get("value"))
                return CommandResult(True, True, "Data da promoção atualizada.", {"date": displayed})
            if name == "drop_product":
                if "x" not in command or "y" not in command:
                    return CommandResult(False, False, "Drop requer coordenadas x/y do documento.")
                target = find_drop_target(
                    self.session.page,
                    float(command.get("x") or 0.0),
                    float(command.get("y") or 0.0),
                    magnet_distance=max(0.0, float(command.get("magnet_distance") or 0.0)),
                )
                if target is None and command.get("adapt"):
                    # Solto no fundo da página: entra como mais uma oferta e o layout se ajusta.
                    return self.dispatch({"name": "send_to_page", "page_id": self.session.page.id,
                                          "product_id": str(command.get("product_id") or "")})
                if target is None:
                    return CommandResult(False, False, "Nenhum Smart Slot encontrado nesta posição.")
                bind_command: dict[str, Any] = {"name": "move_product", "slot_id": target.slot_id}
                if isinstance(command.get("product"), dict):
                    bind_command["product"] = command["product"]
                else:
                    bind_command["product_id"] = str(command.get("product_id") or "")
                result = self.dispatch(bind_command)
                if result.ok:
                    payload = dict(result.payload or {})
                    payload["drop_target"] = target.to_dict()
                    result.payload = payload
                    result.message = "Produto aplicado ao card pelo drag-and-drop." if result.changed else result.message
                    if payload.get("displaced"):
                        result.message = f"{payload['displaced']} saiu do encarte; arraste-o para outro slot."
                return result
            if name == "move_product":
                # O produto sai de onde estava; o que ocupava o slot fica fora, disponível na lista.
                slot = self.session.page.slots.get(str(command.get("slot_id") or ""))
                if slot is None:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                previous_id, previous = slot.product_id, dict(slot.metadata.get("product_snapshot") or {})
                with self.session.transaction("Mover produto"):
                    result = self.dispatch({**command, "name": "bind_product"})
                    slot = self.session.page.slots.get(slot.id)
                    moved = self._release_other_slots(slot) if result.ok and slot else 0
                if result.ok and slot:
                    payload = {**(result.payload or {}), "moved_from": moved}
                    if previous_id and previous_id != slot.product_id:
                        payload["displaced_id"] = previous_id
                        payload["displaced"] = str(previous.get("display_name") or previous.get("name")
                                                   or previous.get("original_name") or "O produto anterior")
                    result.payload = payload
                return result
            if name == "bind_product":
                slot_id = str(command.get("slot_id") or ""); product = command.get("product")
                if not isinstance(product, dict):
                    product_id = str(command.get("product_id") or ""); products = list(self.session.document.metadata.get("products") or [])
                    product = next((item for item in products if str(item.get("id") or "") == product_id), None)
                if not isinstance(product, dict):
                    return CommandResult(False, False, "Produto não encontrado.")
                slot = self.session.page.slots.get(slot_id)
                if slot is None:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                if slot.metadata.get("source") == "canva-smart-slot":
                    changed = CanvaBindingService.bind(self.session, slot_id, product)
                else:
                    self.session.bind_product(slot_id, product); changed = True
                return CommandResult(True, changed, "Produto aplicado ao Smart Slot.")
            if name in {"adjust_smart_slot", "set_smart_slot_bounds"}:
                slot_id = str(command.get("slot_id") or "")
                if slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                required = ("x", "y", "width", "height")
                if any(key not in command for key in required):
                    return CommandResult(False, False, "Bounds x/y/width/height são obrigatórios.")
                raw_bounds = {key: float(command[key]) for key in required}
                use_snap = bool(command.get("snap", False)) and bool(self.snap.enabled)
                bounds = snap_bounds_to_grid(
                    raw_bounds,
                    spacing=float(self.snap.grid_spacing),
                    enabled=use_snap,
                    page=self.session.page,
                )
                selected = self.session.page.slots[slot_id]
                multi_root_id = str(selected.metadata.get("multi_parent_id") or "")
                if multi_root_id and self.session.page.node(multi_root_id) is not None:
                    # A Multi strip cannot resize only one of its five/six
                    # cells. Transform the real parent and all descendants.
                    self.session.resize_node(multi_root_id, **bounds)
                    applied = bounds
                else:
                    applied = set_manual_slot_bounds(self.session, slot_id, **bounds)
                return CommandResult(True, True, "Área do Smart Slot ajustada.", {"slot_id": slot_id, "bounds": applied})
            if name == "set_slot_typography":
                from .model import BindingRole
                slot_id = str(command.get("slot_id") or "")
                slot = self.session.page.slots.get(slot_id)
                if slot is None:
                    return CommandResult(False, False, "Selecione um Smart Slot para editar a tipografia.")
                role = str(command.get("role") or "name").lower()
                bindings = {
                    "name": (BindingRole.NAME.value,),
                    "price": (BindingRole.CURRENCY.value, BindingRole.PRICE_REAIS.value,
                              BindingRole.PRICE_CENTS.value, BindingRole.UNIT.value),
                }
                if role not in bindings:
                    return CommandResult(False, False, "Função de texto não reconhecida.")
                changes = {}
                if command.get("font_family") is not None:
                    changes["font_family"] = str(command["font_family"])[:90]
                if command.get("font_size") is not None:
                    changes["font_size"] = max(5, min(160, float(command["font_size"])))
                if command.get("font_weight") is not None:
                    changes["font_weight"] = int(command["font_weight"])
                if command.get("align") is not None:
                    align = str(command["align"])
                    if align not in ("left", "center", "right"):
                        return CommandResult(False, False, "Alinhamento inválido.")
                    changes["align"] = align
                if command.get("color") is not None:
                    import re
                    color = str(command["color"]).upper()
                    if not re.fullmatch(r"#[0-9A-F]{6}", color):
                        return CommandResult(False, False, "Use uma cor hexadecimal válida.")
                    changes["color"] = color
                if not changes:
                    return CommandResult(True, False, "Nenhuma alteração de tipografia.")
                with self.session.transaction("Estilo do Smart Slot"):
                    for role_key in bindings[role]:
                        node = self.session.page.node(str(slot.node_by_role.get(role_key) or ""))
                        if node is not None and node.kind is NodeKind.TEXT:
                            node.style.update(changes)
                return CommandResult(True, True, "Tipografia atualizada.", {"slot_id":slot_id})
            if name == "restore_smart_slot_auto":
                slot_id = str(command.get("slot_id") or "")
                if slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                bounds = restore_auto_slot_bounds(self.session, slot_id)
                return CommandResult(True, True, "Detecção automática do Smart Slot restaurada.", {"slot_id": slot_id, "bounds": bounds})
            if name in {"mark_smart_slot_non_product", "delete_smart_slot"}:
                slot_id = str(command.get("slot_id") or "")
                if slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Smart Slot não encontrado.")
                reason = "manual-non-product" if name == "mark_smart_slot_non_product" else "manual-slot-delete"
                mark_slot_non_product(self.session, slot_id, reason=reason)
                return CommandResult(True, True, "Smart Slot removido semanticamente; conteúdo visual preservado.", {"slot_id": slot_id})
            if name == "merge_smart_slots":
                source_slot_id = str(command.get("source_slot_id") or command.get("slot_id") or "")
                target_slot_id = str(command.get("target_slot_id") or "")
                if source_slot_id not in self.session.page.slots or target_slot_id not in self.session.page.slots:
                    return CommandResult(False, False, "Smart Slot de origem/destino não encontrado.")
                merged = merge_slot_manually(self.session, source_slot_id, target_slot_id)
                return CommandResult(True, True, "Smart Slot decorativo associado ao produto.", {"source_slot_id": source_slot_id, "target_slot_id": target_slot_id, "merged_members": merged})
            if name == "undo":
                changed = self.session.undo()
                return CommandResult(True, changed, "Desfeito." if changed else "Nada para desfazer.")
            if name == "redo":
                changed = self.session.redo()
                return CommandResult(True, changed, "Refeito." if changed else "Nada para refazer.")
            return CommandResult(False, False, f"Comando desconhecido: {name}")
        except Exception as exc:
            # ValueError é recado para a pessoa; os outros mostram o tipo, para dar para investigar.
            return CommandResult(False, False, str(exc) if type(exc) is ValueError else f"{type(exc).__name__}: {exc}")

    def _selection_target(self, node_id: str, scope: str) -> tuple[list[str], str]:
        page = self.session.page
        if scope in {"node", "exact", "none"}:
            return [node_id], ""
        if scope == "card":
            node = page.node(node_id)
            block_id = str(node.metadata.get("semantic_product_card_id") or "") if node is not None else ""
            members = semantic_member_ids(page, block_id) if block_id else []
            return (members or [node_id]), block_id if members else ""

        price_id = semantic_owner(page, node_id, prefer_card=False)
        price_members = semantic_member_ids(page, price_id) if price_id else []
        if price_members:
            return price_members, price_id

        card_id = semantic_owner(page, node_id, prefer_card=True)
        card = semantic_block(page, card_id) if card_id else None
        if card and bool((card.get("metadata") or {}).get("recovered")):
            card_members = semantic_member_ids(page, card_id)
            if card_members:
                return card_members, card_id

        return [node_id], ""

    def _apply_selection(
        self,
        node_ids: list[str],
        *,
        anchor_id: str,
        additive: bool,
        toggle: bool,
    ) -> None:
        valid = {node_id for node_id in node_ids if node_id in self.session.page.nodes}
        if not valid:
            return
        if toggle:
            if valid.issubset(self.session.selection):
                self.session.selection.difference_update(valid)
            else:
                self.session.selection.update(valid)
        elif additive:
            self.session.selection.update(valid)
        else:
            self.session.selection = set(valid)
        self.session.anchor_id = anchor_id if anchor_id in self.session.selection else next(iter(self.session.selection), None)

    def _copy_selection(self) -> int:
        roots = list(self.session._selection_roots(editable_only=False))
        if not roots:
            return 0
        page = self.session.page
        nodes: dict[str, GraphicsNode] = {}
        for root in roots:
            for node_id in self.session._tree_ids(root.id):
                node = page.node(node_id)
                if node is not None:
                    nodes[node_id] = copy.deepcopy(node)
        source_blocks_raw = page.metadata.get("semantic_blocks")
        self._clipboard = {
            "root_ids": [root.id for root in roots],
            "nodes": nodes,
            "slots": copy.deepcopy(list(page.slots.values())),
            "blocks": copy.deepcopy(source_blocks_raw) if isinstance(source_blocks_raw, dict) else {},
        }
        return len(nodes)

    def _paste_clipboard(self, dx: float, dy: float) -> tuple[list[str], list[str]]:
        clipboard = self._clipboard
        if not clipboard:
            return [], []
        source_nodes = dict(clipboard.get("nodes") or {})
        root_ids = [str(node_id) for node_id in clipboard.get("root_ids") or []]
        if not source_nodes or not root_ids:
            return [], []
        mapping: dict[str, str] = {}
        created: list[str] = []
        slot_ids: list[str] = []
        source_slots = copy.deepcopy(list(clipboard.get("slots") or []))
        source_blocks = copy.deepcopy(dict(clipboard.get("blocks") or {}))

        with self.session.transaction("Colar elementos"):
            for root_id in root_ids:
                if root_id not in source_nodes:
                    continue
                created.append(self._paste_tree_snapshot(root_id, None, dx, dy, mapping, source_nodes))
            slot_ids = self._duplicate_semantic_state(mapping, source_slots, source_blocks)

        self.session.selection = set(created)
        self.session.anchor_id = created[-1] if created else None
        return created, slot_ids

    def _paste_tree_snapshot(
        self,
        node_id: str,
        new_parent_id: str | None,
        dx: float,
        dy: float,
        mapping: dict[str, str],
        source_nodes: dict[str, GraphicsNode],
    ) -> str:
        source = source_nodes[node_id]
        clone = source.clone()
        clone.transform.x += float(dx)
        clone.transform.y += float(dy)
        clone.z_index += 1
        mapping[node_id] = clone.id
        self.session.page.add_node(clone, parent_id=new_parent_id)
        for child_id in source.children:
            if child_id in source_nodes:
                self._paste_tree_snapshot(child_id, clone.id, dx, dy, mapping, source_nodes)
        return clone.id

    def _duplicate_selected_with_semantics(self, dx: float, dy: float) -> tuple[list[str], list[str]]:
        roots = list(self.session._selection_roots(editable_only=False))
        if not roots:
            return [], []
        page = self.session.page
        source_slots = copy.deepcopy(list(page.slots.values()))
        source_blocks_raw = page.metadata.get("semantic_blocks")
        source_blocks = copy.deepcopy(source_blocks_raw) if isinstance(source_blocks_raw, dict) else {}
        created: list[str] = []
        mapping: dict[str, str] = {}
        slot_ids: list[str] = []

        with self.session.transaction("Duplicar elementos"):
            for node in roots:
                tree_mapping: dict[str, str] = {}
                self.session._duplicate_tree(node.id, node.parent_id, float(dx), float(dy), tree_mapping)
                mapping.update(tree_mapping)
                created.append(tree_mapping[node.id])
            slot_ids = self._duplicate_semantic_state(mapping, source_slots, source_blocks)

        self.session.selection = set(created)
        self.session.anchor_id = created[-1] if created else None
        return created, slot_ids

    def _duplicate_semantic_state(
        self,
        mapping: dict[str, str],
        source_slots: list[Any],
        source_blocks: dict[str, Any],
    ) -> list[str]:
        if not mapping:
            return []
        page = self.session.page

        for clone_id in mapping.values():
            node = page.node(clone_id)
            if node is None:
                continue
            node.metadata.pop("semantic_price_block_id", None)
            node.metadata.pop("semantic_price_role", None)
            node.metadata.pop("semantic_product_card_id", None)
            node.metadata.pop("semantic_recovered_editable", None)
            node.metadata.pop("semantic_source_locked", None)
            node.style.pop("semantic_price_block_id", None)
            node.style.pop("semantic_price_role", None)

        page_blocks_raw = page.metadata.get("semantic_blocks")
        if not isinstance(page_blocks_raw, dict):
            page_blocks_raw = {}
            page.metadata["semantic_blocks"] = page_blocks_raw
        created_slots: list[str] = []

        for source_slot in source_slots:
            bound_ids = {str(node_id) for node_id in source_slot.node_by_role.values() if str(node_id)}
            extras = source_slot.metadata.get("extra_bindings")
            if isinstance(extras, dict):
                for node_ids in extras.values():
                    if isinstance(node_ids, (list, tuple, set)):
                        bound_ids.update(str(node_id) for node_id in node_ids if str(node_id))
                    elif node_ids:
                        bound_ids.add(str(node_ids))
            if not bound_ids or not bound_ids.issubset(mapping):
                continue

            new_slot = copy.deepcopy(source_slot)
            new_slot.id = _id("slot")
            new_slot.page_id = page.id
            new_slot.node_by_role = {
                str(role): mapping[str(node_id)]
                for role, node_id in source_slot.node_by_role.items()
                if str(node_id) in mapping
            }
            new_slot.metadata = copy.deepcopy(source_slot.metadata)
            new_slot.metadata["semantic_recovered"] = False
            new_slot.metadata["duplicated_from_slot_id"] = source_slot.id
            new_slot.metadata.pop("semantic_product_card_id", None)
            new_slot.metadata.pop("semantic_price_block_ids", None)
            source_group_id = str(new_slot.metadata.get("source_group_id") or "")
            if source_group_id in mapping:
                new_slot.metadata["source_group_id"] = mapping[source_group_id]
            extra_bindings = new_slot.metadata.get("extra_bindings")
            if isinstance(extra_bindings, dict):
                remapped_extras: dict[str, Any] = {}
                for role, node_ids in extra_bindings.items():
                    if isinstance(node_ids, (list, tuple, set)):
                        remapped_extras[str(role)] = [mapping[str(node_id)] for node_id in node_ids if str(node_id) in mapping]
                    elif str(node_ids) in mapping:
                        remapped_extras[str(role)] = mapping[str(node_ids)]
                new_slot.metadata["extra_bindings"] = remapped_extras
            page.slots[new_slot.id] = new_slot

            source_slot_blocks = [
                (str(block_id), block)
                for block_id, block in source_blocks.items()
                if isinstance(block, dict) and str(block.get("slot_id") or "") == source_slot.id
            ]
            block_id_map: dict[str, str] = {}
            price_index = 0
            for old_block_id, block in source_slot_blocks:
                kind = str(block.get("kind") or "")
                if kind == "product_card":
                    new_block_id = f"productcard:{new_slot.id}"
                elif kind == "price_block":
                    price_index += 1
                    suffix = "app-price" if "app-price" in old_block_id else "price" if price_index == 1 else f"price-{price_index}"
                    new_block_id = f"priceblock:{new_slot.id}:{suffix}"
                else:
                    new_block_id = _id("semantic")
                block_id_map[old_block_id] = new_block_id

            new_price_ids: list[str] = []
            new_product_id = ""
            for old_block_id, source_block in source_slot_blocks:
                new_block = copy.deepcopy(source_block)
                new_block_id = block_id_map[old_block_id]
                kind = str(new_block.get("kind") or "")
                new_block["id"] = new_block_id
                new_block["slot_id"] = new_slot.id
                new_block["members"] = [mapping[str(node_id)] for node_id in source_block.get("members") or [] if str(node_id) in mapping]
                roles: dict[str, list[str]] = {}
                for role, node_ids in dict(source_block.get("roles") or {}).items():
                    roles[str(role)] = [mapping[str(node_id)] for node_id in node_ids if str(node_id) in mapping]
                new_block["roles"] = roles
                geometry = dict(source_block.get("template_geometry") or {})
                new_block["template_geometry"] = {
                    mapping[str(node_id)]: copy.deepcopy(value)
                    for node_id, value in geometry.items()
                    if str(node_id) in mapping
                }
                bounds = page.bounds(new_block["members"])
                if bounds is not None:
                    new_block["bounds"] = {
                        "x": bounds.x,
                        "y": bounds.y,
                        "width": bounds.width,
                        "height": bounds.height,
                    }
                metadata = copy.deepcopy(source_block.get("metadata") or {})
                for key in ("source_group_id", "name_node_id", "image_node_id"):
                    node_id = str(metadata.get(key) or "")
                    if node_id in mapping:
                        metadata[key] = mapping[node_id]
                content_members = metadata.get("content_members")
                if isinstance(content_members, list):
                    metadata["content_members"] = [mapping[str(node_id)] for node_id in content_members if str(node_id) in mapping]
                price_blocks = metadata.get("price_blocks")
                if isinstance(price_blocks, list):
                    metadata["price_blocks"] = [block_id_map.get(str(block_id), str(block_id)) for block_id in price_blocks]
                metadata["smart_slot_id"] = new_slot.id
                metadata["duplicated_from_block_id"] = old_block_id
                if "stable_key" in metadata:
                    metadata["stable_key"] = new_slot.id
                new_block["metadata"] = metadata
                page_blocks_raw[new_block_id] = new_block

                if kind == "price_block":
                    new_price_ids.append(new_block_id)
                    for role, node_ids in roles.items():
                        for node_id in node_ids:
                            node = page.node(node_id)
                            if node is None:
                                continue
                            node.metadata["semantic_price_block_id"] = new_block_id
                            node.metadata["semantic_price_role"] = role
                            if node.kind is NodeKind.TEXT:
                                node.style["semantic_price_block_id"] = new_block_id
                                node.style["semantic_price_role"] = role
                elif kind == "product_card":
                    new_product_id = new_block_id
                    semantic_members = set(new_block.get("members") or [])
                    semantic_members.update(metadata.get("content_members") or [])
                    for node_ids in roles.values():
                        semantic_members.update(node_ids)
                    for node_id in semantic_members:
                        node = page.node(str(node_id))
                        if node is not None:
                            node.metadata["semantic_product_card_id"] = new_block_id

            if new_product_id:
                new_slot.metadata["semantic_product_card_id"] = new_product_id
            new_slot.metadata["semantic_price_block_ids"] = new_price_ids
            created_slots.append(new_slot.id)

        return created_slots

    def _resize_handle(self, command: dict[str, Any]) -> CommandResult:
        node_id = str(command.get("node_id") or self.session.anchor_id or ""); node = self.session.page.node(node_id)
        if node is None or node.locked:
            return CommandResult(False, False, "Elemento não editável.")
        handle = str(command.get("handle") or "se").lower(); dx = float(command.get("dx") or 0); dy = float(command.get("dy") or 0); keep_ratio = bool(command.get("keep_ratio", False)); min_size = max(1.0, float(command.get("min_size") or 4.0))
        t = node.transform; x, y, w, h = t.x, t.y, t.width, t.height; right, bottom = x + w, y + h; nx, ny, nr, nb = x, y, right, bottom
        if "w" in handle: nx = min(right - min_size, x + dx)
        if "e" in handle: nr = max(x + min_size, right + dx)
        if "n" in handle: ny = min(bottom - min_size, y + dy)
        if "s" in handle: nb = max(y + min_size, bottom + dy)
        nw, nh = nr - nx, nb - ny
        if keep_ratio and w > 0 and h > 0:
            ratio = w / h
            if ("e" in handle or "w" in handle) and not ("n" in handle or "s" in handle): nh = nw / ratio; nb = ny + nh
            elif ("n" in handle or "s" in handle) and not ("e" in handle or "w" in handle): nw = nh * ratio; nr = nx + nw
            else:
                if abs(nw - w) / max(w, 1) >= abs(nh - h) / max(h, 1): nh = nw / ratio
                else: nw = nh * ratio
                if "w" in handle: nx = right - nw
                else: nr = x + nw
                if "n" in handle: ny = bottom - nh
                else: nb = y + nh
        self.session.resize_node(node_id, x=nx, y=ny, width=max(min_size, nw), height=max(min_size, nh), min_size=min_size)
        return CommandResult(True, True, "Elemento redimensionado.")


def _optional_float(data: dict[str, Any], key: str) -> float | None:
    if key not in data or data[key] is None or data[key] == "": return None
    return float(data[key])


def _optional_bool(data: dict[str, Any], key: str) -> bool | None:
    if key not in data or data[key] is None: return None
    return bool(data[key])
