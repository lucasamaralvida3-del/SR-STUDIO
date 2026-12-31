from __future__ import annotations

"""Fotos dos produtos: banco, pesquisa, colar, trocar e tirar o fundo.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

from hashlib import sha256
from pathlib import Path
import json
import os
import tempfile
import threading

from srstudio.diagnostics.error_log import explain
from .host_common import _qml_file_path


CUTOUT_GROUP = 6


def _local(source: str) -> str:
    """O arquivo escolhido na janela chega como ``file:///``."""
    from .image_replace import normalize_local_image_source
    return str(normalize_local_image_source(source))


def photo_slots(Base, host):
    from PySide6.QtCore import Slot, QUrl
    session, router = host.session, host.router

    class PhotoSlots(Base):
        @Slot()
        def refreshProductImages(self) -> None:
            """Resolve photos only for spreadsheet items, never load full bank into UI."""
            from .legacy_image_bank_bridge import hydrate_legacy_bank, image_bank_root
            from .product_image_library import apply_stored_product_links
            manual = apply_stored_product_links(session.document)
            approved = hydrate_legacy_bank(session.document)
            from .offer_photos import bring
            filled = bring(session)
            products = [p for p in (session.document.metadata.get("products") or [])
                        if isinstance(p, dict)]
            linked = sum(bool(p.get("image_path") or p.get("image")) for p in products)
            if linked:
                self._status = (f"Fotos: {linked}/{len(products)} produtos; "
                                f"{manual + approved} vínculos atualizados."
                                + (f" {filled} {'oferta ganhou' if filled == 1 else 'ofertas ganharam'} foto no encarte." if filled else ""))
            elif not (image_bank_root() / "index.json").is_file():
                self._status = ("Nenhuma foto encontrada. O banco histórico não está "
                                "instalado neste computador; adicione imagens aos "
                                "produtos ou importe o banco para revisão.")
            else:
                self._status = ("Nenhuma foto compatível e aprovada no banco. "
                                "Confira os códigos/EAN ou aprove as fotos "
                                "pendentes antes de aplicá-las.")
            self.statusChanged.emit()
            self._publish_scene()

        def _image_bank_inventory(self):
            from .image_bank_browser import image_bank_inventory
            from .legacy_image_bank_bridge import image_bank_root
            from .product_image_library import library_root

            paths = (image_bank_root() / "index.json", library_root() / "products.json")
            key = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size)
                        if path.is_file() else (str(path), 0, 0) for path in paths)
            if key != self._image_bank_cache_key:
                self._image_bank_cache = image_bank_inventory()
                self._image_bank_cache_key = key
            return self._image_bank_cache

        @Slot(result=str)
        def imageBankJson(self) -> str:
            """Cached inventory for Produtos; no silent pending approvals."""
            try:
                return json.dumps(self._image_bank_inventory(), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"images": [], "counts": {}, "error":
                                   explain("Banco de fotos", exc)}, ensure_ascii=False)

        @Slot(str, result=str)
        def imageSuggestionsJson(self, product_id: str) -> str:
            """Rank candidates for one spreadsheet item without changing any link."""
            from .image_suggestions import suggest_product_images

            product = next((item for item in session.document.metadata.get("products") or []
                            if isinstance(item, dict) and str(item.get("id") or item.get("product_id") or "")
                            == product_id), None)
            if product is None:
                return "[]"
            return json.dumps(suggest_product_images(product, self._image_bank_inventory()["images"]),
                              ensure_ascii=False)

        @Slot(result=str)
        def imageReviewStatesJson(self) -> str:
            from .image_suggestions import image_review_states

            products = [item for item in session.document.metadata.get("products") or []
                        if isinstance(item, dict)]
            return json.dumps(image_review_states(products, self._image_bank_inventory()["images"]))

        @Slot()
        def openImageBankFolder(self) -> None:
            """Open the legacy bank actually used by the main SR Studio shell."""
            try:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                from .legacy_image_bank_bridge import image_bank_root
                root = image_bank_root()
                root.mkdir(parents=True, exist_ok=True)
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(root.resolve()))):
                    self._status = "Não foi possível abrir a pasta do Banco de Imagens."
            except Exception as exc:
                self._status = f"Falha ao abrir Banco SR: {exc}"
            self.statusChanged.emit()

        @Slot()
        def downloadHistoricalReviewBank(self) -> None:
            """User-requested recovery of a pinned, SHA-256-verified release ZIP.

            The importer deliberately keeps every recovered photograph pending.
            The user must review its preview and confirm the exact product.
            """
            self._status = ("Baixando o acervo histórico oficial (36 MB). "
                            "As imagens não serão aprovadas automaticamente.")
            self.statusChanged.emit()

            def worker():
                try:
                    from .historical_bank_download import download_and_import_review_bank
                    result = download_and_import_review_bank()
                    self.historicalImageBankDone.emit(True, json.dumps(result))
                except Exception as exc:
                    self.historicalImageBankDone.emit(
                        False, explain("Acervo de fotos", exc))

            threading.Thread(target=worker, name="sr-beta59-review-bank-download",
                             daemon=True).start()

        @Slot(str)
        def importHistoricalReviewZip(self, source: str) -> None:
            """Install only pending images from a separately downloaded bank ZIP."""
            target = _qml_file_path(source, ".zip", QUrl)
            if target is None or not target.is_file():
                self._status = "Selecione o ZIP histórico de revisão baixado do GitHub."
                self.statusChanged.emit()
                return
            self._status = "Conferindo e importando imagens para revisão..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .historical_review_import import import_historical_review_zip
                    result = import_historical_review_zip(target)
                    self.historicalImageBankDone.emit(True, json.dumps(result))
                except Exception as exc:
                    self.historicalImageBankDone.emit(False, explain("Acervo de fotos", exc))

            threading.Thread(target=worker, name="sr-historic-images-import", daemon=True).start()

        def _finish_historical_bank_import(self, ok: bool, response: str) -> None:
            if ok:
                data = json.loads(response)
                self._status = (
                    f"Banco SR: {data['installed_pending']} novas imagens para revisão; "
                    f"{data['already_present']} já existentes. Nenhuma aprovada automaticamente."
                )
                # The import only mutates the local photo library. Explicit
                # product associations are done separately in the review panel.
                self.refreshProductImages()
                self._publish_scene()
            else:
                self._status = "Falha na importação do Banco SR: " + response
            self.statusChanged.emit()

        @Slot(str)
        def searchProductImage(self, name: str) -> None:
            """Abre o Google Imagens no navegador com o nome do produto."""
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            from srstudio.images.web_search import PASTE_HINT, image_search_url
            try:
                url = image_search_url(name)
            except ValueError as error:
                self._status = str(error)
            else:
                QDesktopServices.openUrl(QUrl(url))
                self._status = "Google Imagens aberto. " + PASTE_HINT.replace("Copie uma foto primeiro: no", "No") + \
                    " Depois use \"Colar imagem copiada\" no produto."
            self.statusChanged.emit()

        @Slot(str, str)
        def pasteProductImage(self, product_id: str, name: str) -> None:
            """A foto copiada no navegador (ou um arquivo copiado) vira a foto do produto."""
            from PySide6.QtGui import QGuiApplication

            from srstudio.images.web_search import PASTE_HINT
            clipboard = QGuiApplication.clipboard()
            data = clipboard.mimeData()
            source = ""
            image = clipboard.image()
            try:
                if not image.isNull():
                    if image.width() < 40 or image.height() < 40:
                        raise ValueError("A imagem copiada é pequena demais para um encarte.")
                    folder = Path(tempfile.gettempdir()) / "sr-studio-colar"
                    folder.mkdir(parents=True, exist_ok=True)
                    target = folder / f"foto-colada-{sha256(str(id(image)).encode() + os.urandom(8)).hexdigest()[:12]}.png"
                    if not image.save(str(target), "PNG"):
                        raise ValueError("Não consegui guardar a imagem copiada.")
                    source = str(target)
                elif data is not None and data.hasUrls():
                    local = [url.toLocalFile() for url in data.urls() if url.isLocalFile()]
                    source = next((path for path in local if Path(path).suffix.lower() in
                                   {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}), "")
                if not source:
                    raise ValueError(PASTE_HINT)
            except ValueError as error:
                self._status = str(error)
                self.statusChanged.emit()
                return
            self.attachProductImage(product_id, name, source)

        @Slot(str, str, str)
        def attachProductImage(self, product_id: str, name: str, source: str) -> None:
            if not product_id.strip():
                self._status = "Produto sem código; imagem não vinculada."
                self.statusChanged.emit()
                return
            self._status = "Preparando a foto do produto..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .product_cutout import imported_photo
                    from .studio_gallery import store_everywhere
                    made = imported_photo(_local(source))
                    entry = {**store_everywhere(product_id, name, str(made.path)), "note": "Fundo removido." if made.done else made.note}
                    self.productImageDone.emit(True, product_id, json.dumps(entry), "")
                except Exception as exc:
                    self.productImageDone.emit(False, product_id, "", explain("Foto do produto", exc))

            threading.Thread(target=worker, name="sr-product-image-library", daemon=True).start()

        def _finish_product_image(self, ok: bool, product_id: str, payload: str, error: str) -> None:
            if ok:
                from .product_image_library import attach_image_to_document
                entry = json.loads(payload)
                if attach_image_to_document(session.document, product_id, entry):
                    from .offer_photos import bring, told
                    placed = told(bring(session, {product_id}))
                    self._status = ("Imagem vinculada ao produto e salva na biblioteca. " + str(entry.get("note") or "")).rstrip() + placed
                    self._schedule_autosave()
                    self._publish_scene()
                else:
                    self._status = "Imagem salva pelo código; o produto não está no catálogo atual."
            else:
                self._status = "Não foi possível vincular a imagem: " + error
            self.statusChanged.emit()

        @Slot(str)
        def attachProductImagesBatch(self, payload: str) -> None:
            """Save only the product/photo pairs explicitly confirmed in Qt."""
            try:
                requests = json.loads(payload)
                if not isinstance(requests, list):
                    raise ValueError("Lista de imagens inválida.")
                catalog = {str(item.get("id") or item.get("product_id") or "")
                           for item in session.document.metadata.get("products") or []
                           if isinstance(item, dict)}
                if any(str(item.get("product_id") or "") not in catalog for item in requests):
                    raise ValueError("A revisão inclui um produto fora da planilha atual.")
            except (ValueError, TypeError, AttributeError) as exc:
                self._status = f"Revisão em lote inválida: {exc}"
                self.statusChanged.emit()
                return

            def worker():
                try:
                    from .product_image_library import store_product_images_batch
                    from .studio_gallery import store_everywhere
                    entries = [store_everywhere(entry["product_id"], entry["name"], entry["image_path"]) for entry in store_product_images_batch(requests)]
                    self.productImagesBatchDone.emit(True, json.dumps(entries), "")
                except Exception as exc:
                    self.productImagesBatchDone.emit(False, "", explain("Fotos em lote", exc))

            threading.Thread(target=worker, name="sr-product-image-batch", daemon=True).start()

        def _finish_product_images_batch(self, ok: bool, payload: str, error: str) -> None:
            if ok:
                from .product_image_library import attach_image_to_document
                entries = json.loads(payload)
                for entry in entries:
                    attach_image_to_document(session.document, entry["product_id"], entry)
                from .offer_photos import bring, told
                placed = told(bring(session, {str(entry["product_id"]) for entry in entries}))
                self._status = f"{len(entries)} imagens confirmadas e salvas para futuras planilhas." + placed
                self._schedule_autosave()
                self._publish_scene()
                self._cut_catalog({entry["image_path"] for entry in entries})  # o lote entra na hora; os fundos saem depois
            else:
                self._status = "Não foi possível confirmar o lote: " + error
            self.statusChanged.emit()

        def _node_photo(self, node_id: str) -> str:
            from .image_autofit import fitted_product_source
            node = next((page.nodes[node_id] for page in session.document.pages if node_id in page.nodes), None)
            return fitted_product_source(session.document, node) if node is not None else ""

        def _cut_imported(self, node_id: str) -> None:
            """A imagem acabou de entrar no encarte: ela já aparece, e o fundo sai logo depois."""
            from . import product_cutout
            from .cutout_queue import Task
            source = self._node_photo(node_id)
            if source and product_cutout.wanted() and product_cutout.available() and self._cutouts.add(Task(source, node_id)):
                self._status = "Imagem no encarte. Procurando o produto para tirar o fundo…"
                self.statusChanged.emit()

        def _cut_catalog(self, only: set[str] | None = None) -> None:
            """Planilha ou PPTX que entrou: as fotos dos produtos que ainda têm fundo são recortadas, uma a uma."""
            from . import product_cutout
            if (only is not None and not only - {""}) or not (product_cutout.wanted() and product_cutout.available()):
                return
            source = session.document.to_dict()

            def worker():
                from .cutout_queue import photos_with_background
                from .model import GraphicsDocument
                found = photos_with_background(GraphicsDocument.from_dict(source), only)
                self.cutoutFound.emit(json.dumps(found, ensure_ascii=False))
            threading.Thread(target=worker, name="sr-fotos-com-fundo", daemon=True).start()

        @Slot(str)
        def _queue_cutouts(self, raw: str) -> None:
            from .cutout_queue import Task
            for source in json.loads(raw):
                self._cutouts.add(Task(source))

        @Slot(str)
        def _finish_cutout(self, raw: str) -> None:
            answer = json.loads(raw)
            if not answer["node_id"]:
                self._finish_catalog_cutout(answer)
                return
            changed, message = False, str(answer["note"] or "")
            step = self._cut_after.pop(answer["node_id"], None)
            if answer["cut"]:
                changed, message = self._apply_cutout({"source": answer["source"], "cut": answer["cut"], "node_id": answer["node_id"],
                                                       "joined": step is not None and session.history.last is step})
            elif step is not None:
                message = ""  # ninguém pediu o recorte desta: não há o que avisar
            if changed:
                self._schedule_autosave()
                self._publish_scene()
            if message:
                self.set_status(message)

        def _apply_cutout(self, command: dict) -> tuple[bool, str]:
            try:
                result = router.dispatch({"name": "apply_cutout", **command})
                return result.changed, result.message
            except Exception as exc:  # noqa: BLE001 - a foto original continua no encarte
                return False, f"Não consegui trocar a foto pela recortada ({type(exc).__name__})."

        def _finish_catalog_cutout(self, answer: dict) -> None:
            """As da lista de produtos entram em grupos: a tela não se refaz a cada foto enquanto a pessoa trabalha."""
            if answer["cut"]:
                self._ready_cutouts.append([answer["source"], answer["cut"]])
            left = int(answer["left"])
            if self._ready_cutouts and (not left or len(self._ready_cutouts) >= CUTOUT_GROUP):
                pairs, self._ready_cutouts = self._ready_cutouts, []
                if self._apply_cutout({"pairs": pairs})[0]:
                    self._schedule_autosave()
                    self._publish_scene()
                    if not left:
                        self.set_status("Fundo das fotos dos produtos removido.")
            if left:
                self.set_status(f"Tirando o fundo das fotos dos produtos… {'falta 1' if left == 1 else f'faltam {left}'}.")

        @Slot(str, result=bool)
        def photoHasBackgroundCopy(self, node_id: str) -> bool:
            """A foto selecionada foi recortada pelo SR Studio e dá para devolver o fundo."""
            from .product_cutout import original_of
            source = self._node_photo(str(node_id or ""))
            return bool(source) and original_of(source) is not None

        @Slot(str)
        def restoreBackground(self, node_id: str) -> None:
            node_id = str(node_id or "")
            cut = self._node_photo(node_id)
            try:
                result = router.dispatch({"name": "restore_background", "node_id": node_id})
            except ValueError as exc:
                self.set_status(str(exc))
                return
            self._status = result.message
            if result.ok:
                original = str((result.payload or {}).get("source") or "")

                def worker():  # a biblioteca também volta: o próximo encarte usa a foto com o fundo
                    from .image_replace import _same_local_source
                    from .product_image_library import read_product_links, store_product_image
                    for key, link in read_product_links().items():
                        if _same_local_source(link["image_path"], cut):
                            store_product_image(key, str(link.get("name") or ""), original)
                threading.Thread(target=worker, name="sr-devolver-fundo", daemon=True).start()
                self._schedule_autosave()
                self._publish_scene()
            self.statusChanged.emit()

        @Slot(str)
        def removeSlotBackground(self, slot_id: str) -> None:
            """O produto acabou de entrar na página: sai só o fundo que existe. Foto já recortada, ou com o fundo devolvido, fica como está."""
            from . import product_cutout
            from .cutout_queue import Task
            from .model import BindingRole
            slot = session.page.slots.get(str(slot_id or ""))
            if slot is None:
                return
            image_id = str(slot.node_by_role.get(BindingRole.IMAGE.value) or "")
            source = self._node_photo(image_id) if image_id else ""
            if source and product_cutout.wanted() and product_cutout.available() and self._cutouts.add(Task(source, image_id)):
                self._cut_after[image_id] = session.history.last

        @Slot(str)
        def removeBackground(self, node_id: str) -> None:
            # Never download weights or run segmentation on the Qt UI thread.
            if self._bg_running:
                self._status = "Ainda estou tirando o fundo de outra foto."
                self.statusChanged.emit()
                return
            from .model import NodeKind
            node = session.page.node(str(node_id or ""))
            if node is None or node.kind not in (NodeKind.IMAGE, NodeKind.BACKGROUND):
                self._status = "Selecione uma imagem de produto para remover o fundo."
                self.statusChanged.emit()
                return
            source = str(node.metadata.get("bound_image_source") or node.metadata.get("source_url") or "")
            if not source and node.asset_id in session.document.assets:
                source = session.document.assets[node.asset_id].source
            from .image_replace import normalize_local_image_source
            try:
                source = str(normalize_local_image_source(source))
            except Exception as exc:
                self._status = "Só dá para tirar o fundo de uma foto deste computador: " + str(exc)
                self.statusChanged.emit()
                return
            from . import product_cutout
            if product_cutout.available():
                from .cutout_queue import Task
                if self._cutouts.add(Task(source, node.id, True)):
                    self._status = "Tirando o fundo da foto…"
                    self.statusChanged.emit()
                return
            self._bg_running = True
            self._status = "Tirando o fundo da foto (na primeira vez baixa um arquivo de 1,5 GB)..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .background_removal import remove_product_background
                    result = remove_product_background(source)
                    self.backgroundRemovalDone.emit(True, node_id, str(result), "")
                except Exception as exc:
                    self.backgroundRemovalDone.emit(False, node_id, "", explain("Tirar fundo", exc))
            threading.Thread(target=worker, name="sr-g2-withoutbg", daemon=True).start()

        def _finish_background_removal(self, ok: bool, node_id: str, output: str, error: str) -> None:
            self._bg_running = False
            if ok and output == self._node_photo(node_id):
                self._status = "Esta foto já está sem fundo."
            elif ok:
                try:
                    result = router.dispatch({"name": "replace_image", "node_id": node_id, "source": output})
                    if result.changed:
                        self._schedule_autosave()
                    self._status = "Fundo da foto removido." if result.ok else result.message
                    self._publish_scene()
                except Exception as exc:
                    self._status = "Não consegui pôr a foto sem fundo: " + str(exc)
            else:
                self._status = "Não consegui tirar o fundo; a foto continua como estava: " + error
            self.statusChanged.emit()

    return PhotoSlots
