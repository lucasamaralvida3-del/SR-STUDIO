from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import uuid4
import copy
import json

from .command_result import CommandResult
from .commands_items import COMMANDS as ITEMS, ItemCommands
from .commands_offers import COMMANDS as OFFERS, OfferCommands
from .commands_pages import COMMANDS as PAGES, PageCommands
from .commands_slots import COMMANDS as SLOTS, SlotCommands
from .geometry import SnapSettings
from .id_repair import repair_legacy_cross_page_ids
from .model import GraphicsNode, NodeKind, _id
from .operations import GraphicsSession
from .semantic_blocks import semantic_block, semantic_member_ids, semantic_owner


COMMANDS = {**ITEMS, **PAGES, **OFFERS, **SLOTS}
MEASURES = frozenset({"x", "y", "dx", "dy", "width", "height", "font_size", "min_size", "size", "angle", "radius", "opacity", "zoom", "factor", "font_factor", "stroke_width", "curve", "grid_spacing", "line_height", "letter_spacing", "rotation"})
MOST = 100_000  # uma peça maior que isto esgotava a memória do computador ao ser desenhada


def _numbers_ok(command: dict[str, Any]) -> bool:
    """Medida infinita, "nan" ou enorme nunca entra no encarte: a tela parava de atualizar até fechar."""
    for key in MEASURES & command.keys():
        value = command[key]
        try:
            number = float(value) if isinstance(value, (int, float, str)) else 0.0
        except (ValueError, OverflowError):
            continue  # texto que não é número: o próprio comando explica
        if not abs(number) <= MOST:
            return False
    return True


class GraphicsCommandRouter(ItemCommands, PageCommands, OfferCommands, SlotCommands):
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

    def _scene(self) -> dict[str, Any]:
        """O encarte inteiro. Logo depois de mover uma peça, aproveita a cópia que o Desfazer acabou de guardar."""
        document, kept = self.session.document, self.session.fresh
        self.session.fresh = None
        if (kept is None or kept["id"] != document.id or [page["id"] for page in kept["pages"]] != [page.id for page in document.pages]
                or kept["active_page_id"] != document.active_page_id or kept["metadata"] != document.metadata):
            return document.to_dict()
        # O que está no Desfazer nunca muda: a tela ganha peças próprias, e as anotações também, porque recebem o endereço da prévia.
        return {**kept, "pages": [{**page, "nodes": {key: {**node, "metadata": dict(node["metadata"])} for key, node in page["nodes"].items()}}
                                  for page in kept["pages"]]}

    def payload(self) -> dict[str, Any]:
        from .auto_promotion import HighlightStore
        scene = self._scene()
        # A lista que espera decisão não é desenhada: a tela só precisa saber que ela existe.
        scene["metadata"] = {key: value for key, value in scene["metadata"].items() if key != "pending_products"}
        selected = set(self.session.selection)
        for item in scene["pages"]:  # em todas: trocar de página não pode mudar as peças que a tela já tem
            for node in item["nodes"].values():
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
            if not _numbers_ok(command):
                return json.dumps(CommandResult(False, False, "Esse número não serve: use um valor até 100 mil.").to_dict(), ensure_ascii=False)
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
                shared = {"campaigns", "themes", "previews", "cities", "models", "layout_sources"}
                rows.append({**{key: value for key, value in part.payload.items() if key not in shared},
                             "key": section["key"], "title": section["title"], "label": section["label"],
                             "count": part.payload["total"]})
            whole.payload["sections"] = rows
            return whole
        chosen = {str(item.get("key")): item for item in command.get("sections") or [] if isinstance(item, dict)}
        page_ids: list[str] = []
        missing: list[str] = []
        before = {page.id for page in self.session.document.pages}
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
            if command.get("replace_pages"):
                self._drop_pages(before - set(page_ids), page_ids)
            self.session.document.active_page_id = page_ids[0]
            self.session.clear_selection()
        message = f"Encarte montado: {len(page_ids)} páginas em {len(sections)} enunciados."
        if missing:
            message += f" ATENÇÃO: {len(missing)} produto(s) sem preço."
        return CommandResult(True, True, message, {"page_ids": page_ids, "missing_price": missing})

    def _drop_pages(self, old: set[str], new: list[str]) -> None:
        """Montagem nova no lugar da antiga: as páginas de antes saem na mesma ação, com desfazer."""
        document = self.session.document
        if not new:
            return
        document.pages[:] = [page for page in document.pages if page.id not in old]
        if document.page(document.active_page_id) is None:
            document.active_page_id = new[0]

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
        self.session.fresh = None
        name = str(command.get("name") or "").strip().lower()
        if not name:
            return CommandResult(False, False, "Comando vazio.")
        handler = COMMANDS.get(name) or (COMMANDS["tv_"] if name.startswith("tv_") else None)
        try:
            if handler is None:
                return CommandResult(False, False, f"Comando desconhecido: {name}")
            return getattr(self, handler)(name, command)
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
