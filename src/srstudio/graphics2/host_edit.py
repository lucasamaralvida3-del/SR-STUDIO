from __future__ import annotations

"""Edição na página: escolher, mover, comandos, estilos, efeitos e conferência.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

from pathlib import Path
import json
import os
import tempfile

from srstudio.diagnostics.error_log import explain
from .host_common import _qml_file_path


def edit_slots(Base, host):
    from PySide6.QtCore import Property, Slot, QUrl
    from PySide6.QtGui import QGuiApplication
    session, router = host.session, host.router

    class EditSlots(Base):
        @Slot(str)
        def selectNode(self, node_id: str) -> None:
            self._run({"name": "select", "node_id": node_id})

        @Slot(str, bool, bool)
        def selectNodeAdvanced(self, node_id: str, additive: bool, toggle: bool) -> None:
            self._run(
                {
                    "name": "select",
                    "node_id": node_id,
                    "additive": additive,
                    "toggle": toggle,
                    "semantic": True,
                    "semantic_scope": "auto",
                }
            )

        @Slot(float, float)
        def moveSelection(self, dx: float, dy: float) -> None:
            self._run({"name": "move", "dx": dx, "dy": dy, "snap": True})

        @Slot(float, float, float)
        def moveSelectionAtZoom(self, dx: float, dy: float, zoom: float) -> None:
            self._run({"name": "move", "dx": dx, "dy": dy, "snap": True, "zoom": zoom})

        @Slot()
        def undo(self) -> None:
            self._run({"name": "undo"})

        @Slot()
        def redo(self) -> None:
            self._run({"name": "redo"})

        @Slot(str, str)
        def editText(self, node_id: str, text: str) -> None:
            self._run({"name": "edit_text", "node_id": node_id, "text": text})

        @Slot(str, result=str)
        def penPoints(self, node_id: str) -> str:
            from .vector_shapes import anchors_on_page
            node = session.page.node(str(node_id))
            try:
                if node is None:
                    raise ValueError("Elemento não encontrado.")
                points, closed = anchors_on_page(node)
            except ValueError as exc:
                return json.dumps({"problem": str(exc)}, ensure_ascii=False)
            return json.dumps({"points": points, "closed": closed})

        @Property(str, constant=True)
        def shapesJson(self) -> str:
            from .vector_shapes import library
            return json.dumps(library(), ensure_ascii=False)

        @Property(str, constant=True)
        def effectsJson(self) -> str:
            from .node_effects import COLORS, PRESETS, RANGES
            return json.dumps({"presets": [{"id": key, "label": label} for key, (label, _values) in PRESETS.items()], "ranges": RANGES, "colors": COLORS}, ensure_ascii=False)

        @Slot(str, result=str)
        def lookJson(self, node_id: str) -> str:
            """O que o item tem agora, para o painel de efeitos."""
            from .effects_desk import _role_of, look_of, size_of
            from .node_effects import clean
            node = session.page.node(str(node_id))
            if node is None:
                return "{}"
            look = look_of(node)
            return json.dumps({"effects": clean(look.get("effects")), "curve": look.get("curve", 0), "gradient": look.get("gradient"), "repeats": bool(_role_of(session.page, node.id)[1]),
                               "opacity": node.opacity, "size": size_of(node)}, ensure_ascii=False)

        @Slot(str, result=str)
        def dispatch(self, payload: str) -> str:
            # sceneChanged publishes the canonical scene once after commit. Avoid
            # embedding a second full-scene serialization in the synchronous QML
            # command response, which is latency-sensitive on mouse release.
            result_raw = router.dispatch_json(payload, include_scene_payload=False)
            name, ok, changed = "", False, True
            try:
                result_data = json.loads(result_raw)
                self._status = str(result_data.get("message") or "")
                ok, changed = bool(result_data.get("ok")), bool(result_data.get("changed"))
                name = str(json.loads(payload).get("name") or "").strip().lower()
                if changed:
                    self._schedule_autosave()
                if ok and name in {"save_style", "delete_style"}:
                    self.libraryChanged.emit()
            except Exception:
                self._status = "Comando processado"
            self.statusChanged.emit()
            self._publish_result(name, ok, changed)
            if ok and name in {"replace_image", "add_image"}:  # diálogo, arrastar e soltar, painel: toda imagem que entra passa aqui
                self._cut_imported(str((result_data.get("payload") or {}).get("node_id") or ""))
            elif ok and changed and name == "apply_sheet_update":
                self._cut_catalog()
            if ok and changed and name in {"apply_sheet_update", "apply_price_update"} and (source := str((result_data.get("payload") or {}).get("source") or "")):
                from .host_files import _keep_sheet  # a planilha corrigida também vai para a estante e o histórico, como a primeira
                _keep_sheet(Path(source), session.document.metadata.get("products") or [])
            return result_raw

        @Slot(result=str)
        def flyerCheckJson(self) -> str:
            """Conferência do encarte com a planilha; só lê a cena."""
            from .flyer_check import check_flyer
            try:
                return json.dumps(check_flyer(session.document), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"rows": [], "errors": 0, "warnings": 0, "error": explain("Conferência do encarte", exc)})

        @Slot(result=str)
        def layoutOptionsJson(self) -> str:
            """Layouts que servem na página aberta; consulta pura, sem mexer na cena."""
            from .layout_swap import layout_options
            try:
                from .page_lead import lead_options
                return json.dumps({**layout_options(session.page), "lead": lead_options(session.page)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"count": 0, "layouts": [], "error": explain("Layouts da página", exc)})

        @Slot(result=str)
        def readyTextsJson(self) -> str:
            from .ready_texts import catalog
            return json.dumps(catalog(), ensure_ascii=False)

        @Slot(result=str)
        def campaignGalleryJson(self) -> str:
            """Todas as campanhas, com miniatura e selo, para trocar o visual do encarte pronto."""
            from .campaign_change import campaign_gallery
            return json.dumps(campaign_gallery(), ensure_ascii=False)

        @Slot(result=str)
        def flyerLogosJson(self) -> str:
            """Logos de promoção para pôr no lugar da que está no encarte."""
            from .flyer_colors import logos
            return json.dumps([{key: row[key] for key in ("id", "name", "preview_url")} for row in logos()], ensure_ascii=False)

        @Slot(result=str)
        def styleListJson(self) -> str:
            """Estilos criados pela pessoa e selos do SR para o topo do encarte."""
            from .style_copy import seals, user_styles
            return json.dumps({"styles": user_styles(), "seals": seals()}, ensure_ascii=False)

        @Slot(str, result=str)
        def readStyleJson(self, raw: str) -> str:
            """Mede a foto escolhida ou a imagem copiada; não mexe no encarte."""
            from .style_copy import read_photo
            try:
                if raw == "clipboard:":
                    picture = QGuiApplication.clipboard().image()
                    if picture.isNull():
                        raise ValueError("Não há imagem copiada. Copie a imagem do encarte e cole de novo.")
                    source = Path(tempfile.gettempdir()) / "sr-estilo-copiado.png"
                    if not picture.save(str(source)):
                        raise ValueError("Não consegui ler a imagem copiada.")
                else:
                    source = _qml_file_path(raw, "", QUrl)
                    if source is None:
                        raise ValueError("Escolha a foto do encarte.")
                return json.dumps(read_photo(source), ensure_ascii=False)
            except ValueError as exc:
                return json.dumps({"error": str(exc)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"error": f"Não consegui medir esta foto ({type(exc).__name__})."}, ensure_ascii=False)

        @Slot(str, result=str)
        def stylePreviewJson(self, raw: str) -> str:
            from .style_copy import preview, sample_photos
            try:
                return json.dumps({**preview(json.loads(raw)), "photos": sample_photos(session.document)}, ensure_ascii=False)
            except ValueError as exc:
                return json.dumps({"error": str(exc)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"error": f"Prévia indisponível ({type(exc).__name__})."}, ensure_ascii=False)

        @Property(bool, constant=True)
        def canDictate(self) -> bool:
            return os.name == "nt"

        @Slot()
        def startDictation(self) -> None:
            """Abre o ditado do próprio Windows (tecla Windows + H) no campo que está com o cursor."""
            if os.name != "nt":
                return
            import ctypes
            for key, up in ((0x5B, 0), (0x48, 0), (0x48, 2), (0x5B, 2)):
                ctypes.windll.user32.keybd_event(key, 0, up, 0)

    return EditSlots
