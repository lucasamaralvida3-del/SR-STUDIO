from __future__ import annotations

"""Peças da página: escolher, mover, texto, formas, foto e efeitos.

Parte do ``GraphicsCommandRouter``: cada método atende um comando (ver ``command_router.py``).
"""

from pathlib import Path
from typing import Any

from .command_result import CommandResult, _optional_bool, _optional_float
from .geometry import SnapEngine
from .image_replace import replace_image_source
from .model import GraphicsNode, NodeKind, Transform
from .semantic_blocks import semantic_block


class ItemCommands:
    def _cmd_select(self, name: str, command: dict[str, Any]) -> CommandResult:
        node_id = str(command.get("node_id") or "")
        if not node_id:
            return CommandResult(False, False, "Selecione um elemento.")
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

    def _cmd_clear_selection(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.clear_selection()
        return CommandResult(True, False, "Seleção limpa.")

    def _cmd_move(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_resize(self, name: str, command: dict[str, Any]) -> CommandResult:
        node_id = str(command.get("node_id") or self.session.anchor_id or "")
        if not node_id:
            return CommandResult(False, False, "Nenhum elemento selecionado.")
        if self.session.page.node(node_id) is None:
            return CommandResult(False, False, "Elemento inexistente.")
        self.session.resize_node(node_id, x=_optional_float(command, "x"), y=_optional_float(command, "y"), width=_optional_float(command, "width"), height=_optional_float(command, "height"), min_size=float(command.get("min_size") or 1.0))
        return CommandResult(True, True, "Elemento redimensionado.")

    def _cmd_resize_handle(self, name: str, command: dict[str, Any]) -> CommandResult:
        return self._resize_handle(command)

    def _cmd_rotate(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.rotate_selected(float(command.get("angle") or 0), relative=bool(command.get("relative", False)), snap=_optional_float(command, "snap"))
        return CommandResult(True, bool(self.session.selection), "Rotação aplicada.")

    def _cmd_opacity(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.set_opacity(float(command.get("value", 1.0)))
        return CommandResult(True, bool(self.session.selection), "Opacidade atualizada.")

    def _cmd_lock(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.lock_selected(bool(command.get("value", True)))
        return CommandResult(True, bool(self.session.selection), "Bloqueio atualizado.")

    def _cmd_hide(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.hide_selected(bool(command.get("value", True)))
        return CommandResult(True, bool(self.session.selection), "Visibilidade atualizada.")

    def _cmd_layer(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.layer_selected(str(command.get("mode") or "front"))
        return CommandResult(True, bool(self.session.selection), "Camada atualizada.")

    def _cmd_align(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.align_selected(str(command.get("mode") or "left"))
        return CommandResult(True, len(self.session.selection) >= 2, "Alinhamento aplicado.")

    def _cmd_distribute(self, name: str, command: dict[str, Any]) -> CommandResult:
        self.session.distribute_selected(str(command.get("axis") or "horizontal"))
        return CommandResult(True, len(self.session.selection) >= 3, "Distribuição aplicada.")

    def _cmd_group(self, name: str, command: dict[str, Any]) -> CommandResult:
        group_id = self.session.group_selected(str(command.get("name_value") or "Grupo"))
        return CommandResult(True, bool(group_id), "Elementos agrupados." if group_id else "Selecione dois ou mais elementos.", {"group_id": group_id})

    def _cmd_ungroup(self, name: str, command: dict[str, Any]) -> CommandResult:
        count = self.session.ungroup_selected()
        return CommandResult(True, count > 0, "Grupo desfeito." if count else "Nenhum grupo selecionado.", {"count": count})

    def _cmd_duplicate(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_copy(self, name: str, command: dict[str, Any]) -> CommandResult:
        count = self._copy_selection()
        return CommandResult(
            True,
            False,
            f"{count} elemento(s) copiado(s)." if count else "Nada selecionado para copiar.",
            {"count": count, "clipboard_available": bool(self._clipboard)},
        )

    def _cmd_paste(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_delete(self, name: str, command: dict[str, Any]) -> CommandResult:
        count = self.session.delete_selected()
        return CommandResult(True, count > 0, "Elementos excluídos." if count else "Nada selecionado.", {"count": count})

    def _cmd_edit_text(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import write_city, write_date, write_name
        node_id, text = str(command.get("node_id") or self.session.anchor_id or ""), str(command.get("text") or "")
        if write_date(self.session, node_id, text):
            others = len(self.session.document.pages) > 1
            return CommandResult(True, True, "Validade mudada nesta página." + (" Para mudar em todas, use Fundos." if others else ""))
        last = self.session.history.last
        if not write_name(self.session, node_id, text):
            with self.session.transaction("Editar texto"):
                self.session.set_text(node_id, text)
                write_city(self.session, node_id, text)
                slot = next((slot for slot in self.session.page.slots.values() if slot.node_by_role.get("unit") == node_id), None)
                if slot is not None:  # a página que se rearruma não volta à unidade da planilha
                    slot.metadata["typed"] = {**(slot.metadata.get("typed") or {}), "unit": " ".join(text.split())}
        return CommandResult(True, self.session.history.last is not last, "Texto atualizado.")

    def _cmd_add_text(self, name: str, command: dict[str, Any]) -> CommandResult:
        from . import free_text
        from .direct_edit import top_layer
        above = top_layer(self.session.page) + 1  # nascia atrás das ofertas
        with self.session.transaction("Adicionar elemento"):
            node = self.session.add_text(str(command.get("text") or "Texto"), x=float(command.get("x") or 0), y=float(command.get("y") or 0), width=float(command.get("width") or 220), height=float(command.get("height") or 60), name=str(command.get("name_value") or "Texto"))
            node.z_index = above
            free_text.readable(self.session.document, self.session.page, node)
        return CommandResult(True, True, "Texto adicionado.", {"node_id": node.id})

    def _cmd_add_ready_text(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .ready_texts import add
        node = add(self.session, str(command.get("text_id") or ""), _optional_float(command, "x"), _optional_float(command, "y"))
        return CommandResult(True, True, f"{node.name} na página. Duplo clique para escrever outra coisa.", {"node_id": node.id})

    def _cmd_add_rect(self, name: str, command: dict[str, Any]) -> CommandResult:
        node = GraphicsNode(kind=NodeKind.RECT, name=str(command.get("name_value") or "Retângulo"), transform=Transform(x=float(command.get("x") or 0), y=float(command.get("y") or 0), width=float(command.get("width") or 180), height=float(command.get("height") or 120)), style={"fill": str(command.get("fill") or "#FFFFFF"), "stroke": str(command.get("stroke") or "transparent"), "stroke_width": float(command.get("stroke_width") or 0), "radius": float(command.get("radius") or 0)})
        from .direct_edit import top_layer
        node.z_index = top_layer(self.session.page) + 1
        self.session.add_node(node, label="Adicionar forma")
        return CommandResult(True, True, "Forma adicionada.", {"node_id": node.id})

    def _cmd_crop(self, name: str, command: dict[str, Any]) -> CommandResult:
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
        return CommandResult(True, True, "Recorte atualizado.", {"node_id": node_id})

    def _cmd_replace_image(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_select_many(self, name: str, command: dict[str, Any]) -> CommandResult:
        ids = [str(item) for item in command.get("node_ids") or []]
        ids = [item for item in ids if self.session.page.node(item) is not None
               and not self.session.effective_locked(item)]
        if not command.get("additive"):
            self.session.clear_selection()
        for item in ids:
            self.session.select(item, additive=True)
        return CommandResult(True, False, f"{len(ids)} elemento(s) selecionado(s).", {"count": len(ids)})

    def _cmd_scale_element(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import scale_element
        scale_element(self.session, str(command.get("node_id") or ""), command)
        return CommandResult(True, True, "Tamanho atualizado.")

    def _cmd_text_style(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import update_text_style
        count = update_text_style(self.session, command)
        return CommandResult(True, True, "Texto formatado.", {"count": count})

    def _cmd_add_shape(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import top_layer
        from .vector_shapes import shape_node
        node = shape_node(str(command.get("shape") or ""), float(command.get("x") or self.session.page.width / 2), float(command.get("y") or self.session.page.height / 2),
                          max(8.0, float(command.get("size") or self.session.page.width / 4)), str(command.get("fill") or "#E11D2E"))
        node.z_index = top_layer(self.session.page) + 1
        self.session.add_node(node, label="Adicionar forma")
        return CommandResult(True, True, f"{node.name} na página.", {"node_id": node.id})

    def _cmd_add_drawing(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import top_layer
        from .vector_shapes import pen_node
        node = pen_node(command.get("points"), bool(command.get("closed")), command.get("style"))
        node.z_index = top_layer(self.session.page) + 1
        self.session.add_node(node, label="Desenhar com a caneta")
        return CommandResult(True, True, "Desenho na página.", {"node_id": node.id})

    def _cmd_edit_drawing(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import _editable
        from .vector_shapes import draw_anchors
        node = _editable(self.session, str(command.get("node_id") or ""))
        if not node.metadata.get("custom_path"):
            raise ValueError("Este item não é um desenho.")
        with self.session.transaction("Mexer no desenho"):
            draw_anchors(node, command.get("points"), bool(command.get("closed")))
        return CommandResult(True, True, "Desenho atualizado.", {"node_id": node.id})

    def _cmd_shape_style(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_set_opacity(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .effects_desk import targets
        from .hand_changes import mark
        nodes, value = targets(self.session), max(0.0, min(1.0, float(command.get("opacity") or 0)))
        if not nodes:
            raise ValueError("Selecione um item.")
        last = self.session.history.last
        with self.session.transaction("Transparência"):
            for node in nodes:
                mark(node, opacity=value)
                node.opacity = value
        self.session.history.join(str(command.get("drag") or ""), since=last)
        return CommandResult(True, True, f"Transparência: {round(100 - value * 100)}%.", {"count": len(nodes)})

    def _cmd_add_psd_page(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .psd_pages import add_psd_page
        page_id, count = add_psd_page(self.session, dict(command.get("found") or {}))
        return CommandResult(True, True, f"PSD aberto em uma página nova, com {count} camadas." if count != 1 else "PSD aberto em uma página nova.", {"page_id": page_id, "count": count})

    def _cmd_psd_text(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .psd_pages import text_from_layer
        node_id = text_from_layer(self.session, str(command.get("node_id") or self.session.anchor_id or ""))
        return CommandResult(True, True, "Agora é texto: dê dois cliques para escrever.", {"node_id": node_id})

    def _cmd_set_effects(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .effects_desk import apply
        last = self.session.history.last
        count = apply(self.session, command)
        self.session.history.join(str(command.get("drag") or ""), since=last)
        return CommandResult(True, True, "Efeito aplicado." if count == 1 else f"Efeito aplicado em {count} itens.", {"count": count})

    def _cmd_crop_photo(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import crop_photo
        crop_photo(self.session, str(command.get("node_id") or ""), command)
        return CommandResult(True, True, "Imagem cortada.")

    def _cmd_apply_photo_edit(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import apply_photo_edit
        apply_photo_edit(self.session, str(command.get("node_id") or ""), str(command.get("source") or ""), str(command.get("original") or ""))
        return CommandResult(True, True, "Foto editada.", {"node_id": str(command.get("node_id") or "")})

    def _cmd_add_image(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import add_image
        node = add_image(self.session, str(command.get("source") or ""),
                         x=_optional_float(command, "x"), y=_optional_float(command, "y"))
        return CommandResult(True, True, "Imagem adicionada.", {"node_id": node.id})

    def _cmd_remove_white_background(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_apply_cutout(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import apply_cutout
        pairs = [(str(source), str(cut)) for source, cut in command.get("pairs") or []]
        if pairs:  # as fotos da planilha, recortadas em segundo plano: um passo só no Ctrl+Z, e não um por foto
            last = self.session.history.last
            with self.session.transaction("Remover o fundo das fotos"):
                count = sum(apply_cutout(self.session, source, cut) for source, cut in pairs)
            self.session.history.join("recorte", since=last)
            return CommandResult(True, count > 0, "Fundo das fotos dos produtos removido.", {"count": count})
        last = self.session.history.last
        count = apply_cutout(self.session, str(command.get("source") or ""), str(command.get("cut") or ""), str(command.get("node_id") or ""))
        if command.get("joined"):  # a oferta acabou de entrar: Ctrl+Z tira a oferta, e não só o recorte
            self.session.history.absorb(last)
            return CommandResult(True, count > 0, "Fundo da foto removido. \"Devolver fundo\" traz de volta." if count else "", {"count": count})
        return CommandResult(True, count > 0, "Fundo removido. Ctrl+Z ou \"Devolver fundo\" traz de volta." if count else "A foto já tinha sido trocada.", {"count": count})

    def _cmd_restore_background(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .direct_edit import restore_background
        node_id = str(command.get("node_id") or self.session.anchor_id or "")
        original = restore_background(self.session, node_id)
        return CommandResult(True, True, "Fundo de volta. Esta foto não é mais recortada sozinha.", {"node_id": node_id, "source": original})

    def _cmd_undo(self, name: str, command: dict[str, Any]) -> CommandResult:
        changed = self.session.undo()
        return CommandResult(True, changed, "Desfeito." if changed else "Nada para desfazer.")

    def _cmd_redo(self, name: str, command: dict[str, Any]) -> CommandResult:
        changed = self.session.redo()
        return CommandResult(True, changed, "Refeito." if changed else "Nada para refazer.")


COMMANDS = {
    "select": "_cmd_select",
    "clear_selection": "_cmd_clear_selection",
    "move": "_cmd_move",
    "resize": "_cmd_resize",
    "resize_handle": "_cmd_resize_handle",
    "rotate": "_cmd_rotate",
    "opacity": "_cmd_opacity",
    "lock": "_cmd_lock",
    "hide": "_cmd_hide",
    "layer": "_cmd_layer",
    "align": "_cmd_align",
    "distribute": "_cmd_distribute",
    "group": "_cmd_group",
    "ungroup": "_cmd_ungroup",
    "duplicate": "_cmd_duplicate",
    "copy": "_cmd_copy",
    "paste": "_cmd_paste",
    "delete": "_cmd_delete",
    "edit_text": "_cmd_edit_text",
    "add_text": "_cmd_add_text",
    "add_ready_text": "_cmd_add_ready_text",
    "add_rect": "_cmd_add_rect",
    "crop": "_cmd_crop",
    "replace_image": "_cmd_replace_image",
    "select_many": "_cmd_select_many",
    "scale_element": "_cmd_scale_element",
    "text_style": "_cmd_text_style",
    "add_shape": "_cmd_add_shape",
    "add_drawing": "_cmd_add_drawing",
    "edit_drawing": "_cmd_edit_drawing",
    "shape_style": "_cmd_shape_style",
    "set_opacity": "_cmd_set_opacity",
    "add_psd_page": "_cmd_add_psd_page",
    "psd_text": "_cmd_psd_text",
    "set_effects": "_cmd_set_effects",
    "crop_photo": "_cmd_crop_photo",
    "apply_photo_edit": "_cmd_apply_photo_edit",
    "add_image": "_cmd_add_image",
    "remove_white_background": "_cmd_remove_white_background",
    "apply_cutout": "_cmd_apply_cutout",
    "restore_background": "_cmd_restore_background",
    "undo": "_cmd_undo",
    "redo": "_cmd_redo",
}
