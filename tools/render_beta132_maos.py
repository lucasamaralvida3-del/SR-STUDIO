#!/usr/bin/env python3
"""Beta 1.32: uma pessoa usando o Estúdio com o mouse e o teclado. Procura o que atrapalha, e não só o que quebra."""
from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    home = root / "maos132"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(home / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(home / "autosave")
    from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QImage
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import qt_host
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    app = QGuiApplication.instance() or QGuiApplication(["maos-132"])
    offers = (("PICANHA BOVINA", "59.90"), ("MAMINHA BOVINA", "39.90"), ("COSTELA BOVINA", "24.90"), ("LINGUICA TOSCANA", "17.90"), ("BACON EM CUBOS", "31.50"),
              ("ACEM BOVINO", "37.86"), ("FRANGO RESFRIADO", "8.99"))
    from PIL import Image, ImageDraw
    pictures = []
    for n in range(len(offers)):
        picture = Image.new("RGBA", (600, 460), (0, 0, 0, 0))
        ImageDraw.Draw(picture).ellipse((60, 40, 540, 420), fill=(150 + 12 * n, 60 + 20 * n, 50, 255), outline=(60, 20, 20, 255), width=10)
        picture.save(home / f"foto{n}.png")
        pictures.append(str(home / f"foto{n}.png"))
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": name, "original_name": name, "price": price, "unit": "KG", "image_path": pictures[n] if n < 6 else ""} for n, (name, price) in enumerate(offers)]
    result = ItemSlotCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "24/12/2026", "model": "original"})
    assert result.ok, result.message
    hosts: list = []
    original = qt_host.photo_slots

    def watched(base, host):
        hosts.append(host)
        return original(base, host)
    qt_host.photo_slots = watched
    qt_host.GraphicsCommandRouter = ItemSlotCommandRouter
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def window():
        return next((item for item in QGuiApplication.topLevelWindows() if hasattr(item, "grabWindow") and item.isVisible()), None)

    def settle(seconds: float = .5) -> None:
        limit = time.time() + seconds
        while time.time() < limit:
            app.processEvents()
            time.sleep(.01)

    def find(name: str):
        waiting = [window().contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if item.objectName() == name:
                return item
            waiting += item.childItems()
        return None

    def texted(words: str, kind: str = ""):
        waiting = [window().contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if words in (str(item.property("placeholderText") or ""), str(item.property("text") or ""), str(item.property("label") or "")) and kind in item.metaObject().className():
                return item
            waiting += item.childItems()
        return None

    def middle(item) -> QPoint:
        return item.mapToScene(QPointF(item.property("width") / 2, item.property("height") / 2)).toPoint()

    def page():
        return hosts[-1].session.page

    def offer(name: str):
        return next(slot for slot in page().slots.values() if name in str((slot.metadata.get("product_snapshot") or {}).get("name") or ""))

    def where(node_id: str) -> QPoint:
        item = find("sceneNode-" + node_id)
        assert item is not None, node_id
        return middle(item)

    def click(at: QPoint, button=Qt.LeftButton, keys=Qt.NoModifier) -> None:
        QTest.mouseMove(window(), at)
        settle(.05)
        QTest.mouseClick(window(), button, keys, at)
        settle(.3)

    def double(at: QPoint) -> None:
        click(at)
        QTest.mouseDClick(window(), Qt.LeftButton, Qt.NoModifier, at)
        settle(.5)

    def key(value, keys=Qt.NoModifier) -> None:
        QTest.keyClick(window(), value, keys)
        settle(.3)

    def write(text: str) -> None:
        for char in text:
            QTest.keyClick(window(), char)
        settle(.2)

    def drag(start: QPoint, end: QPoint, keys=Qt.NoModifier) -> None:
        QTest.mouseMove(window(), start)
        QTest.mousePress(window(), Qt.LeftButton, keys, start)
        for step in range(1, 13):
            QTest.mouseMove(window(), start + (end - start) * step / 12)
            settle(.03)
        QTest.mouseRelease(window(), Qt.LeftButton, keys, end)
        settle(.6)

    def shot(name: str) -> None:
        window().grabWindow().save(str(root / f"noite-132-maos-{name}.png"))

    def price(name: str) -> str:
        slot = offer(name)
        return "".join(str(page().nodes[slot.node_by_role[role]].text) for role in ("price_reais", "price_cents") if slot.node_by_role.get(role))

    def corner() -> QPoint:
        sheet = find("sheet")
        return sheet.mapToScene(QPointF(-30, sheet.height() / 2)).toPoint()

    def hidden_buttons(moment: str) -> None:
        """Botão que existe mas ficou fora da janela, e não dá para rolar até ele."""
        lost, waiting = [], [(window().contentItem(), False)]
        while waiting:
            item, rolls = waiting.pop(0)
            if not item.isVisible() or not item.opacity():
                continue
            kind = item.metaObject().className()
            rolls = rolls or any(word in kind for word in ("Flickable", "ListView", "GridView", "ScrollView"))
            if ("Button" in kind or "Push" in kind or "Field" in kind or "ComboBox" in kind) and not rolls and item.width() > 4:
                at = middle(item)
                if not (0 <= at.x() < window().width() and 0 <= at.y() < window().height()):
                    lost.append((item.objectName() or str(item.property("label") or item.property("text") or kind), at.x(), at.y()))
            waiting += [(child, rolls) for child in item.childItems()]
        check(not lost, f"nada fora da janela {window().width()}x{window().height()}: {moment} {ascii(lost[:8])}")

    def session_of_a_person() -> None:
        hidden_buttons("ao abrir")
        nodes = len(page().nodes)
        # ---- escrever na página
        click(corner())
        QTest.keyClick(window(), Qt.Key_T)
        trail = []
        for _ in range(12):
            focus = window().activeFocusItem()
            trail.append((window().property("inlineTextId")[-6:], focus.metaObject().className()[:24] if focus else None, len(page().nodes), str(hosts[-1].session.anchor_id)[-6:]))
            settle(.04)
        print("depois do T:", trail, flush=True)
        check(window().property("inlineTextId") != "", "T começa um texto na página")
        write("NATAL SR")
        shot("escrevendo")
        click(corner())
        words = [node for node in page().nodes.values() if str(node.text or "") == "NATAL SR"]
        check(len(words) == 1 and window().property("inlineTextId") == "", f"clicar fora guarda o texto ({[node.text for node in page().nodes.values() if node.name == 'Texto']})")
        key(Qt.Key_Z, Qt.ControlModifier)
        key(Qt.Key_Z, Qt.ControlModifier)
        check(len(page().nodes) == nodes, "dois Ctrl+Z desfazem o texto novo")
        key(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
        check(len(page().nodes) == nodes + 1, "Ctrl+Shift+Z refaz")
        key(Qt.Key_Z, Qt.ControlModifier)

        # ---- digitar em um campo não mexe na página
        field = texted("⌕  Buscar produtos...")
        assert field is not None, "campo de busca"
        click(middle(field))
        before = hosts[-1].session.document.to_dict()
        grid = window().property("showGrid")
        write("TGPE")
        key(Qt.Key_Backspace)
        key(Qt.Key_Delete)
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_D, Qt.ControlModifier)
        key(Qt.Key_G, Qt.ControlModifier)
        key(Qt.Key_X, Qt.ControlModifier)
        key(Qt.Key_V, Qt.ControlModifier)
        key(Qt.Key_Left)
        check(hosts[-1].session.document.to_dict() == before and window().property("showGrid") == grid, "digitar na busca não mexe no encarte")
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_Delete)
        write("PICANHA")
        shot("busca")
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_Delete)

        # ---- preço com dois cliques
        slot = offer("COSTELA")
        double(where(slot.node_by_role["price_reais"]))
        editor = window().findChild(object, "productEditor")
        check(editor is not None and bool(editor.property("visible")), "dois cliques no preço abrem o produto")
        settle(.4)
        key(Qt.Key_A, Qt.ControlModifier)
        write("12,9")
        shot("preco")
        key(Qt.Key_Return)
        settle(.5)
        check("12" in price("COSTELA") and "90" in price("COSTELA"), f"Enter guarda o preço ({price('COSTELA')})")
        check(not bool(editor.property("visible")), "e fecha a janela")
        key(Qt.Key_Escape)
        key(Qt.Key_Z, Qt.ControlModifier)
        check("24" in price("COSTELA"), f"Ctrl+Z devolve ({price('COSTELA')})")

        # ---- nome com dois cliques
        slot = offer("MAMINHA")
        name_id = slot.node_by_role["name"]
        double(where(name_id))
        check(window().property("inlineTextId") == name_id, "dois cliques no nome deixam escrever")
        key(Qt.Key_A, Qt.ControlModifier)
        write("MAMINHA MATURATTA")
        key(Qt.Key_Escape)
        check("MATURATTA" not in str(page().nodes[name_id].text), "Esc desiste")
        double(where(name_id))
        key(Qt.Key_A, Qt.ControlModifier)
        write("MAMINHA MATURATTA")
        click(corner())
        check("MATURATTA" in str(page().nodes[name_id].text), "clicar fora guarda")
        shot("nome")

        # ---- mudar o preço de quem teve o nome escrito, a cor e o lugar mudados na página
        click(where(name_id))
        key(Qt.Key_Right, Qt.ShiftModifier)
        hosts[-1].router.dispatch({"name": "text_style", "color": "#FFD21F"})
        at = page().nodes[name_id].transform.x
        double(where(offer("MAMINHA").node_by_role["price_reais"]))
        settle(.4)
        check(window().findChild(object, "editName").property("text") == "MAMINHA MATURATTA", "a janela do produto mostra o nome escrito na página")
        key(Qt.Key_A, Qt.ControlModifier)
        write("41,9")
        key(Qt.Key_Return)
        settle(.5)
        node = page().nodes[offer("MAMINHA").node_by_role["name"]]
        check("41" in price("MAMINHA") and "MATURATTA" in str(node.text) and node.style["color"] == "#FFD21F" and abs(node.transform.x - at) < 2,
              f"mudar o preço não mexe no nome, na cor nem no lugar ({price('MAMINHA')}, {node.text!r}, {node.style['color']}, {node.transform.x - at:.1f})")
        shot("preco-depois")

        # ---- setas, tirar e devolver
        slot = offer("BACON")
        image = slot.node_by_role["name"]
        click(where(image))
        at = page().nodes[image].transform.x
        anchor = hosts[-1].session.anchor_id
        key(Qt.Key_Right)
        check(anchor is not None, f"um clique seleciona ({anchor})")
        shot("selecionado")
        key(Qt.Key_Z, Qt.ControlModifier)
        check(abs(page().nodes[image].transform.x - at) < .01, "seta e Ctrl+Z voltam ao lugar")
        click(where(offer("BACON").node_by_role["name"]))
        hidden_buttons("com uma oferta selecionada")
        button = find("removeOfferButton")
        check(button is not None, "o botão de tirar a oferta aparece")
        if button is not None:
            click(middle(button))
            check(not any("BACON" in str((s.metadata.get("product_snapshot") or {}).get("name") or "") for s in page().slots.values() if s.product_id), "a oferta saiu")
            shot("tirou")
            key(Qt.Key_Z, Qt.ControlModifier)
            check(any("BACON" in str((s.metadata.get("product_snapshot") or {}).get("name") or "") for s in page().slots.values() if s.product_id), "e volta com Ctrl+Z")

        # ---- trocar duas ofertas arrastando
        first, second = offer("PICANHA"), offer("FRANGO")
        a, b = where(first.node_by_role["name"]), where(second.node_by_role["name"])
        drag(a, b)
        shot("arrastou")
        print("depois de arrastar:", hosts[-1].session.document.active_page_id == page().id, flush=True)
        key(Qt.Key_Z, Qt.ControlModifier)

        # ---- da lista para a página
        click(where(offer("ACEM").node_by_role["name"]))
        click(middle(find("removeOfferButton")))
        total = sum(bool(slot.product_id) for slot in page().slots.values())
        click(middle(texted("⌕  Buscar produtos...")))
        write("ACEM")
        settle(.4)
        row = texted("ACEM BOVINO")
        shot("lista")
        check(row is not None, "o produto continua na lista")
        if row is not None:
            drag(middle(row), where(offer("PICANHA").node_by_role["name"]))
            shot("da-lista")
            names = [str((slot.metadata.get("product_snapshot") or {}).get("name") or "") for slot in page().slots.values() if slot.product_id]
            check(any("ACEM" in name for name in names), f"arrastar da lista põe na página ({len(names)} de {total + 1})")
            key(Qt.Key_Z, Qt.ControlModifier)
            back = [str((slot.metadata.get("product_snapshot") or {}).get("name") or "") for slot in page().slots.values() if slot.product_id]
            check(any("PICANHA" in name for name in back), "um Ctrl+Z devolve quem estava no lugar")
        click(middle(texted("⌕  Buscar produtos...")))
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_Delete)
        click(corner())

        # ---- foto copiada da internet para um produto que já está na página
        empty = offer("FRANGO").node_by_role["image"]
        check(not page().nodes[empty].asset_id, "o frango está sem foto")
        QGuiApplication.clipboard().setImage(QImage(pictures[6]))
        click(middle(texted("⌕  Buscar produtos...")))
        write("FRANGO")
        settle(.4)
        paste = find("pasteProductImage")
        check(paste is not None, "aparece Colar imagem copiada")
        if paste is not None:
            click(middle(paste))
            for _ in range(20):
                settle(.5)
                if page().nodes[offer("FRANGO").node_by_role["image"]].asset_id:
                    break
            check(bool(page().nodes[offer("FRANGO").node_by_role["image"]].asset_id), f"a foto colada entra na oferta da página ({window().property('title') and ''}{hosts[-1].session.history.undo_label})")
            shot("colou-foto")
        click(middle(texted("⌕  Buscar produtos...")))
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_Delete)
        click(corner())

        # ---- foto: dois cliques, ajustar, voltar
        image = offer("COSTELA").node_by_role.get("image")
        check(bool(image) and bool(page().nodes[image].asset_id), "a oferta tem foto")
        if image:
            click(where(image))
            hidden_buttons("com uma foto selecionada")
            shot("foto")
            double(where(image))
            settle(1.5)
            check(bool(window().property("photoOpen")), "dois cliques na foto abrem o editor de foto")
            hidden_buttons("no editor de foto")
            shot("editor-foto")
            key(Qt.Key_Escape)
            settle(.6)
            check(not bool(window().property("photoOpen")), "Esc fecha o editor de foto")

        # ---- teclado: tudo, copiar, colar, apagar
        before = len(page().nodes)
        click(corner())
        key(Qt.Key_A, Qt.ControlModifier)
        shot("tudo")
        key(Qt.Key_Escape)
        click(where(offer("PICANHA").node_by_role["name"]))
        key(Qt.Key_C, Qt.ControlModifier)
        key(Qt.Key_V, Qt.ControlModifier)
        shot("colou")
        print("copiar e colar:", before, "->", len(page().nodes), flush=True)
        while len(page().nodes) != before and hosts[-1].session.history.can_undo:
            key(Qt.Key_Z, Qt.ControlModifier)
        click(where(offer("PICANHA").node_by_role["name"]))
        key(Qt.Key_Delete)
        shot("apagou")
        print("Delete no nome:", before, "->", len(page().nodes), [str((slot.metadata.get("product_snapshot") or {}).get("name") or "") for slot in page().slots.values()], flush=True)
        key(Qt.Key_Z, Qt.ControlModifier)
        check(len(page().nodes) == before, "Ctrl+Z devolve o que foi apagado")

        # ---- texto solto: cor e tamanho pela barra
        click(corner())
        QTest.keyClick(window(), Qt.Key_T)
        settle(.4)
        write("LEVE 3 PAGUE 2")
        click(corner())
        text = next(node for node in page().nodes.values() if str(node.text or "") == "LEVE 3 PAGUE 2")
        click(where(text.id))
        hidden_buttons("com um texto selecionado")
        size = page().nodes[text.id].style["font_size"]
        click(middle(texted("A+")))
        check(page().nodes[text.id].style["font_size"] > size, "A+ aumenta a letra")
        shot("texto")
        key(Qt.Key_Delete)
        check(text.id not in page().nodes, "Delete apaga o texto")

        # ---- botão direito na página
        thumb = find("pageLayoutButton-0")
        click(middle(thumb) - QPoint(0, 30), Qt.RightButton)
        settle(.4)
        shot("menu-pagina")
        key(Qt.Key_Escape)

        # ---- pedir escrevendo
        key(Qt.Key_K, Qt.ControlModifier)
        settle(.5)
        write("picanha a 49,90")
        shot("pedido")
        key(Qt.Key_Return)
        settle(1)
        shot("pedido-feito")
        check("49" in price("PICANHA"), f"o pedido escrito muda o preço ({price('PICANHA')})")
        key(Qt.Key_Escape)

        # ---- montar com vários enunciados: a janela é a mais alta do Estúdio
        kept = hosts[-1].session.document.metadata["products"]
        hosts[-1].session.document.metadata["products"] = [
            {"id": f"{part}-{n}", "code": f"{part}{n}", "name": f"PRODUTO {part} {n}", "price": 5.9 + n, "unit": "UN", "metadata": {"section": title, "section_number": part}}
            for part, title in enumerate(("OFERTAS DA LIMPEZA", "OFERTA DAS CERVEJAS", "HORTIFRUTI", "PADARIA", "OFERTAS DO AÇOUGUE", "MERCEARIA")) for n in range(6)]
        click(middle(find("autoAssembleButton")))
        settle(1.2)
        shot("montar")
        hidden_buttons("montar com seis enunciados")
        check(find("cardConfirm") is not None and find("cardCancel") is not None, "os botões da janela aparecem")
        click(middle(find("cardCancel")))
        hosts[-1].session.document.metadata["products"] = kept

        flyer_with_many_pages()
        photo_and_tv()

        # ---- janelas de cima
        for name, slug in (("checkButton", "conferir"), ("exportButton", "exportar"), ("talkButton", "pedir"), ("updatePricesButton", "planilha")):
            button = find(name)
            assert button is not None, name
            click(middle(button))
            settle(.8)
            shot(slug)
            hidden_buttons(slug)
            key(Qt.Key_Escape)
            settle(.4)
            check(not bool(window().property("showCheck")), f"Esc fecha ({slug})")

    def flyer_with_many_pages() -> None:
        """Montar, trocar de página, levar produto para outra, excluir, trocar layout, campanha e data."""
        document = lambda: hosts[-1].session.document  # noqa: E731
        document().metadata["products"] = [
            {"id": f"{part}-{n}", "code": f"{part}{n}", "name": f"{word} {n}", "price": 5.9 + n, "unit": "UN", "image_path": pictures[n], "metadata": {"section": title, "section_number": part}}
            for part, (title, word) in enumerate((("OFERTAS DA LIMPEZA", "SABAO"), ("OFERTA DAS CERVEJAS", "CERVEJA"), ("PADARIA", "PAO"))) for n in range(5)]
        old = len(document().pages)
        click(middle(find("autoAssembleButton")))
        settle(1)
        click(middle(find("cardConfirm")))
        settle(2)
        shot("montado")
        check(len(document().pages) == old + 3, f"montar cria uma página por enunciado ({old} -> {len(document().pages)})")

        def pages_of(name: str) -> list[int]:
            return [n for n, item in enumerate(document().pages) for slot in item.slots.values()
                    if slot.product_id and name in str((slot.metadata.get("product_snapshot") or {}).get("name") or "")]

        def priced() -> dict:
            return {str(slot.product_id): "".join(str(item.nodes[slot.node_by_role[role]].text) for role in ("price_reais", "price_cents"))
                    for item in document().pages for slot in item.slots.values() if slot.product_id}

        def thumb(index: int) -> QPoint:
            strip = find("pageFlick")
            return strip.mapToScene(QPointF(8 + 88 * index + 38 - strip.property("contentX"), strip.height() / 2 - 22)).toPoint()
        click(thumb(1))
        check(document().pages[1].id == document().active_page_id, "clicar na miniatura abre a página")
        shot("pagina-2")

        # ---- produto da lista para a miniatura de outra página
        home = pages_of("CERVEJA 2")
        field = texted("⌕  Buscar produtos...")
        click(middle(field))
        write("CERVEJA 2")
        settle(.4)
        drag(middle(texted("CERVEJA 2", "Label")), thumb(1))
        settle(.5)
        check(pages_of("CERVEJA 2") == [1] and home != [1], f"arrastar para a miniatura muda de página ({home} -> {pages_of('CERVEJA 2')})")
        shot("levou")
        key(Qt.Key_Z, Qt.ControlModifier)
        check(pages_of("CERVEJA 2") == home, f"um Ctrl+Z devolve ({pages_of('CERVEJA 2')})")
        click(middle(field))
        key(Qt.Key_A, Qt.ControlModifier)
        key(Qt.Key_Delete)
        click(corner())

        # ---- excluir a página e desfazer pelo aviso
        total = len(document().pages)
        click(thumb(2))
        click(middle(find("pageDeleteButton-2")))
        settle(.4)
        check(len(document().pages) == total - 1, "o × exclui a página")
        shot("excluiu")
        undo = find("noticeUndo")
        check(undo is not None, "o aviso oferece desfazer")
        if undo is not None:
            click(middle(undo))
            check(len(document().pages) == total, "e desfaz")

        # ---- trocar o layout de uma página
        click(thumb(1))
        click(middle(find("pageLayoutButton-1")))
        settle(1)
        shot("layouts")
        grid = find("swapGrid")
        check(grid is not None, "Trocar layout abre as opções")
        if grid is not None:
            named = sorted(str(slot.product_id) for slot in page().slots.values() if slot.product_id)
            where_was = [round(slot.bounds.x) for slot in page().slots.values()] if hasattr(next(iter(page().slots.values())), "bounds") else [round(node.transform.x) for node in page().nodes.values()]
            click(grid.mapToScene(QPointF(grid.width() * .75, 80)).toPoint())
            settle(.8)
            now = [round(slot.bounds.x) for slot in page().slots.values()] if hasattr(next(iter(page().slots.values())), "bounds") else [round(node.transform.x) for node in page().nodes.values()]
            check(sorted(str(slot.product_id) for slot in page().slots.values() if slot.product_id) == named, "trocar o layout mantém os produtos")
            check(now != where_was, "e muda a posição")
            shot("trocou-layout")
            key(Qt.Key_Z, Qt.ControlModifier)

        # ---- campanha e validade
        window().setProperty("studioSection", 6)
        settle(1)
        field = find("flyerDateField")
        if field is None:
            for section in range(3, 9):
                window().setProperty("studioSection", section)
                settle(.4)
                field = find("flyerDateField")
                if field is not None:
                    print("Fundos é a seção", section, flush=True)
                    break
        click(middle(field))
        write("28/12/2026")
        click(middle(find("flyerDateSave")))
        settle(.6)
        dated = [any("28/12" in str(node.text or "") for node in item.nodes.values()) for item in document().pages]
        check(all(dated), f"a validade muda em todas as páginas ({dated})")
        shot("data")
        card = find("campaign_natal") or find("campaign_ano-novo") or find("campaign_pascoa")
        if card is None:
            print("campanhas à vista:", [name for name in ("campaign_natal", "campaign_quinta-file") if find(name)], flush=True)
        else:
            prices = priced()
            click(middle(card))
            settle(1.5)
            after = priced()
            check(len(prices) > 5 and prices == after, "trocar a campanha não muda preço")
            shot("campanha")
        window().setProperty("studioSection", 0)
        settle(.4)

        # ---- página em branco e excluir tudo
        total = len(document().pages)
        click(middle(texted("Adicionar página", "Label")))
        check(len(document().pages) == total + 1, "Adicionar página")
        drag(middle(texted("SABAO 0", "Label")), find("sheet").mapToScene(QPointF(find("sheet").width() / 2, find("sheet").height() / 2)).toPoint())
        settle(.6)
        shot("em-branco")
        print("produto na página em branco:", pages_of("SABAO 0"), len(document().pages), flush=True)
        click(middle(find("deleteAllButton")))
        settle(.5)
        click(middle(find("deleteAllConfirm")))
        settle(.6)
        shot("vazio")
        check(bool(window().property("flyerEmpty")), "Excluir todas deixa o encarte vazio")
        key(Qt.Key_Z, Qt.ControlModifier)
        settle(.6)
        check(len(document().pages) == total + 1, f"um Ctrl+Z traz todas ({len(document().pages)} de {total + 1})")

    def photo_and_tv() -> None:
        """Editor de foto e painel da TV, com o mouse."""
        def scan(prefix: str, root_item=None) -> list:
            found, waiting = [], [root_item or window().contentItem()]
            while waiting:
                item = waiting.pop(0)
                if item.isVisible():
                    if item.objectName().startswith(prefix):
                        found.append(item)
                    waiting += item.childItems()
            return found
        slot = next(item for item in page().slots.values() if item.product_id)
        image = slot.node_by_role["image"]
        before = page().nodes[image].asset_id
        source = hosts[-1].session.document.assets[before].source
        double(where(image))
        settle(1.5)
        view = find("photoStage")
        check(view is not None, "o editor de foto abre")
        center = middle(view)
        click(middle(texted("Borracha")))
        drag(center - QPoint(60, 0), center + QPoint(60, 0))
        settle(.8)
        shot("foto-borracha")
        undo = find("photoUndo")
        check(undo.isEnabled(), "a borracha entra no Desfazer da foto")
        key(Qt.Key_Z, Qt.ControlModifier)
        settle(.5)
        check(not find("photoUndo").isEnabled(), "Ctrl+Z desfaz só a foto")
        drag(center - QPoint(60, 0), center + QPoint(60, 0))
        settle(.6)
        key(Qt.Key_Escape)
        settle(.6)
        shot("foto-sair")
        stay = find("photoStay")
        check(stay is not None, "Esc com mudança pergunta antes de sair")
        if stay is not None:
            click(middle(stay))
        click(middle(find("photoUse")))
        settle(2)
        check(not bool(window().property("photoOpen")), "Usar no encarte volta para a página")
        node = page().nodes[image]
        check(hosts[-1].session.document.assets[node.asset_id].source != source, "e a foto nova está na página")
        shot("foto-usada")
        key(Qt.Key_Z, Qt.ControlModifier)
        check(hosts[-1].session.document.assets[page().nodes[image].asset_id].source == source, "Ctrl+Z devolve a foto")

        # ---- TV
        click(middle(find("rail_9")))
        settle(4)
        shot("tv")
        hidden_buttons("na TV")
        for name in ("tvModeStill", "tvModeVideo", "tvShelfStyles", "tvShelfEffects", "tvShelfLayouts"):
            click(middle(find(name)))
            settle(.8)
            shot(name.lower())
        offers = scan("tvOffer")
        check(len(offers) > 1, f"a TV mostra as ofertas ({len(offers)})")
        if len(offers) > 1:
            click(middle(offers[1]))
            settle(.5)
            shot("tv-oferta")
            hidden_buttons("na TV com uma oferta escolhida")
            hide = find("tvHideOffer")
            check(hide is not None, "dá para tirar a oferta da TV")
            if hide is not None:
                click(middle(hide))
                settle(1)
                check(len(scan("tvOffer")) == len(offers) - 1, f"a oferta saiu da TV ({len(scan('tvOffer'))})")
                key(Qt.Key_Z, Qt.ControlModifier)
                settle(1)
                check(len(scan("tvOffer")) == len(offers), "Ctrl+Z devolve a oferta à TV")
        click(middle(find("tvBig")))
        settle(1)
        shot("tv-grande")
        key(Qt.Key_Escape)
        settle(.5)
        check(find("tvBig") is not None, "Esc sai da tela cheia")
        click(middle(find("rail_0")))
        settle(.6)

    def begin() -> None:
        try:
            settle(3)
            session_of_a_person()
        except BaseException:  # noqa: BLE001
            traceback.print_exc()
            failures.append("a conferência parou")
            shot("parou")
        noted = Path.home() / ".srstudio5" / "logs" / "erros.log"
        screen = [line[:300] for line in (noted.read_text(encoding="utf-8", errors="replace").splitlines() if noted.is_file() else ()) if ".qml" in line]
        print("FALHAS:", ascii(failures), ascii(screen[:8]), flush=True)
        sys.stdout.flush()
        os._exit(int(bool(failures)))
    QTimer.singleShot(1500, begin)
    qt_host.launch_qt_quick_editor(session.document, graphics_api="auto" if app.platformName() == "windows" else "software")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
