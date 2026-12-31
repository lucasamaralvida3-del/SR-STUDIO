"""As fotos que o estúdio de encartes usa, para o SR Studio mostrar e trocar.

Não cria outro banco: lê os mesmos três lugares que o estúdio consulta e grava
a troca de foto no mesmo registro que o botão de imagem do estúdio grava.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from srstudio.images.association import strip_accents

from .image_bank_browser import image_bank_inventory
from .legacy_image_bank_bridge import complete_product_image
from .product_bank import product_signature
from .product_image_library import read_product_links, remove_product_links, store_product_image

# grupo: (nome na tela, explicação)
GROUPS = {
    "studio": ("Encartes SR", "Vieram dos encartes originais e acompanham o programa."),
    "bank": ("Banco SR", "Aprovadas na revisão do banco de imagens."),
    "chosen": ("Escolhidas por você", "Sempre vencem as outras fotos do mesmo produto."),
    "pending": ("Para revisar", "O estúdio só usa depois de aprovadas."),
    "missing": ("Sem foto", "Produtos do projeto atual que sairiam sem foto no encarte."),
}


@dataclass(slots=True)
class GalleryItem:
    id: str
    name: str
    path: str
    group: str
    product_id: str = ""
    words: str = ""


@dataclass(slots=True)
class Gallery:
    items: list[GalleryItem] = field(default_factory=list)

    def count(self, group: str = "") -> int:
        if not group:
            return sum(item.group != "missing" for item in self.items)
        return sum(item.group == group for item in self.items)

    def find(self, query: str = "", group: str = "") -> list[GalleryItem]:
        """Todas as palavras digitadas, em qualquer ordem e sem ligar para acento."""
        words = _plain(query).split()
        return [item for item in self.items
                if (item.group == group if group else item.group != "missing")
                and all(word in item.words for word in words)]


def _plain(text: str) -> str:
    return strip_accents(str(text or "")).upper().replace("\n", " ")


def _payload(product: Any) -> dict[str, Any]:
    return {"id": product.code or product.id, "code": product.code, "ean": product.ean, "name": product.display_name,
            "original_name": product.original_name, "image_path": product.image_path}


def photo_for(product: Any, links: dict[str, dict] | None = None) -> str:
    """A foto que o estúdio colocaria neste produto, ou vazio."""
    found = str(complete_product_image(_payload(product), manual_links=links).get("image_path") or "")
    if found.startswith(("https://", "http://")):
        return found
    return found if found and Path(found).is_file() else ""


def products_without_photo(products: Iterable[Any]) -> list[Any]:
    links = read_product_links()
    return [product for product in products if not photo_for(product, links)]


def load_gallery(products: Iterable[Any] = ()) -> Gallery:
    items: list[GalleryItem] = []
    for row in image_bank_inventory()["images"]:
        if row.get("kind") not in ("product", "unknown", ""):
            continue  # fundos, logos e selos têm lugar próprio no estúdio
        group = ("chosen" if row["status"] == "manual" else "pending" if row["status"] == "pending"
                 else "studio" if str(row["id"]).startswith("sr-bank:") else "bank")
        items.append(GalleryItem(str(row["id"]), str(row["name"]), str(row["image_path"]), group, str(row.get("product_id") or "")))
    unique = {item.name.casefold() + "\n" + item.path: item for item in items if item.group == "chosen"}
    items = [*unique.values(), *(item for item in items if item.group != "chosen")]
    seen: set[str] = set()
    for product in products_without_photo(products):
        name = product.name or product.code or "Produto sem nome"
        if name.casefold() not in seen:
            seen.add(name.casefold())
            items.append(GalleryItem("missing:" + str(product.code or product.id), name, "", "missing", str(product.code or "")))
    for item in items:
        item.words = _plain(f"{item.name} {item.product_id if not item.product_id.startswith('nome:') else ''}")
    items.sort(key=lambda item: _plain(item.name))
    return Gallery(items)


def _same_product(name: str, links: dict[str, dict]) -> set[str]:
    signature = product_signature(name)
    return {key for key, link in links.items() if signature[0] and product_signature(str(link.get("name") or "")) == signature}


def store_everywhere(product_id: str, name: str, photo: str) -> dict[str, str]:
    """Foto escolhida no Estúdio: vale também para o mesmo produto guardado com outro código, senão ficavam duas e nenhuma era usada."""
    entry = store_product_image(product_id, name, photo)
    for key in sorted(_same_product(name, read_product_links()) - {entry["product_id"]}):
        store_product_image(key, name, entry["image_path"])
    return entry


def choose_photo(name: str, photo: str | Path, *, product_id: str = "") -> None:
    """Esta passa a ser a foto do produto em todos os próximos encartes."""
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Informe o nome do produto.")
    # O mesmo produto pode já ter foto por outro código: todos passam a usar a nova.
    keys = _same_product(name, read_product_links()) | {product_id or "nome:" + _plain(name)}
    for key in sorted(keys):
        store_product_image(key, name, str(photo))


def forget_photo(item: GalleryItem) -> None:
    """Desfaz a escolha: o produto volta a usar a foto do banco."""
    keys = _same_product(item.name, read_product_links())
    remove_product_links(keys | ({item.product_id} if item.product_id else set()))
