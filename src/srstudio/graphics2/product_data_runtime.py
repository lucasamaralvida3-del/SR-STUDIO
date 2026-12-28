from __future__ import annotations

"""Dynamic product-data updates and production-source composition for G2.

Besides editing/cascading product data, this runtime owns the user-facing
composition contract:

- Canva/PPTX supplies the visual template and Smart Slots;
- XLSX/XLSM supplies the active product catalog;
- both can be imported in either order inside the same editor session.

Importing a spreadsheet never replaces pages/artwork. Importing a template
replaces the visual document while preserving the already-loaded product
catalog. This keeps the two sources complementary instead of competing entry
paths.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
import os

from srstudio.core.models import to_decimal
from srstudio.core.money import typed_price

from . import binding_runtime as binding_runtime
from . import import_bridge as import_bridge
from .price_guard import PRICE_FIELDS
from .unit_word import unit_code


@dataclass(slots=True)
class ProductUpdateResult:
    changed: bool
    product_id: str
    slots_updated: int = 0
    slots_skipped_locked: int = 0
    catalog_updated: bool = False
    page_ids: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["page_ids"] = list(self.page_ids or [])
        return result


def install_product_data_runtime(session_type: Any, command_module: Any) -> None:
    if not bool(getattr(session_type, "_sr_product_data_runtime_installed", False)):
        _install_session_methods(session_type)
        session_type._sr_product_data_runtime_installed = True
    _install_commands(command_module)


def _install_session_methods(session_type: Any) -> None:
    def update_product_fields(
        self: Any,
        slot_id: str,
        changes: dict[str, Any],
    ) -> ProductUpdateResult:
        slot = self.page.slots.get(str(slot_id))
        if slot is None:
            raise KeyError(f"Smart Slot inexistente: {slot_id}")
        if slot.locked:
            return ProductUpdateResult(False, str(slot.product_id or ""), slots_skipped_locked=1)
        if not isinstance(changes, dict):
            raise TypeError("changes precisa ser um objeto")

        product_id = str(slot.product_id or "")
        base = slot.metadata.get("product_snapshot")
        product = deepcopy(base) if isinstance(base, dict) else {}
        product = _merge_product(product, changes)
        if product_id:
            product["id"] = product_id

        changed = False
        with self.transaction("Atualizar campos do produto"):
            _forget_typed(slot, changes)
            changed = _apply_product_to_slot(self, self.page, slot, product)

        return ProductUpdateResult(
            changed=changed,
            product_id=str(slot.product_id or product_id),
            slots_updated=1 if changed else 0,
            page_ids=[self.page.id] if changed else [],
        )

    def update_product_data(
        self: Any,
        product_id: str,
        changes: dict[str, Any],
        *,
        cascade: bool = True,
    ) -> ProductUpdateResult:
        product_id = str(product_id or "").strip()
        if not product_id:
            raise ValueError("product_id ausente")
        if not isinstance(changes, dict):
            raise TypeError("changes precisa ser um objeto")

        targets = [
            (page, slot)
            for page in self.document.pages
            for slot in page.slots.values()
            if str(slot.product_id or "") == product_id
        ]
        catalog, catalog_index = _catalog_product(self.document, product_id)
        if catalog is not None:
            base = catalog
        else:
            snapshot = next(
                (
                    slot.metadata.get("product_snapshot")
                    for _, slot in targets
                    if isinstance(slot.metadata.get("product_snapshot"), dict)
                ),
                None,
            )
            base = deepcopy(snapshot) if isinstance(snapshot, dict) else {"id": product_id}

        product = _merge_product(base, changes)
        product["id"] = product_id
        changed = False
        slots_updated = 0
        skipped_locked = 0
        changed_pages: list[str] = []
        catalog_updated = False

        with self.transaction("Atualizar produto em cascata"):
            for _page, slot in targets:
                if not slot.locked:
                    _forget_typed(slot, changes)
            if catalog_index is not None:
                products = self.document.metadata.get("products")
                if isinstance(products, list) and products[catalog_index] != product:
                    products[catalog_index] = deepcopy(product)
                    catalog_updated = True
                    changed = True

            if cascade:
                for page, slot in targets:
                    if slot.locked:
                        skipped_locked += 1
                        continue
                    slot_changed = _apply_product_to_slot(self, page, slot, product)
                    if not slot_changed:
                        continue
                    slots_updated += 1
                    changed = True
                    if page.id not in changed_pages:
                        changed_pages.append(page.id)

        return ProductUpdateResult(
            changed=changed,
            product_id=product_id,
            slots_updated=slots_updated,
            slots_skipped_locked=skipped_locked,
            catalog_updated=catalog_updated,
            page_ids=changed_pages,
        )

    def import_product_catalog(self: Any, source: str) -> dict[str, Any]:
        path = _source_path(source)
        if path.suffix.lower() not in {".xlsx", ".xlsm"}:
            raise ValueError("Selecione uma planilha XLSX/XLSM de produtos.")
        imported = import_bridge.GraphicsImportService().import_file(path, project_name=path.stem)
        products = imported.document.metadata.get("products")
        if not isinstance(products, list):
            products = []
        products = [deepcopy(item) for item in products if isinstance(item, dict)]
        if not products:
            raise ValueError(_why_empty(path))

        from .catalog_identity import catalog_extras, stabilize_product_ids
        stabilize_product_ids(products)
        try:
            context, other_names = catalog_extras(path)
        except Exception:  # título e abas de apoio são opcionais; nunca impedem a importação
            context, other_names = {"date": "", "period": "", "city": ""}, {}
        unread = _unread_prices(path)
        for product in products:
            names = other_names.get(str(product.get("code") or ""))
            if names:
                product["other_names"] = list(names)

        # Resolve only SKU records from this import, BEFORE notifying the UI.
        # A matching accepted photo is safe; pending or ambiguous packshots
        # must stay blank instead of showing the wrong package/weight.
        from .legacy_image_bank_bridge import ProductLinks, complete_product_image
        from .product_image_library import read_product_links
        manual_links = ProductLinks(read_product_links())
        linked = 0
        for index, product in enumerate(products):
            resolved = complete_product_image(product, manual_links=manual_links)
            products[index] = resolved
            if resolved.get("image_path") or resolved.get("image"):
                linked += 1

        previous = deepcopy(self.document.metadata.get("products") or [])
        from .auto_promotion import HighlightStore
        HighlightStore().start_sheet(path, str(self.document.metadata.get("product_catalog_source") or ""))
        from .flyer_check import remember_sheet_values
        remember_sheet_values(products)
        with self.transaction("Importar planilha de produtos"):
            self.document.metadata["products"] = products
            self.document.metadata["product_catalog_source"] = str(path)
            self.document.metadata["product_catalog_count"] = len(products)
            # Data e cidade do título desta planilha; nunca herdadas da anterior.
            for key, value in (("promo_date", context["date"]), ("product_catalog_period", context["period"]),
                               ("product_catalog_city", context["city"])):
                if value and not (key != "product_catalog_city" and any(p.get("validity") for p in products)):
                    self.document.metadata[key] = value
                else:
                    self.document.metadata.pop(key, None)
            self.document.metadata["product_catalog_images_linked"] = linked
            self.document.metadata["product_catalog_images_missing"] = len(products) - linked
            self.document.metadata["product_catalog_import_mode"] = "spreadsheet-overlay"
            # Existing promotional artwork/date stays on the page. Refresh
            # automatic validity only after catalog replacement, within the
            # same transaction so Undo restores both together.
            from .campaign_tools import update_campaign_date
            for page in self.document.pages:
                if (page.metadata.get("campaign_date_node")
                        or page.metadata.get("campaign_background_node")):
                    update_campaign_date(self.document, page)

        return {
            "changed": previous != products,
            "products": len(products),
            "unread_prices": unread,
            "missing_price": sum(
                1 for item in products
                if all(item.get(key) in (None, "") for key in ("price", "app_price", "retail_price", "wholesale_price"))),
            "promo_missing": sum(1 for item in products if (item.get("metadata") or {}).get("promo_missing")),
            "images_linked": linked,
            "images_missing": len(products) - linked,
            "source": str(path),
            "pages_preserved": len(self.document.pages),
            "template_preserved": True,
        }

    def import_template_source(self: Any, source: str) -> dict[str, Any]:
        path = _source_path(source)
        if path.suffix.lower() != ".pptx":
            raise ValueError("Selecione um arquivo Canva/PowerPoint em formato PPTX.")

        catalog = [
            deepcopy(item)
            for item in (self.document.metadata.get("products") or [])
            if isinstance(item, dict)
        ]
        catalog_source = str(self.document.metadata.get("product_catalog_source") or "")
        imported = import_bridge.GraphicsImportService().import_file(path, project_name=path.stem)
        replacement = imported.document

        # Fresh PPTX import has already run Smart Slot visual reset. Reattach only
        # the external catalog; never reattach products inferred from the template.
        replacement.metadata["products"] = catalog
        replacement.metadata["template_source"] = str(path)
        replacement.metadata["template_import_mode"] = "replace-layout-preserve-catalog"
        if catalog_source:
            replacement.metadata["product_catalog_source"] = catalog_source
        replacement.metadata["product_catalog_count"] = len(catalog)

        self.document = replacement
        self.history.clear()
        self.clear_selection()

        return {
            "changed": True,
            "source": str(path),
            "products_preserved": len(catalog),
            "pages": len(replacement.pages),
            "slots": sum(len(page.slots) for page in replacement.pages),
            "template_started_empty": bool(replacement.metadata.get("smart_slot_import_started_empty")),
        }

    session_type.update_product_fields = update_product_fields
    session_type.update_product_data = update_product_data
    session_type.import_product_catalog = import_product_catalog
    session_type.import_template_source = import_template_source


def _parsed_sheet(path: Path):
    """A leitura guardada da planilha; ``None`` se ela não puder ser lida de novo."""
    from srstudio.importers.excel.reader import ExcelImporter
    try:
        return ExcelImporter().import_file(path)
    except Exception:  # só enriquece o recado: nunca impede a importação
        return None


def _bad_price(value: Any) -> bool:
    amount = to_decimal(value, unit_tail=True)
    return amount is None or amount < 0


def _unread_prices(path: Path) -> list[str]:
    parsed = _parsed_sheet(path)
    return [issue.message.split(". Ficou")[0] for issue in parsed.issues if ". Ficou sem" in issue.message] if parsed else []


def _why_empty(path: Path) -> str:
    from srstudio.importers.columns import explain
    parsed = _parsed_sheet(path)
    if parsed is None or parsed.column_map.get("name") is not None:
        return "A planilha não produziu nenhum produto reconhecido."
    return "Nenhum produto foi reconhecido. " + explain(parsed.unknown) + (
        " Abra esta planilha uma vez em Promoções, no SR Studio, e aponte as colunas." if parsed.unknown else "")


def _install_commands(command_module: Any) -> None:
    router_type = command_module.GraphicsCommandRouter
    if bool(getattr(router_type, "_sr_product_data_commands_installed", False)):
        return

    original_dispatch = router_type.dispatch

    def dispatch(self: Any, command: dict[str, Any]):
        name = str(command.get("name") or "").strip().lower()
        managed = {
            "update_product_fields",
            "update_product_data",
            "import_product_catalog",
            "import_template_source",
        }
        if name not in managed:
            return original_dispatch(self, command)
        try:
            if name == "import_product_catalog":
                result = self.session.import_product_catalog(str(command.get("path") or command.get("source") or ""))
                return command_module.CommandResult(
                    True,
                    bool(result.get("changed", True)),
                    f"Planilha carregada · {result['products']} produto(s) disponíveis no mesmo projeto."
                    + (f" ATENÇÃO: {result['missing_price']} sem preço; confira o título da coluna de preço."
                       if result.get("missing_price") else "")
                    + (f" ATENÇÃO: não li {'; '.join(result['unread_prices'][:3])}"
                       + (f" e mais {len(result['unread_prices']) - 3}." if len(result["unread_prices"]) > 3 else ".")
                       if result.get("unread_prices") else "")
                    + (f" ATENÇÃO: {result['promo_missing']} com a PROMOÇÃO em branco; está valendo o preço de VENDA."
                       if result.get("promo_missing") else ""),
                    result,
                )

            if name == "import_template_source":
                result = self.session.import_template_source(str(command.get("path") or command.get("source") or ""))
                return command_module.CommandResult(
                    True,
                    True,
                    f"Canva/PPTX carregado · {result['slots']} Smart Slot(s) · {result['products_preserved']} produto(s) preservados da planilha.",
                    result,
                )

            changes = command.get("changes")
            if not isinstance(changes, dict):
                return command_module.CommandResult(False, False, "changes precisa ser um objeto.")
            changes = {key: typed_price(value) if key in PRICE_FIELDS and isinstance(value, str) else value for key, value in changes.items()}
            if "unit" in changes:  # a janela mostra "CADA"; o produto guarda "UN"
                changes["unit"] = unit_code(changes["unit"])
            wrong = next((value for key, value in changes.items() if key in PRICE_FIELDS and value not in (None, "")
                          and _bad_price(value)), None)
            if wrong is not None:
                return command_module.CommandResult(False, False, f"Preço inválido: {str(wrong)[:20]}. Use por exemplo 4,29.")

            if name == "update_product_fields":
                slot_id = str(command.get("slot_id") or "")
                result = self.session.update_product_fields(slot_id, changes)
                return command_module.CommandResult(
                    True,
                    result.changed,
                    "Campos do ProductCard atualizados."
                    if result.changed
                    else "ProductCard sem alteração.",
                    result.to_dict(),
                )

            product_id = str(command.get("product_id") or "")
            result = self.session.update_product_data(
                product_id,
                changes,
                cascade=bool(command.get("cascade", True)),
            )
            return command_module.CommandResult(
                True,
                result.changed,
                "Produto atualizado em cascata."
                if result.changed
                else "Produto sem alteração.",
                result.to_dict(),
            )
        except Exception as exc:
            return command_module.CommandResult(False, False, f"{type(exc).__name__}: {exc}")

    router_type.dispatch = dispatch
    router_type._sr_product_data_commands_installed = True


def _source_path(raw: str) -> Path:
    value = str(raw or "").strip()
    if not value:
        raise ValueError("Arquivo não informado.")
    parsed = urlparse(value)
    if parsed.scheme.lower() == "file":
        path_text = unquote(parsed.path or "")
        if parsed.netloc:
            path_text = f"//{parsed.netloc}{path_text}"
        if os.name == "nt" and len(path_text) >= 3 and path_text[0] == "/" and path_text[2] == ":":
            path_text = path_text[1:]
        path = Path(path_text)
    else:
        path = Path(value)
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    return path


def _forget_typed(slot: Any, changes: dict[str, Any]) -> None:
    """Quem muda o nome ou a unidade na janela do produto desfaz o que tinha escrito na página; mudar só o preço, não."""
    typed = dict(slot.metadata.get("typed") or {})
    for key, names in (("name", ("display_name", "name")), ("unit", ("unit",))):
        value = next((changes[name] for name in names if name in changes), None)
        if key in typed and value is not None and " ".join(str(value).split()) != " ".join(str(typed[key]).split()):
            typed.pop(key)
    if set(PRICE_FIELDS) & set(changes):
        typed.pop("price", None)
    if typed != (slot.metadata.get("typed") or {}):
        slot.metadata["typed"] = typed


def _apply_product_to_slot(session: Any, page: Any, slot: Any, product: dict[str, Any]) -> bool:
    bindings = binding_runtime._slot_bindings(slot)
    before = _slot_state(page, slot, bindings)

    fresh_id = str(product.get("id") or product.get("product_id") or slot.product_id or "")
    if fresh_id != slot.product_id:
        slot.metadata.pop("typed", None)
        picture = page.node(str(slot.node_by_role.get("image") or ""))
        if picture is not None:
            picture.metadata.pop("manual_image_override", None)
    price = (slot.metadata.get("typed") or {}).get("price")
    if price:  # o preço digitado em cima do cartão; quem muda o preço na janela já tirou este daqui
        product = {**product, price[0]: price[1]}
    old = slot.metadata.get("product_snapshot")
    # Só o preço ou o nome mudou: a foto trocada, recortada ou sem fundo na página fica. Ela voltava à da planilha.
    same_photo = fresh_id == slot.product_id and isinstance(old, dict) and bool(old) and _photo_of(old) == _photo_of(product)
    def change() -> None:
        slot.product_id = fresh_id
        slot.metadata["product_snapshot"] = deepcopy(product)
        if same_photo and old.get("image_asset_id") and not product.get("image_asset_id"):
            slot.metadata["product_snapshot"]["image_asset_id"] = old["image_asset_id"]
        if slot.metadata.get("reference_style") and slot.metadata.get("original_product_snapshot"):
            slot.metadata["original_product_snapshot"] = {key: deepcopy(value) for key, value in product.items() if key != "image_asset_id"}

        for role, node_ids in bindings.items():
            for node_id in node_ids:
                node = page.node(node_id)
                if node is None:
                    continue
                if role in binding_runtime._IMAGE_ROLES and (same_photo or slot.metadata.get("reference_style")):
                    continue
                binding_runtime._reactivate_binding_node(node)
                if role in binding_runtime._IMAGE_ROLES:
                    binding_runtime._bind_image(import_bridge, session, node, product)
                    continue
                if node.kind is not import_bridge.NodeKind.TEXT:
                    continue

                binding_runtime._assign_binding_role(import_bridge, node, role)
                template_text = binding_runtime._stable_template_text(node)
                value = import_bridge._binding_text(role, product, template_text=template_text)
                node.text = value
                if role in binding_runtime._OPTIONAL_TEXT_ROLES:
                    node.visible = bool(value)
                elif value:
                    node.visible = True

    if slot.metadata.get("reference_style"):
        from .flyer_check import relayout_keeping_edits
        from .reference_flyers import change_offer_photo
        if fresh_id == slot.product_id:  # o preço muda, e o que a pessoa moveu ou aumentou nesta oferta fica no lugar
            relayout_keeping_edits(page, slot, change)
        else:
            from .reference_flyers import refresh_reference_content
            change()
            refresh_reference_content(page, slot)
        if not same_photo:
            change_offer_photo(session, page, slot, _photo_of(product))
    else:
        change()

    return before != _slot_state(page, slot, bindings)


def _photo_of(product: dict[str, Any]) -> str:
    return str(product.get("image_path") or product.get("image") or product.get("image_uri") or "")


def _slot_state(page: Any, slot: Any, bindings: dict[str, list[str]]) -> dict[str, Any]:
    nodes: dict[str, Any] = {}
    for node_ids in bindings.values():
        for node_id in node_ids:
            node = page.node(node_id)
            if node is None:
                continue
            nodes[node_id] = (
                str(node.text),
                str(node.asset_id),
                bool(node.visible),
                deepcopy(node.metadata.get("bound_image_source")),
                deepcopy(node.metadata.get("binding_template_text")),
                bool(node.metadata.get("smart_slot_detached")),
                str(node.metadata.get("detached_from_slot_id") or ""),
            )
    return {
        "product_id": str(slot.product_id or ""),
        "product_snapshot": deepcopy(slot.metadata.get("product_snapshot")),
        "nodes": nodes,
    }


def _catalog_product(document: Any, product_id: str) -> tuple[dict[str, Any] | None, int | None]:
    products = document.metadata.get("products")
    if not isinstance(products, list):
        return None, None
    for index, product in enumerate(products):
        if not isinstance(product, dict):
            continue
        if str(product.get("id") or "") == product_id:
            return deepcopy(product), index
    return None, None


def merged_product(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """``base`` com o que a pessoa digitou, já com a vírgula do preço entendida."""
    return _merge_product(base, {key: typed_price(value) if key in PRICE_FIELDS and isinstance(value, str) else value for key, value in changes.items()})


def _merge_product(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    product = deepcopy(base)
    metadata_change = changes.get("metadata")
    for key, value in changes.items():
        if key == "metadata" and isinstance(metadata_change, dict):
            current = product.get("metadata")
            merged_metadata = deepcopy(current) if isinstance(current, dict) else {}
            merged_metadata.update(deepcopy(metadata_change))
            product["metadata"] = merged_metadata
        else:
            product[str(key)] = deepcopy(value)
    return product
