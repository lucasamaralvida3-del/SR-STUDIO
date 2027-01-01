"""Pedidos do celular feitos por este PC, sem abrir o editor: ``SRGraphicsEngine2Host.exe --mobile-job pedido.json resposta.json``.

O SR Studio baixa a planilha ou a foto, chama isto em outro processo e devolve a resposta para a loja.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .command_router import GraphicsCommandRouter
from .model import GraphicsDocument
from .operations import GraphicsSession
from .phone_choices import PhoneChoices, chosen_products, chosen_sections, missing_tail, photo_in_front, put_in_front
from srstudio.images.pixels import pixel_list


def projects_folder() -> Path:
    """Onde ficam os projetos feitos pelo celular, para abrir e acertar no PC."""
    return Path.home() / "Documents" / "SR Studio" / "Feitos pelo celular"


def options() -> dict[str, Any]:
    """O que este PC sabe montar, para o celular mostrar na escolha."""
    from .grid_flyers import MODELS
    from .layout_memory import learned_campaigns
    from .reference_flyers import CAMPAIGN_STYLE, CITIES
    from .flyer_themes import flyer_themes
    labels = {key: value["label"] for key, value in [*CAMPAIGN_STYLE.items(), *learned_campaigns().items()]}
    return {"flyer_choices": 2,  # 1: individuais, destaques e categorias; 2: também um encarte por enunciado
            "campaigns": [{"id": row["id"], "name": labels[row["id"]], "group": row["group"], "tag": row["tag"]} for row in flyer_themes()][:120],
            "cities": [{"id": key, "name": value.title()} for key, value in CITIES.items()], "models": [{"id": key, "name": value} for key, value in MODELS.items()]}


def _campaign_ids() -> list[str]:
    from .layout_memory import learned_campaigns
    from .reference_flyers import CAMPAIGN_STYLE
    return [*CAMPAIGN_STYLE, *learned_campaigns()]


def build_flyer(sheet: Path, params: dict[str, Any]) -> tuple[GraphicsDocument, str]:
    """Monta o encarte inteiro da planilha. Devolve o documento e o que conferir."""
    from .grid_flyers import suggest_highlights
    from .legacy_image_bank_bridge import hydrate_legacy_bank
    from .product_image_library import apply_stored_product_links
    from .qt_host import import_into_open_editor
    from .reference_flyers import has_photo, missing_price_products, slot_product
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    result = import_into_open_editor(session, router, sheet)
    if not result.ok:
        raise ValueError(result.message or "Não consegui ler a planilha.")
    if not session.document.metadata.get("products"):
        raise ValueError("Não achei produtos nesta planilha.")
    choices = PhoneChoices.read(params.get("note"))
    styles, unknown = chosen_sections(session.document, choices.styles, _campaign_ids())  # antes de sair quem está sem preço
    warned = _leave_unpriced_out(session.document) if choices.given else ""
    apply_stored_product_links(session.document)
    hydrate_legacy_bank(session.document)
    products = session.document.metadata["products"]
    singles, lost = chosen_products(products, choices.singles)
    leads, missed = chosen_products(products, choices.leads)
    if choices.auto_singles:
        singles = suggest_highlights(products)
    campaign = str(params.get("campaign_id") or "")
    command = {"name": "apply_reference_promotion", "campaign_id": "" if campaign == "auto" else campaign, "city": str(params.get("city") or ""),
               "date": str(params.get("date") or ""), "model": str(params.get("model") or "original"), "auto_highlight": True,
               "by_section": campaign == "auto" or bool(params.get("sections"))}
    if choices.given:  # quem pediu decide: nada vira página individual sozinho
        command |= {"auto_highlight": False, "individual_ids": singles, "by_category": choices.by_category}
    if styles:
        command |= {"campaign_id": "", "by_section": True, "sections": styles}
    if unknown:
        warned += f"{unknown} enunciado(s) foram com o encarte que o PC escolheu. "
    result = router.dispatch(command)
    if not result.ok:
        raise ValueError(result.message or "Não consegui montar o encarte com esta planilha.")
    document = session.document
    if choices.given:
        from .page_lead import lead_every_page
        left = put_in_front(session, [item for item in leads if item not in singles], across=not choices.by_category)
        lead_every_page(session)
        photo_in_front(session, set(leads))
        beside = [page for page in document.pages for slot in page.slots.values() if slot.product_id in set(singles) and sum(bool(item.product_id) for item in page.slots.values()) > 1]
        if beside:
            warned += "Este encarte não tem página individual: os escolhidos abrem o encarte. "
        if left and not any(page.metadata.get("lead_product") for page in document.pages):
            warned += "Este encarte não tem lugar de destaque. "
        elif left:
            names = [str(p.get("original_name") or p.get("name") or "") for p in products if str(p.get("id") or p.get("product_id")) in left]
            warned += f"Não coube como destaque: {_few(names)}. "
        if lost + missed:
            warned += f"{lost + missed} escolhido(s) não achei na planilha. "
    made = [page for page in document.pages if any(slot.product_id for slot in page.slots.values())]
    if not made:
        raise ValueError("Nenhum produto da planilha entrou no encarte.")
    document.pages = made  # a página em branco que todo projeto novo tem não vai junto
    document.active_page_id = made[0].id
    apply_stored_product_links(document)
    hydrate_legacy_bank(document)
    missing = missing_price_products(document)
    if missing:
        raise ValueError("Sem preço na planilha: " + ", ".join(missing[:5]) + (f" e mais {len(missing) - 5}" if len(missing) > 5 else "") + ". Corrija e mande de novo.")
    bare = [slot for page in document.pages for slot in page.slots.values() if slot.product_id
            and ((image := page.node(str(slot.node_by_role.get("image") or ""))) is None or not image.visible or not has_photo(image))]
    no_photo = [str(item.get("original_name") or item.get("name") or "") for item in map(slot_product, bare)]
    note = f"{len(no_photo)} produto{'s' if len(no_photo) != 1 else ''} sem foto: {_few(no_photo)}" if no_photo else ""
    if choices.wants_missing and bare:
        document.metadata["phone_missing"] = missing_tail([slot_product(slot) for slot in bare])
    return document, f"{warned}{note}".strip()


def _few(names: list[str]) -> str:
    return ", ".join(name[:40] for name in names[:3]) + (f" e mais {len(names) - 3}" if len(names) > 3 else "")


def _leave_unpriced_out(document) -> str:
    """Promoção em branco sairia com o preço de VENDA, e ninguém confere antes: estes ficam de fora, e a resposta diz quais."""
    products = [p for p in document.metadata.get("products") or [] if isinstance(p, dict)]
    blank = [p for p in products if (p.get("metadata") or {}).get("promo_missing") and not str(p.get("app_price") or "").strip()]  # só Clube também é preço
    if not blank:
        return ""
    if len(blank) == len(products):
        raise ValueError("A coluna PROMOÇÃO está vazia nesta planilha. Espere a planilha com os preços.")
    document.metadata["products"] = [p for p in products if p not in blank]
    return f"Fora do encarte, sem preço de promoção: {_few([str(p.get('original_name') or p.get('name') or '') for p in blank])}. "


def make_flyer(job: dict[str, Any], sheet: Path) -> dict[str, Any]:
    from srstudio.mobile.flyer_share import share_document

    from .package import save_package
    document, note = build_flyer(sheet, dict(job.get("params") or {}))
    title = " ".join(str(job.get("title") or "Encarte").split())[:100]
    folder = projects_folder()
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\- ]+", " ", title).strip() or "Encarte"
    tail = str(document.metadata.pop("phone_missing", ""))
    project = save_package(document, folder / f"{safe} {datetime.now():%d-%m %Hh%M}.srscene")
    _title, pages, flyer_id = share_document(document, title=title, author=str(job.get("username") or ""), author_name=str(job.get("display_name") or ""),
                                             approved=bool(job.get("approved")), with_id=True)
    words = f"{pages} página{'s' if pages != 1 else ''}." + (f" {note.rstrip(' .')}." if note else "")
    return {"ok": True, "flyer_id": flyer_id, "message": words[:300 - len(tail)].rstrip() + tail, "project": str(project)}


def table_and_shadow(pixels, mask):
    """O que a seleção pegou da mesa: mesma cor do fundo, só mais escuro (a sombra) ou igual. Devolve a seleção sem isso, ou None."""
    from statistics import median

    from PIL import Image, ImageDraw, ImageFilter
    small = pixels.convert("RGB")
    small.thumbnail((360, 360))
    width, height = small.size
    rgb = pixel_list(small)
    chosen = pixel_list(mask.resize(small.size))
    border = max(2, round(min(width, height) * .04))
    edge = [rgb[y * width + x] for y in range(height) for x in range(width) if x < border or y < border or x >= width - border or y >= height - border]
    back = [median(color[k] for color in edge) for k in range(3)]
    back_sum = sum(back) or 1
    back_tone = [value / back_sum for value in back]
    keep = bytearray(len(rgb))
    for index, (color, inside) in enumerate(zip(rgb, chosen, strict=True)):
        if inside < 128:
            continue
        total = sum(color) or 1
        tone = abs(color[0] / total - back_tone[0]) + abs(color[1] / total - back_tone[1]) + abs(color[2] / total - back_tone[2])
        # A sombra tem a cor da mesa com menos luz; o produto tem outra cor ou outro brilho.
        keep[index] = 0 if tone < .045 and .2 < total / back_sum < 1.12 else 255
    before = sum(1 for value in chosen if value >= 128)
    left = sum(1 for value in keep if value)
    if not before or left == before or left < before * .12:
        return None
    clean = Image.frombytes("L", small.size, bytes(keep)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))
    # Furos no meio do produto (rótulo da cor da mesa) voltam: só sai o que encosta no fundo.
    framed = Image.new("L", (width + 2, height + 2))
    framed.paste(clean, (1, 1))
    ImageDraw.floodfill(framed, (0, 0), 128, thresh=0)
    clean = framed.crop((1, 1, width + 1, height + 1)).point(lambda v: 0 if v == 128 else 255)
    return Image.composite(mask, Image.new("L", mask.size), clean.resize(mask.size, Image.BILINEAR).point(lambda v: 255 if v > 100 else 0))


def cut_out(photo: Path, folder: Path) -> tuple[Path, str]:
    """Tira o fundo da foto do celular e acerta a luz. Se não der para separar o produto, a foto entra inteira."""
    from . import photo_engine
    from .photo_desk import PhotoDesk
    desk = PhotoDesk(photo)
    said = "Foto pronta, sem o fundo."
    try:
        desk.select_subject()
        mask = desk.state.selection
        # O reconhecimento novo já separa a mesa e a sombra; esta limpeza é para quando ele não está instalado.
        trimmed = table_and_shadow(desk.state.pixels, mask) if mask is not None and not desk.recognized else None
        if trimmed is not None:
            desk._select(trimmed, "nova", "Tirar a mesa e a sombra")
            mask = trimmed
        share = sum(mask.resize((64, 64)).tobytes()) / 255 / 4096
        if not .03 < share < .93:
            raise ValueError
        desk.keep()
        box = desk.state.pixels.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
        room = round(max(desk.size) * .01)
        desk.crop(max(0, box[0] - room), max(0, box[1] - room), min(desk.size[0], box[2] + room), min(desk.size[1], box[3] + room))
    except (ValueError, photo_engine.EngineMissing):
        desk = PhotoDesk(photo)
        said = "Não consegui separar o fundo: a foto entrou inteira. Dá para recortar em Editar foto."
    desk.preset("auto")
    return desk.save(folder), said


def keep_photo(job: dict[str, Any], photo: Path) -> dict[str, Any]:
    from .photo_desk import edited_folder
    from .studio_gallery import choose_photo
    params = dict(job.get("params") or {})
    name, code = " ".join(str(params.get("name") or "").split()), str(params.get("code") or "").strip()
    if not name:
        raise ValueError("A foto veio sem o nome do produto.")
    if params.get("white", True):
        made, said = cut_out(photo, edited_folder())
    else:
        from .photo_desk import PhotoDesk
        made, said = PhotoDesk(photo).save(edited_folder()), "Foto guardada."
    choose_photo(name, made, product_id=code)
    return {"ok": True, "message": f"{said} Vale para {name} nos próximos encartes.", "photo": str(made)}


def run(request: dict[str, Any]) -> dict[str, Any]:
    job, file = dict(request.get("job") or {}), Path(str(request.get("file") or ""))
    if not file.is_file():
        raise ValueError("O arquivo do pedido não chegou.")
    if job.get("kind") == "flyer":
        return make_flyer(job, file)
    if job.get("kind") == "photo":
        return keep_photo(job, file)
    if job.get("kind") == "cutout":  # o programa principal não tem o recorte: ele pede ao Estúdio
        from .product_cutout import imported_photo
        made = imported_photo(file)
        return {"ok": True, "message": made.note, "photo": str(made.path), "cut": made.done}
    raise ValueError("Este PC não conhece este tipo de pedido. Atualize o SR Studio.")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        return 2
    source, target = Path(argv[0]), Path(argv[1])
    try:
        request = json.loads(source.read_text(encoding="utf-8"))
        if request.get("job", {}).get("kind") == "flyer":
            from PySide6.QtGui import QGuiApplication
            _app = QGuiApplication.instance() or QGuiApplication(["sr-mobile-job"])
        answer = run(request)
    except ValueError as exc:
        answer = {"ok": False, "message": str(exc)[:300]}
    except Exception as exc:  # noqa: BLE001 - quem pediu precisa saber que não deu; o detalhe fica no diagnóstico do PC
        import traceback
        answer = {"ok": False, "message": f"O PC não conseguiu terminar ({type(exc).__name__}).", "detail": traceback.format_exc()[-4000:]}
    partial = target.with_suffix(".parte")
    partial.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, target)
    return 0 if answer["ok"] else 1


__all__ = ["build_flyer", "cut_out", "keep_photo", "main", "make_flyer", "options", "projects_folder", "run"]
