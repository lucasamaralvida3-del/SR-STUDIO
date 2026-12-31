from __future__ import annotations

"""Conservative read-only bridge from the legacy SR ImageLibrary to G2.

Never use fuzzy matches to auto-place packaging in a supermarket flyer.
A manual G2 image always wins. Unapproved historical corpus images must be
reviewed in the existing SR image-bank tools before they become eligible.
"""

from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any
import os
import re
import time


def image_bank_root() -> Path:
    configured = os.environ.get("SR_STUDIO_IMAGE_LIBRARY_ROOT", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".srstudio5" / "images"


def _identifier(value: Any) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(value or "").upper().strip())


def _name(value: Any) -> str:
    from srstudio.images.association import normalize_product_name
    return normalize_product_name(str(value or ""))


@lru_cache(maxsize=12)
def _approved_assets(path: str, stamp: tuple[int, ...]):
    from srstudio.images.library import ImageLibrary
    # The official SR Studio shell stores the original ImageLibrary index
    # under ~/.srstudio5/images. Do not duplicate or migrate that database.
    library = ImageLibrary(path)
    return tuple(
        asset for asset in library.all(kind="product", status="accepted")
        if not asset.metadata.get("official") or asset.metadata.get("official_active", True)
    )


class _AssetIndex:
    """Fotos aprovadas por código de barras, código e nome: cada produto consulta só as suas."""

    def __init__(self, assets) -> None:
        self.assets = assets
        self.tables: dict[str, dict[str, list]] = {"ean": {}, "code": {}, "name": {}}
        for asset in assets:
            for method, fields in (("ean", ("ean", "barcode", "cod_barras")),
                                   ("code", ("code", "product_code", "sku", "product_id"))):
                for value in {_identifier(asset.metadata.get(field)) for field in fields if asset.metadata.get(field)}:
                    self.tables[method].setdefault(value, []).append(asset)
            for value in {_name(asset.product_name or asset.product_key), _name(asset.product_key)}:
                self.tables["name"].setdefault(value, []).append(asset)

    def find(self, method: str, wanted: set[str]) -> list:
        found = {asset.id: asset for value in wanted for asset in self.tables[method].get(value, ())}
        return [asset for asset in found.values() if Path(asset.path).is_file()]


@lru_cache(maxsize=4)
def _asset_index(path: str, stamp: tuple[int, ...]) -> _AssetIndex:
    return _AssetIndex(_approved_assets(path, stamp))


def _verified_index(root: Path) -> _AssetIndex | None:
    try:
        stat = (root / "index.json").stat()
        return _asset_index(str(root.resolve()), (stat.st_mtime_ns, stat.st_size, stat.st_ino))
    except (OSError, ValueError):
        return None


def approved_legacy_image(product: dict[str, Any], *, root: Path | None = None) -> dict[str, str] | None:
    """Return a unique vetted file, never an unreviewed or approximate guess.

    Ranking is identifier first (code/EAN), then exact normalized full name.
    Different matching images are ambiguous unless one is explicitly marked
    preferred by the human image-bank editor.
    """
    bank = Path(root) if root is not None else image_bank_root()
    codes = {
        _identifier(product.get(field))
        for field in ("id", "product_id", "code", "sku")
        if product.get(field) not in (None, "")
    }
    eans = {
        _identifier(product.get(field))
        for field in ("ean", "barcode", "cod_barras")
        if product.get(field) not in (None, "")
    }
    names = {
        _name(product.get(field))
        for field in ("name", "display_name", "original_name")
        if product.get(field)
    }
    codes.discard("")
    eans.discard("")
    names.discard("")
    index = _verified_index(bank)
    if index is None or not index.assets:
        return None

    def select(candidates, method):
        # A duplicated file is harmless, competing different photographs are
        # not. Product identity may never be guessed from a nearest match.
        unique = {str(Path(a.path).resolve()): a for a in candidates}
        if not unique:
            return None
        if len(unique) > 1:
            preferred = [a for a in unique.values() if a.preferred]
            if len(preferred) != 1:
                return None
            chosen = preferred[0]
        else:
            chosen = next(iter(unique.values()))
        return {
            "image_path": str(Path(chosen.path).resolve()),
            "image": str(Path(chosen.path).resolve()),
            "image_linked_by": "approved_legacy_" + method,
            "image_bank_asset_id": chosen.id,
        }

    # Code and barcode are different namespaces: never treat a numerical
    # barcode as an SKU unless the asset explicitly records it as such.
    for method, wanted in (("ean", eans), ("code", codes)):
        if wanted:
            choices = index.find(method, wanted)
            picked = select(choices, method)
            if picked is not None:
                return picked
            if choices:
                return None  # Explicit but ambiguous identity blocks guessing.

    if not names:
        return None
    return select(index.find("name", names), "exact_name")


def links_by_signature(links: dict[str, dict]) -> dict[tuple, dict[str, dict]]:
    """As fotos escolhidas, separadas pelo produto: com um banco grande, cada produto consulta só as suas."""
    from .product_bank import product_signature
    table: dict[tuple, dict[str, dict]] = {}
    for link in links.values():
        if link.get("name"):
            table.setdefault(product_signature(str(link["name"])), {})[str(link.get("image_path"))] = link
    return table


