"""Encarte para a TV da loja: telas deitadas, letra grande e apresentação que roda sozinha.

Cada tela mostra a arte da página com um produto em destaque e até quatro cartões
ao lado. Sai em JPG de 1920 x 1080, que qualquer TV abre pelo pen drive, mais um
arquivo para deixar passando em tela cheia no navegador.
"""
from __future__ import annotations

import html
import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import reference_flyers as ref
from .export_center import clean_name, flyer_title, new_folder
from .grid_flyers import discount
from .layout_swap import _colors, _filled, _rebuild, _remembered, _restore, layout_options
from .model import GraphicsDocument, GraphicsPage
from .operations import GraphicsSession
from .page_lead import lead_slots

WIDTH, HEIGHT = 1920, 1080
ART_W = 864  # a página inteira, na altura da tela
PER_SCREEN = 5
SECONDS = 9
PLAYER = "Abrir na TV.html"
# Painel dos cartões, dentro da tela.
PANEL = (ART_W + 22, 30, WIDTH - 30, HEIGHT - 78)
_ROWS = {1: (1,), 2: (1, 1), 3: (2, 1), 4: (2, 2)}


def split_screens(count: int) -> list[int]:
    """Telas parecidas entre si: 6 produtos viram 3 e 3, e não 5 e 1."""
    if count <= 0:
        return []
    screens = -(-count // PER_SCREEN)
    return [count // screens + (i < count % screens) for i in range(screens)]


def plan_page(page: GraphicsPage) -> list[list[dict[str, Any]]]:
    """Produtos de cada tela, o destaque primeiro. Quem já é destaque da página abre a primeira."""
    leads = {slot.id for slot in lead_slots(page)}
    rows = [(slot.id in leads, _remembered(page, slot)) for slot in _filled(page)]
    sizes = split_screens(len(rows))
    order = sorted(range(len(rows)), key=lambda i: (not rows[i][0], -discount(rows[i][1]["product"]), i))
    heroes = order[: len(sizes)]
    rest = [i for i in range(len(rows)) if i not in heroes]
    screens = []
    for hero, size in zip(heroes, sizes, strict=True):
        screens.append([rows[i][1] for i in (hero, *rest[: size - 1])])
        rest = rest[size - 1:]
    return screens


def _cards(count: int) -> list[tuple[float, float, float]]:
    """(x, y, lado) de cada cartão dentro do painel."""
    left, top, right, bottom = PANEL
    width, height, gap = right - left - 60, bottom - top - 56, 26
    rows = _ROWS[count]
    k = min((width - gap * (max(rows) - 1)) / max(rows) / 414, (height - gap * (len(rows) - 1)) / len(rows) / 318, 1.9)
    w, h = 414 * k, 318 * k
    down = (height - h * len(rows)) / (len(rows) + 1)
    cells = []
    for line, amount in enumerate(rows):
        across = (width - w * amount) / (amount + 1)
        cells += [(30 + across + i * (w + across), 28 + down + line * (h + down), 310 * k) for i in range(amount)]
    return cells


def _screen_document(document: GraphicsDocument, page_id: str, items: list[dict[str, Any]]) -> GraphicsDocument:
    """Página 0: a arte com o destaque. Página 1: os cartões, sem fundo."""
    raw = {**document.to_dict(), "active_page_id": page_id}
    raw["pages"] = [page for page in raw["pages"] if page["id"] == page_id]
    raw["metadata"] = {key: value for key, value in raw["metadata"].items() if key not in ("products", "pending_products")}
    session = GraphicsSession(GraphicsDocument.from_dict(raw))
    page = session.page
    color = _colors(page)[0]
    single = layout_options(page, 1)["layouts"]
    if not single:
        raise ValueError("Esta página não tem layout para a TV.")
    _rebuild(session, page_id, [{**items[0], "locked": False}], single[0]["id"])
    left, top, right, bottom = PANEL
    side = GraphicsPage(name="Cartões", width=right - left, height=bottom - top, background="#FFFFFF")
    session.document.pages.append(side)
    session.document.active_page_id = side.id
    if len(items) > 1:
        for (x, y, size), item in zip(_cards(len(items) - 1), items[1:], strict=True):
            _restore(session, ref.create_card(session, x, y, size, color), {**item, "locked": False})
    session.document.active_page_id = page_id
    return session.document


def _compose(art, cards, color: str, target: Path, *, footer: bool = True) -> None:
    """Junta a arte e o painel sobre o fundo da própria campanha, desfocado."""
    from PIL import Image, ImageDraw, ImageFilter
    from PIL.ImageColor import getrgb
    wide = art.resize((WIDTH, round(art.height * WIDTH / art.width)), Image.Resampling.BILINEAR)
    start = round(wide.height * .42)
    small = wide.crop((0, start, WIDTH, start + HEIGHT)).resize((WIDTH // 4, HEIGHT // 4), Image.Resampling.BILINEAR)
    screen = small.filter(ImageFilter.GaussianBlur(14)).resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(screen)
    if footer:  # continua a faixa de baixo da arte
        draw.rectangle((0, HEIGHT - 48, WIDTH, HEIGHT), fill=getrgb(color))
    if cards is None:
        screen.paste(art, ((WIDTH - ART_W) // 2, 0))
    else:
        screen.paste(art, (0, 0))
        left, top, right, bottom = PANEL
        scale = 4
        mask = Image.new("L", ((right - left) * scale, (bottom - top) * scale), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=44 * scale, fill=255)
        mask = mask.resize((right - left, bottom - top), Image.Resampling.LANCZOS)
        shade = Image.new("L", (WIDTH, HEIGHT), 0)
        shade.paste(mask.point(lambda v: v * 90 // 255), (left, top + 10))
        screen.paste((0, 0, 0), (0, 0), shade.filter(ImageFilter.GaussianBlur(16)))
        screen.paste(cards, (left, top), mask)
    screen.save(target, "JPEG", quality=94, subsampling=0)


def _render(document: GraphicsDocument, index: int, width: int, folder: Path):
    """Desenha com o dobro do tamanho e reduz: letra e preço ficam nítidos na TV."""
    from PIL import Image

    from .export_output import export_png
    path = folder / f"parte-{index}.png"
    export_png(document, path, page_index=index, target_width=width * 2, overwrite=True)
    with Image.open(path) as opened:
        image = opened.convert("RGB")
    return image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)


def _player(title: str, files: list[str]) -> str:
    return f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
html,body{{margin:0;height:100%;background:#000;overflow:hidden}}
img{{position:fixed;inset:0;width:100%;height:100%;object-fit:contain;opacity:0;transition:opacity .9s}}
img.on{{opacity:1}}
#dica{{position:fixed;left:50%;bottom:6vh;transform:translateX(-50%);background:#000c;color:#fff;font:600 2.4vh sans-serif;
padding:1.6vh 3vh;border-radius:2vh;transition:opacity .6s}}
body.cheia{{cursor:none}} body.cheia #dica{{opacity:0}}
</style>
<div id="dica">Clique para abrir em tela cheia. Setas trocam a tela, espaço pausa.</div>
<script>
const telas={json.dumps(files, ensure_ascii=False)}, tempo={SECONDS * 1000};
const imagens=telas.map(nome=>{{const i=new Image();i.src=encodeURIComponent(nome);i.alt="";document.body.prepend(i);return i}});
let atual=-1, parado=false, relogio=0;
function mostrar(passo){{imagens[atual]?.classList.remove("on");atual=(atual+passo+telas.length)%telas.length;
 imagens[atual].classList.add("on");clearTimeout(relogio);if(!parado)relogio=setTimeout(()=>mostrar(1),tempo)}}
async function cheia(){{document.body.classList.add("cheia");try{{await document.documentElement.requestFullscreen()}}catch(e){{}}
 try{{await navigator.wakeLock.request("screen")}}catch(e){{}}}}
addEventListener("click",cheia);
addEventListener("fullscreenchange",()=>document.body.classList.toggle("cheia",!!document.fullscreenElement));
addEventListener("keydown",e=>{{if(e.key==="ArrowRight")mostrar(1);if(e.key==="ArrowLeft")mostrar(-1);
 if(e.key===" "){{parado=!parado;mostrar(0)}}if(e.key==="Enter")cheia()}});
mostrar(1);
</script></html>
"""


def export_tv(document: GraphicsDocument, parent: Path, *, progress: Callable[[int, int, str], None] | None = None) -> tuple[Path, int]:
    """Grava as telas e o apresentador em uma pasta nova. Falhou no meio: não deixa pasta pela metade."""
    from PIL import Image
    screens: list[tuple[GraphicsPage, list[dict[str, Any]]]] = []
    for page in document.pages:
        planned = plan_page(page)
        screens += [(page, items) for items in planned] if planned else [(page, [])]
    folder = new_folder(Path(parent), clean_name(f"{flyer_title(document)} TV"))
    files: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="sr-tv-") as temporary:
            work = Path(temporary)
            for number, (page, items) in enumerate(screens, 1):
                name = f"{number:02d} {clean_name(str(page.name or '').replace('·', ' '))}.jpg"
                if progress is not None:
                    progress(number, len(screens), name)
                if items and all(ref.is_reference_slot(slot) for slot in _filled(page)):
                    screen = _screen_document(document, page.id, items)
                    art = _render(screen, 0, ART_W, work)
                    cards = _render(screen, 1, PANEL[2] - PANEL[0], work) if len(items) > 1 else None
                else:
                    index = document.pages.index(page)
                    art, cards = _render(document, index, ART_W, work), None
                if art.height != HEIGHT:  # página de outro formato: cabe inteira na altura da tela
                    art.thumbnail((ART_W, HEIGHT), Image.Resampling.LANCZOS)
                    board = Image.new("RGB", (ART_W, HEIGHT), str(page.background or "#FFFFFF"))
                    board.paste(art, ((ART_W - art.width) // 2, (HEIGHT - art.height) // 2))
                    art = board
                _compose(art, cards, _colors(page)[0], folder / name,
                         footer=str(page.metadata.get("campaign_id") or "") in ref.CAMPAIGN_STYLE)
                files.append(name)
        (folder / PLAYER).write_text(_player(folder.name, files), encoding="utf-8")
    except BaseException:
        for path in folder.iterdir():
            path.unlink(missing_ok=True)
        folder.rmdir()
        raise
    return folder, len(files)
