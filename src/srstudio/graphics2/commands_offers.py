from __future__ import annotations

"""Ofertas: montar a promoção, conferir com a planilha, trocar produto e preço.

Parte do ``GraphicsCommandRouter``: cada método atende um comando (ver ``command_router.py``).
"""

from pathlib import Path
from typing import Any
from uuid import uuid4
import math

from .command_result import CommandResult, _optional_float
from .drop_target import find_drop_target
from .import_bridge import CanvaBindingService
from .model import NodeKind


class OfferCommands:
    def _cmd_apply_promotion_layout(self, name: str, command: dict[str, Any]) -> CommandResult:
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
        return CommandResult(True, True, "Layout aplicado.", {
            "slot_ids": list(layout.slot_ids),
            "reused_slot_ids": list(layout.reused_slot_ids),
            "created_slot_ids": list(layout.created_slot_ids),
            "root_node_ids": list(layout.root_node_ids)})

    def _cmd_preview_auto_promotion(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_preview_reference_promotion(self, name: str, command: dict[str, Any]) -> CommandResult:
        from dataclasses import replace

        from .auto_promotion import HighlightStore, ProposedPage, product_code, propose_promotion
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
        from .flyer_themes import flyer_themes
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
        alone = command.get("individual_ids")  # escolhidos só para este encarte: as estrelas guardadas no PC não entram nem mudam
        stars_kept = HighlightStore().codes() if alone is None else {
            product_code(p) for p in products if str(p.get("id") or p.get("product_id") or "") in set(alone)}
        proposal = propose_promotion(
            products, stars_kept, source=source,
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
            "themes": flyer_themes() if name == "preview_reference_promotion" and not command.get("_section") else [],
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
        from .flyer_figures import campaign_figure, cover_pages, cover_planner, opening_first
        from .product_categories import original_pages, plan_by_category, split_by_category
        wanted = name == "preview_reference_promotion" or by_category
        groups = split_by_category(active, [pid for pid in (
            str(p.get("id") or p.get("product_id") or "") for p in active) if pid in used]) if wanted else []
        stars, best = set(featured), set(featured or automatic)

        def learned_plan(key: str) -> list[dict]:
            turn: dict[int, int] = {}
            return opening_first(plan_by_category(
                groups, stars, lambda common, starred: plan_learned_pages(key, common, starred, turn=turn)))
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
        # Campanha do padrão SR com personagem: a página dele abre o encarte.
        payload["cover_pages"] = {}
        for key in (CAMPAIGN_STYLE if name == "preview_reference_promotion" else [campaign]):
            if campaign_figure(key) is None:
                continue
            plans = {"original": original_pages, "plain": plan_grid_pages, "highlight": plan_grid_pages}
            picked = {"original": featured, "plain": featured, "highlight": featured or automatic}
            payload["cover_pages"][key] = {
                "all": {kind: cover_pages(key, cover_planner(key, plan)([pid for pid in ordinary if pid not in picked[kind]], picked[kind]))
                        for kind, plan in plans.items()},
                "categories": {kind: cover_pages(key, plan_by_category(groups, set(picked[kind]), cover_planner(key, plan, more=len(groups) > 1)))
                               for kind, plan in plans.items()} if wanted else {}}
        if name == "preview_reference_promotion":
            return CommandResult(True, False, "Prévia da montagem preparada.", payload)
        # Modelo lembrado e páginas formam uma só ação: refazer devolve os dois.
        before = {page.id for page in document.pages}
        with self.session.transaction("Montar encarte automático"):
            chosen = payload["categories"] if by_category else None
            cover = (payload["cover_pages"].get(campaign) or {}).get("categories" if by_category else "all")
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
                    plan=cover["highlight" if highlight else "plain"] if cover else
                    chosen["grid_pages"]["highlight" if highlight else "plain"] if chosen else None)
            else:
                if chosen or cover:
                    proposal = replace(proposal, pages=tuple(ProposedPage(
                        page["mode"], tuple(page["product_ids"]), page["featured"], page.get("label", ""))
                        for page in (cover["original"] if cover else chosen["pages"])))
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
            if command.get("replace_pages") and not command.get("_assembly"):
                self._drop_pages(before - set(page_ids), page_ids)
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

    def _cmd_set_reference_city(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .reference_flyers import city_key, set_reference_city
        pages = [p for p in self.session.document.pages if p.metadata.get("reference_flyer")]
        if not pages:
            return CommandResult(False, False, "Esta cidade só se aplica a encartes no padrão original.")
        with self.session.transaction("Trocar cidade da oferta"):
            for item in pages:
                set_reference_city(item, str(command.get("city") or ""))
            self.session.document.metadata["reference_city"] = city_key(command.get("city"))
        return CommandResult(True, True, "Cidade atualizada em todas as páginas.")

    def _cmd_set_product_active(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_toggle_product_highlight(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_preview_sheet_update(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_preview_price_update(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_fix_from_sheet(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .flyer_check import use_sheet_prices
        fixed = use_sheet_prices(self.session, slot_id=str(command.get("slot_id") or ""),
                                 page_id=str(command.get("page_id") or ""), kinds=command.get("kinds") or ())
        text = "1 item corrigido" if fixed == 1 else f"{fixed} itens corrigidos"
        return CommandResult(True, bool(fixed), f"{text} pela planilha.", {"fixed": fixed})

    def _cmd_send_to_page(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_talk(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .talk import talk
        found = talk(self, str(command.get("text") or ""), dict(command.get("picked") or {}))
        done = [line["text"] for line in found["lines"]]
        return CommandResult(True, bool(found["changed"]), " ".join(done)[:240], found)

    def _cmd_set_offer_price(self, name: str, command: dict[str, Any]) -> CommandResult:
        from .talk import run_own
        return CommandResult(True, True, run_own(self.session, {**command, "name": name}))

    def _cmd_set_flyer_look(self, name: str, command: dict[str, Any]) -> CommandResult:
        from . import flyer_colors
        pages = [str(item) for item in command.get("page_ids") or []]
        if name == "set_flyer_logo":
            made = flyer_colors.set_logo(self.session, logo_id=str(command.get("logo_id") or ""), path=str(command.get("path") or ""), page_ids=pages)
            return CommandResult(True, True, "Logo da promoção trocada.", made)
        made = flyer_colors.set_colors(self.session, [str(part) for part in command.get("parts") or []], str(command.get("color") or ""), page_ids=pages)
        if made["drawn"]:
            return CommandResult(True, True, "As ofertas deste encarte são um desenho pronto e não mudam de cor. Troque o layout ou o encarte.", made)
        return CommandResult(True, True, "Cores do encarte mudadas." if made["color"] else "Cores originais de volta.", made)

    def _cmd_scale_product_photo(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_auto_fit_product_image(self, name: str, command: dict[str, Any]) -> CommandResult:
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

    def _cmd_drop_product(self, name: str, command: dict[str, Any]) -> CommandResult:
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
                result.message = f"{payload['displaced']} saiu do encarte; arraste-o para outro espaço."
        return result

    def _cmd_move_product(self, name: str, command: dict[str, Any]) -> CommandResult:
        # O produto sai de onde estava; o que ocupava o slot fica fora, disponível na lista.
        slot = self.session.page.slots.get(str(command.get("slot_id") or ""))
        if slot is None:
            return CommandResult(False, False, "Espaço não encontrado.")
        previous_id, previous = slot.product_id, dict(slot.metadata.get("product_snapshot") or {})
        with self.session.transaction("Mover produto"):
            result = self.dispatch({**command, "name": "bind_product"})
            slot = self.session.page.slots.get(slot.id)
            moved = self._release_other_slots(slot) if result.ok and slot else 0
        if result.ok and slot:
            payload = {**(result.payload or {}), "moved_from": moved}
            result.changed = result.changed or bool(moved)  # já estava aqui, mas saiu dos outros lugares: a tela precisa saber
            if previous_id and previous_id != slot.product_id:
                payload["displaced_id"] = previous_id
                payload["displaced"] = str(previous.get("display_name") or previous.get("name")
                                           or previous.get("original_name") or "O produto anterior")
            result.payload = payload
        return result

    def _cmd_bind_product(self, name: str, command: dict[str, Any]) -> CommandResult:
        slot_id = str(command.get("slot_id") or ""); product = command.get("product")
        if not isinstance(product, dict):
            product_id = str(command.get("product_id") or ""); products = list(self.session.document.metadata.get("products") or [])
            product = next((item for item in products if str(item.get("id") or "") == product_id), None)
        if not isinstance(product, dict):
            return CommandResult(False, False, "Produto não encontrado.")
        slot = self.session.page.slots.get(slot_id)
        if slot is None:
            return CommandResult(False, False, "Espaço não encontrado.")
        if slot.metadata.get("source") == "canva-smart-slot":
            changed = CanvaBindingService.bind(self.session, slot_id, product)
        else:
            self.session.bind_product(slot_id, product); changed = True
        return CommandResult(True, changed, "Produto colocado.")


COMMANDS = {
    "apply_promotion_layout": "_cmd_apply_promotion_layout",
    "preview_auto_promotion": "_cmd_preview_auto_promotion",
    "apply_auto_promotion": "_cmd_preview_auto_promotion",
    "preview_reference_promotion": "_cmd_preview_reference_promotion",
    "apply_reference_promotion": "_cmd_preview_reference_promotion",
    "set_reference_city": "_cmd_set_reference_city",
    "set_product_active": "_cmd_set_product_active",
    "toggle_product_highlight": "_cmd_toggle_product_highlight",
    "preview_sheet_update": "_cmd_preview_sheet_update",
    "apply_sheet_update": "_cmd_preview_sheet_update",
    "keep_flyer_as_is": "_cmd_preview_sheet_update",
    "preview_price_update": "_cmd_preview_price_update",
    "apply_price_update": "_cmd_preview_price_update",
    "fix_from_sheet": "_cmd_fix_from_sheet",
    "send_to_page": "_cmd_send_to_page",
    "remove_from_page": "_cmd_send_to_page",
    "talk": "_cmd_talk",
    "set_offer_price": "_cmd_set_offer_price",
    "scale_offer_photo": "_cmd_set_offer_price",
    "replace_offer": "_cmd_set_offer_price",
    "swap_offers": "_cmd_set_offer_price",
    "next_page_layout": "_cmd_set_offer_price",
    "change_campaign": "_cmd_set_offer_price",
    "set_flyer_colors": "_cmd_set_flyer_look",
    "set_flyer_logo": "_cmd_set_flyer_look",
    "set_flyer_date": "_cmd_set_offer_price",
    "scale_product_photo": "_cmd_scale_product_photo",
    "auto_fit_product_image": "_cmd_auto_fit_product_image",
    "drop_product": "_cmd_drop_product",
    "move_product": "_cmd_move_product",
    "bind_product": "_cmd_bind_product",
}
