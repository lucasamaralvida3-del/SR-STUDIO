from __future__ import annotations

"""Smart Slots e arte de campanha.

Parte do ``GraphicsCommandRouter``: cada método atende um comando (ver ``command_router.py``).
"""

from typing import Any
import copy

from .command_result import CommandResult, _optional_float
from .model import NodeKind
from .smart_slot_manual import mark_slot_non_product, merge_slot_manually, restore_auto_slot_bounds, set_manual_slot_bounds, snap_bounds_to_grid


class SlotCommands:
    def _cmd_add_item_slot(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_add_multi_item_slot(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .multi_item_strip import create_multi_item_strip
        result = create_multi_item_strip(
            self.session, count=int(command.get("count") or 5),
            price_mode=str(command.get("price_mode") or "auto"),
            x=_optional_float(command, "x"), y=_optional_float(command, "y"))
        return CommandResult(True, True, "Faixa Multi adicionada.", result)

    def _cmd_set_multi_item_count(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_duplicate_slot(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_set_item_price_mode(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .item_slots import set_reference_price_mode
        slot_id = str(command.get("slot_id") or "")
        if slot_id not in self.session.page.slots:
            return CommandResult(False, False, "Smart Slot não encontrado.")
        updated = set_reference_price_mode(
            self.session, [slot_id], str(command.get("mode") or "auto"))
        return CommandResult(True, bool(updated), "Modo de preço atualizado.", {"slot_ids": updated})

    def _cmd_set_product_image_count(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_add_library_slot(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .layout_library import add_library_slot
        slots = add_library_slot(self.session, str(command.get("library_id") or ""),
                                 x=_optional_float(command, "x"), y=_optional_float(command, "y"))
        return CommandResult(True, True, "Slot adicionado. Arraste um produto para dentro dele.",
                             {"slot_ids": [slot.id for slot in slots]})

    def _cmd_set_slot_theme(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_tools import apply_slot_theme
        all_slots = bool(command.get("entire_page", False))
        slot_id = str(command.get("slot_id") or "")
        if not all_slots and slot_id not in self.session.page.slots:
            return CommandResult(False, False, "Selecione um Smart Slot válido.")
        count = apply_slot_theme(
            self.session, str(command.get("theme") or "azul"),
            slot_ids=None if all_slots else [slot_id], entire_page=all_slots)
        return CommandResult(True, bool(count), "Cores dos Smart Slots atualizadas.", {"count": count})

    def _cmd_apply_campaign_preset(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_tools import apply_campaign_preset
        result = apply_campaign_preset(
            self.session, str(command.get("background_id") or ""))
        return CommandResult(True, True,
            "Campanha aplicada: fundo completo, logo e cores automáticas.",
            result)

    def _cmd_insert_gallery_art(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .flyer_gallery import insert_gallery_art
        node_id = insert_gallery_art(self.session, str(command.get("art_id") or ""))
        return CommandResult(True, True, "Arte inserida na página.", {"node_id": node_id})

    def _cmd_apply_campaign_seal(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_tools import apply_campaign_seal
        result = apply_campaign_seal(
            self.session, str(command.get("seal_id") or ""))
        return CommandResult(True, True,
            "Selo alterado e posicionado automaticamente.", result)

    def _cmd_import_campaign_pack(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_asset_library import import_campaign_pack, list_campaign_assets
        stats = import_campaign_pack(str(command.get("path") or ""))
        self._campaign_assets_cache = list_campaign_assets()
        return CommandResult(True, False,
            f'Acervo promocional importado: {stats["imported"]} imagens.',
            stats)

    def _cmd_set_campaign_art(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_tools import apply_campaign_art
        node_id = apply_campaign_art(
            self.session, str(command.get("kind") or ""),
            str(command.get("path") or ""),
            campaign_id=command.get("campaign_id"))
        return CommandResult(True, True, "Arte promocional aplicada.", {"node_id": node_id})

    def _cmd_set_campaign_date(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .campaign_tools import set_campaign_date
        displayed = set_campaign_date(
            self.session, mode=str(command.get("mode") or "auto"),
            value=command.get("value"))
        return CommandResult(True, True, "Data da promoção atualizada.", {"date": displayed})

    def _cmd_adjust_smart_slot(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_set_slot_typography(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_restore_smart_slot_auto(self, name: str, command: dict[str, Any]) -> CommandResult:
        slot_id = str(command.get("slot_id") or "")
        if slot_id not in self.session.page.slots:
            return CommandResult(False, False, "Smart Slot não encontrado.")
        bounds = restore_auto_slot_bounds(self.session, slot_id)
        return CommandResult(True, True, "Detecção automática do Smart Slot restaurada.", {"slot_id": slot_id, "bounds": bounds})

    def _cmd_mark_smart_slot_non_product(self, name: str, command: dict[str, Any]) -> CommandResult:
        slot_id = str(command.get("slot_id") or "")
        if slot_id not in self.session.page.slots:
            return CommandResult(False, False, "Smart Slot não encontrado.")
        reason = "manual-non-product" if name == "mark_smart_slot_non_product" else "manual-slot-delete"
        mark_slot_non_product(self.session, slot_id, reason=reason)
        return CommandResult(True, True, "Smart Slot removido semanticamente; conteúdo visual preservado.", {"slot_id": slot_id})

    def _cmd_merge_smart_slots(self, name: str, command: dict[str, Any]) -> CommandResult:
        source_slot_id = str(command.get("source_slot_id") or command.get("slot_id") or "")
        target_slot_id = str(command.get("target_slot_id") or "")
        if source_slot_id not in self.session.page.slots or target_slot_id not in self.session.page.slots:
            return CommandResult(False, False, "Smart Slot de origem/destino não encontrado.")
        merged = merge_slot_manually(self.session, source_slot_id, target_slot_id)
        return CommandResult(True, True, "Smart Slot decorativo associado ao produto.", {"source_slot_id": source_slot_id, "target_slot_id": target_slot_id, "merged_members": merged})


COMMANDS = {
    "add_item_slot": "_cmd_add_item_slot",
    "add_multi_item_slot": "_cmd_add_multi_item_slot",
    "set_multi_item_count": "_cmd_set_multi_item_count",
    "duplicate_slot": "_cmd_duplicate_slot",
    "set_item_price_mode": "_cmd_set_item_price_mode",
    "set_product_image_count": "_cmd_set_product_image_count",
    "add_library_slot": "_cmd_add_library_slot",
    "set_slot_theme": "_cmd_set_slot_theme",
    "apply_campaign_preset": "_cmd_apply_campaign_preset",
    "insert_gallery_art": "_cmd_insert_gallery_art",
    "apply_campaign_seal": "_cmd_apply_campaign_seal",
    "import_campaign_pack": "_cmd_import_campaign_pack",
    "set_campaign_art": "_cmd_set_campaign_art",
    "set_campaign_date": "_cmd_set_campaign_date",
    "adjust_smart_slot": "_cmd_adjust_smart_slot",
    "set_smart_slot_bounds": "_cmd_adjust_smart_slot",
    "set_slot_typography": "_cmd_set_slot_typography",
    "restore_smart_slot_auto": "_cmd_restore_smart_slot_auto",
    "mark_smart_slot_non_product": "_cmd_mark_smart_slot_non_product",
    "delete_smart_slot": "_cmd_mark_smart_slot_non_product",
    "merge_smart_slots": "_cmd_merge_smart_slots",
}