class ProductLinks(dict):
    """As fotos escolhidas, com a separação por produto feita uma vez só para a lista toda."""

    @cached_property
    def by_signature(self) -> dict[tuple, dict[str, dict]]:
        return links_by_signature(self)


def _link_by_name(product: dict[str, Any], links: dict[str, dict]) -> dict | None:
    """Foto que o usuário já escolheu para este mesmo produto, com outro código.

    Exige o mesmo produto, marca e peso. Fotos diferentes para o mesmo nome são
    ambíguas e não são usadas.
    """
    if not links:
        return None
    from .product_bank import product_signature
    wanted = {product_signature(str(product[field])) for field in ("name", "display_name", "original_name")
              if product.get(field)}
    table = links.by_signature if isinstance(links, ProductLinks) else links_by_signature(links)
    found: dict[str, dict] = {}
    for signature in wanted:
        if signature[0]:
            found.update(table.get(signature, {}))
    return next(iter(found.values())) if len(found) == 1 else None


def complete_product_image(product: dict[str, Any], *,
                           root: Path | None = None,
                           manual_links: dict[str, dict] | None = None,
                           bundled: bool = True) -> dict[str, Any]:
    """Add an image only when the product lacks a usable existing one.

    ``bundled=False`` ignora o banco que vem com o programa: o catálogo já o usa
    ao importar ou abrir, e reaplicar um slot salvo não pode mudar o projeto.
    """
    payload = dict(product)
    current = str(payload.get("image_path") or payload.get("image") or "").strip()
    if current:
        try:
            if Path(current).is_file() or current.startswith(("https://", "http://")):
                return payload
        except (OSError, ValueError):
            pass

    from .product_image_library import read_product_links
    if manual_links is None:
        manual_links = read_product_links()
    key = str(payload.get("id") or payload.get("product_id") or "").strip()
    manual = manual_links.get(key) or _link_by_name(payload, manual_links)
    from .image_suggestions import approved_link_compatible
    if (manual and approved_link_compatible(payload, manual)
            and Path(str(manual.get("image_path") or "")).is_file()):
        payload.update({
            "image_path": manual["image_path"],
            "image": manual["image_path"],
            "image_linked_by": "product_id",
        })
        return payload
    match = approved_legacy_image(payload, root=root)
    if match is None and root is None and bundled:
        # Fotos conferidas dos encartes originais: só com o mesmo produto,
        # a mesma marca e o mesmo peso. O banco do usuário sempre vence.
        from .product_bank import bundled_product_image
        match = bundled_product_image(payload)
    if match is not None:
        payload.update(match)
    return payload


def hydrate_legacy_bank(document, *, root: Path | None = None) -> int:
    """Fill only missing catalog images; no thumbnail or label overwritten."""
    products = document.metadata.get("products") or []
    from .product_image_library import read_product_links
    manual = ProductLinks(read_product_links())
    changed = 0
    for product in products:
        if not isinstance(product, dict):
            continue
        resolved = complete_product_image(product, root=root, manual_links=manual)
        if resolved != product:
            product.update(resolved)
            changed += 1
    return changed


class ProductPhotoSync:
    """Completa as fotos dos produtos só quando algo mudou: a lista, as fotos escolhidas ou o banco.

    O Estúdio chama isto a cada mudança na tela. Conferir tudo sempre deixava cada clique mais
    lento quanto maior fosse o banco de fotos da loja.
    """

    FIELDS = ("id", "product_id", "code", "sku", "ean", "barcode", "cod_barras", "name", "display_name", "original_name",
              "other_names", "image_path", "image", "image_linked_by")
    RECHECK_SECONDS = 30.0  # uma foto apagada ou devolvida à pasta por fora ainda é percebida

    def __init__(self) -> None:
        self._seen: tuple | None = None
        self._when = 0.0

    def _state(self, document) -> tuple:
        from .product_image_library import _index_path, library_root

        def stamp(path: Path) -> tuple[int, ...]:
            try:
                stat = path.stat()
                return stat.st_mtime_ns, stat.st_size, stat.st_ino
            except OSError:
                return ()

        products = tuple(tuple(str(product.get(field) or "") for field in self.FIELDS)
                         for product in document.metadata.get("products") or [] if isinstance(product, dict))
        return products, stamp(_index_path(library_root())), stamp(image_bank_root() / "index.json")

    def new_choices(self) -> tuple[int, ...] | None:
        """O registro das fotos escolhidas mudou desde a última conferência? Só pergunta a data do arquivo."""
        from .product_image_library import _index_path, library_root
        try:
            stat = _index_path(library_root()).stat()
        except OSError:
            return None
        stamp = stat.st_mtime_ns, stat.st_size, stat.st_ino
        return stamp if self._seen is not None and self._seen[1] != stamp else None

    def run(self, document) -> int:
        from .product_image_library import apply_stored_product_links
        now = time.monotonic()
        if self._seen is not None and now - self._when < self.RECHECK_SECONDS and self._state(document) == self._seen:
            return 0
        changed = apply_stored_product_links(document) + hydrate_legacy_bank(document)
        self._seen, self._when = self._state(document), now
        return changed
