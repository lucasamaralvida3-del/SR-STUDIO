from __future__ import annotations

"""Páginas, guias, aba TV e modelos de página.

Parte do ``GraphicsCommandRouter``: cada método atende um comando (ver ``command_router.py``).
"""

from dataclasses import asdict
from typing import Any

from .command_result import CommandResult


class PageCommands:
    def _cmd_add_page(self, name: str, command: dict[str, Any]) -> CommandResult:
        page_id = self.session.add_page(name=str(command.get("name_value") or "") or None, duplicate_active=name == "duplicate_page")
        return CommandResult(True, True, "Página criada.", {"page_id": page_id})

    def _cmd_select_page(self, name: str, command: dict[str, Any]) -> CommandResult:
        page_id = str(command.get("page_id") or "")
        if self.session.document.page(page_id) is None:
            return CommandResult(False, False, "Página inexistente.")
        self.session.document.active_page_id = page_id; self.session.clear_selection()
        return CommandResult(True, False, "Página selecionada.")

    def _cmd_delete_page(self, name: str, command: dict[str, Any]) -> CommandResult:
        document = self.session.document
        if len(document.pages) <= 1:
            if command.get("blank"):  # a tela pede para a única página virar uma página em branco
                return self._cmd_delete_all_pages(name, command)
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
            f"Página {page_index + 1} excluída. {len(document.pages)} no encarte.",
            {
                "page_id": page_id,
                "active_page_id": document.active_page_id,
                "page_ids": [page.id for page in document.pages],
            },
        )

    def _cmd_delete_all_pages(self, name: str, command: dict[str, Any]) -> CommandResult:
        """Recomeça o encarte: fica uma página em branco; os produtos da planilha continuam na lista."""
        from .model import GraphicsPage
        document = self.session.document
        count, first = len(document.pages), document.pages[0]
        if count == 1 and not first.nodes and not first.slots:
            return CommandResult(True, False, "O encarte já está vazio.", {"page_ids": [first.id], "removed": 0})
        with self.session.transaction("Excluir todas as páginas" if count > 1 else "Excluir página"):
            page = GraphicsPage(width=first.width, height=first.height, name="Página 1")
            document.pages[:] = [page]
            document.active_page_id = page.id
        self.session.clear_selection()
        message = f"{count} páginas excluídas." if count > 1 else "Página excluída."
        return CommandResult(True, True, f"{message} Os produtos continuam na lista.",
                             {"page_ids": [page.id], "active_page_id": page.id, "removed": count})

    def _cmd_reorder_page(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_add_guide(self, name: str, command: dict[str, Any]) -> CommandResult:
        axis = str(command.get("axis") or "x").lower(); value = float(command.get("value") or 0)
        with self.session.transaction("Adicionar guia"):
            target = self.session.page.guides_x if axis in {"x", "v", "vertical"} else self.session.page.guides_y
            if value not in target:
                target.append(value); target.sort()
        return CommandResult(True, True, "Guia adicionada.")

    def _cmd_remove_guide(self, name: str, command: dict[str, Any]) -> CommandResult:
        axis = str(command.get("axis") or "x").lower(); value = float(command.get("value") or 0); tolerance = float(command.get("tolerance") or 0.5); changed = False
        with self.session.transaction("Remover guia"):
            target = self.session.page.guides_x if axis in {"x", "v", "vertical"} else self.session.page.guides_y
            match = next((item for item in target if abs(item - value) <= tolerance), None)
            if match is not None:
                target.remove(match); changed = True
        return CommandResult(True, changed, "Guia removida." if changed else "Guia não encontrada.")

    def _cmd_set_snap(self, name: str, command: dict[str, Any]) -> CommandResult:
        for key in ("enabled", "snap_page", "snap_objects", "snap_guides", "grid_enabled"):
            if key in command:
                setattr(self.snap, key, bool(command[key]))
        if "grid_spacing" in command:
            self.snap.grid_spacing = max(0.1, float(command["grid_spacing"]))
        if "tolerance_screen_px" in command:
            self.snap.tolerance_screen_px = max(0.1, float(command["tolerance_screen_px"]))
        return CommandResult(True, False, "Snap atualizado.", {"snap": asdict(self.snap)})

    def _cmd_save_style(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_delete_style(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .style_copy import delete_style
        delete_style(str(command.get("id") or ""))
        return CommandResult(True, False, "Estilo apagado. Os encartes já feitos com ele continuam iguais.")

    def _cmd_set_page_lead(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .page_lead import make_lead
        found = make_lead(self.session, str(command.get("slot_id") or ""), instead_of=str(command.get("instead_of") or ""))
        return CommandResult(True, found["changed"], f"{found['name']} é o destaque da página." if found["changed"]
                             else f"{found['name']} já é o destaque.", found)

    def _cmd_tv(self, name: str, command: dict[str, Any]) -> CommandResult:
        return self._panel(name, command)

    def _cmd_suggest_page_leads(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .page_lead import lead_every_page
        found = lead_every_page(self.session)
        return CommandResult(True, bool(found["pages"]), f"Destaque trocado em {found['pages']} página(s), pelo maior desconto."
                             if found["pages"] else "Os maiores descontos já estão em destaque.", found)

    def _cmd_layout_options(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .layout_swap import layout_options
        return CommandResult(True, False, "", layout_options(self.session.page))

    def _cmd_swap_page_layout(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .layout_swap import swap_page_layout
        page_id = str(command.get("page_id") or "")
        if page_id and not any(item.id == page_id for item in self.session.document.pages):
            return CommandResult(False, False, "Página não encontrada.")
        found = swap_page_layout(self.session, str(command.get("layout_id") or ""), page_id=page_id)
        return CommandResult(True, True, "Layout trocado. Fundo, logo, produtos e fotos foram mantidos.", found)

    def _cmd_apply_library_layout(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .layout_library import apply_library_layout
        found = apply_library_layout(self.session, str(command.get("layout_id") or ""),
                                     fill=bool(command.get("fill", True)))
        message = "Layout aplicado."
        if found["pages"] > 1:
            message = f"Layout aplicado em {found['pages']} páginas para não perder nenhum produto."
        return CommandResult(True, True, message, found)


COMMANDS = {
    "add_page": "_cmd_add_page",
    "duplicate_page": "_cmd_add_page",
    "select_page": "_cmd_select_page",
    "delete_page": "_cmd_delete_page",
    "delete_all_pages": "_cmd_delete_all_pages",
    "reorder_page": "_cmd_reorder_page",
    "add_guide": "_cmd_add_guide",
    "remove_guide": "_cmd_remove_guide",
    "set_snap": "_cmd_set_snap",
    "save_style": "_cmd_save_style",
    "delete_style": "_cmd_delete_style",
    "set_page_lead": "_cmd_set_page_lead",
    "tv_": "_cmd_tv",
    "suggest_page_leads": "_cmd_suggest_page_leads",
    "layout_options": "_cmd_layout_options",
    "swap_page_layout": "_cmd_swap_page_layout",
    "apply_library_layout": "_cmd_apply_library_layout",
}
