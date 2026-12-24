"""Reconhece o produto numa foto e tira o fundo, sem internet e sem janela.

Dois modelos olham a foto (``tools/fetch_cutout_model.py``). O da borda contorna muito bem, mas num pacote com um bebê
estampado pode achar que o produto é o bebê; o da forma entende a embalagem inteira, com contorno grosseiro. Juntos, um
corrige o outro. Aqui ficam também as decisões em volta: o que nem precisa ser recortado, quando a imagem não é a foto de
um produto e o acabamento. A foto original nunca é alterada.
"""
from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from threading import Lock, Timer
from typing import Any

LARGEST = 2000
VERSION = "1"  # muda quando o resultado muda: fotos já recortadas são refeitas na próxima importação

ALREADY = "A foto já veio sem fundo."
NOTHING = "A imagem entrou inteira: não encontrei um produto separado do fundo."
CHOSEN = "Esta foto fica com o fundo, como você pediu."

_LOCK = Lock()
_SESSIONS: dict[str, Any] = {}
_IDLE = 30.0  # segundos sem foto até devolver a memória
_NAP: Timer | None = None


@dataclass(frozen=True, slots=True)
class Cut:
    path: Path  # a foto para usar: a recortada, ou a própria original
    original: Path
    done: bool
    note: str = ""


# ---- Os modelos -------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Model:
    file: str
    side: int  # tamanho em que ele enxerga a foto
    mean: tuple[float, float, float]
    spread: tuple[float, float, float]


EDGE = Model("recorte-borda.onnx", 1024, (.5, .5, .5), (1.0, 1.0, 1.0))
SHAPE = Model("recorte-forma.onnx", 320, (.485, .456, .406), (.229, .224, .225))


def model_folder() -> Path:
    chosen = os.environ.get("SR_STUDIO_RECORTE")
    return Path(chosen) if chosen else Path(__file__).with_name("native")


def available() -> bool:
    return all((model_folder() / model.file).is_file() for model in (EDGE, SHAPE)) and find_spec("onnxruntime") is not None


def release() -> None:
    """Devolve a memória dos modelos quando a fila acaba. Abrir de novo leva perto de um segundo."""
    with _LOCK:
        _SESSIONS.clear()


def _nap() -> None:
    """Meio GB não pode ficar preso depois de "Selecionar o produto" ou de trocar uma foto só: quem usa não precisa lembrar de soltar."""
    global _NAP
    if _NAP is not None:
        _NAP.cancel()
    _NAP = Timer(_IDLE, release)
    _NAP.daemon = True
    _NAP.start()


def _infer(model: Model, values):
    with _LOCK:  # uma foto por vez: duas juntas só disputariam o processador
        _nap()
        session = _SESSIONS.get(model.file)
        if session is None:
            import onnxruntime
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = max(1, min(6, (os.cpu_count() or 2) - 1))  # sobra um núcleo para a tela
            options.enable_cpu_mem_arena = False
            options.log_severity_level = 3
            session = _SESSIONS[model.file] = onnxruntime.InferenceSession(str(model_folder() / model.file), options, providers=["CPUExecutionProvider"])
        return session.run([session.get_outputs()[0].name], {session.get_inputs()[0].name: values})[0]


def _look(model: Model, image, frame: float):
    """Uma olhada na foto, com folga em volta: sem ela o produto que quase toca a borda se perde. Devolve uma máscara (L)."""
    import numpy as np
    from PIL import Image
    width, height = image.size
    scale = model.side / (max(width, height) * (1 + 2 * frame))
    small = image.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)
    room = round(max(small.size) * frame)
    framed = Image.fromarray(np.pad(np.asarray(small), ((room, room), (room, room), (0, 0)), mode="edge"))
    values = np.asarray(framed.resize((model.side, model.side), Image.Resampling.BICUBIC), np.float32)
    values = (values / max(float(values.max()), 1.0) - np.float32(model.mean)) / np.float32(model.spread)
    found = np.asarray(_infer(model, values.transpose(2, 0, 1)[None].astype(np.float32)))[0, 0]
    low, high = float(found.min()), float(found.max())
    if high - low < 1e-3:
        return Image.new("L", image.size)
    mask = Image.fromarray(((found - low) / (high - low) * 255).astype(np.uint8)).resize(framed.size, Image.Resampling.BICUBIC)
    return mask.crop((room, room, room + small.width, room + small.height)).resize(image.size, Image.Resampling.BICUBIC)


def _plain_color(image):
    """A cor do fundo, se ele for liso."""
    import numpy as np
    pixels = np.asarray(image, np.float32)
    border = np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])
    color = np.median(border, axis=0)
    return color if float((np.abs(border - color).max(axis=1) < 9).mean()) >= .9 else None


def locate(image):
    """Onde está o produto: uma máscara (L) do tamanho da foto (RGB)."""
    from PIL import Image, ImageChops, ImageFilter
    small = image.copy()
    small.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    shape = ImageChops.lighter(_look(SHAPE, small, .1), _look(SHAPE, small, .2))
    # Só o miolo da forma: o contorno grosseiro dela não pode sobrar em volta do produto.
    core = shape.filter(ImageFilter.MinFilter(2 * max(1, round(max(small.size) / 90)) + 1))
    found = ImageChops.lighter(_look(EDGE, small, .2), core)
    plain = _plain_color(small)
    if plain is not None and float(plain.min()) > 205:
        # Fundo claro: outra olhada com o claro escurecido, em que bandeja e embalagem brancas aparecem.
        strong = small.point(lambda value: max(0, round(255 - (255 - value) * 255 / 105)))
        found = ImageChops.lighter(found, _look(EDGE, strong, .2))
    if plain is not None:
        found = _settle(small, found, plain)
    return found.resize(image.size, Image.Resampling.BICUBIC) if found.size != image.size else found


def _settle(image, mask, plain):
    """Em fundo liso, a dúvida que sobrou se resolve pela cor: o que é diferente do fundo é produto. Sem isto ele sairia meio
    transparente. A sombra não entra, porque dela os modelos não duvidam."""
    import numpy as np
    from PIL import Image, ImageFilter
    pixels = np.asarray(image.filter(ImageFilter.GaussianBlur(1)), np.float32)
    found = np.asarray(mask, np.float32)
    apart = np.clip((np.abs(pixels - plain).max(axis=2) - 5) / 9, 0, 1) * 255
    return Image.fromarray(np.maximum(found, apart * np.clip((found - 24) / 26, 0, 1)).astype(np.uint8))


# ---- As decisões ------------------------------------------------------------------------------------
def already_cut(image) -> bool:
    if "A" not in image.getbands() and "transparency" not in image.info:
        return False
    return sum(image.convert("RGBA").getchannel("A").histogram()[:20]) > .005 * image.width * image.height


def is_product(mask) -> bool:
    """Uma foto de produto tem um objeto claro com fundo em volta. Arte, cenário e logotipo de página inteira não têm."""
    from PIL import Image
    small = mask.resize((200, 200), Image.Resampling.BOX)
    counts = small.histogram()
    total = 200 * 200
    solid, unsure = sum(counts[128:]) / total, sum(counts[40:216]) / total
    return .015 < solid < .965 and unsure < max(.03, .30 * solid)


def _fit(image, mask):
    """Encaixa a borda no desenho da foto."""
    from . import photo_engine
    return photo_engine.refine(image.convert("RGBA"), mask, radius=max(1.5, max(image.size) / 500)) if photo_engine.available() else mask


def _soften(mask):
    """A névoa dos modelos some e o miolo fica inteiro."""
    return mask.point(lambda value: max(0, min(255, round((value - 38) * 255 / 184))))


def _finish(image, mask):
    """A foto recortada. Tira da borda a cor do fundo antigo, que viraria um contorno claro."""
    import numpy as np
    from PIL import Image, ImageFilter
    alpha = np.asarray(_soften(_fit(image, mask)), np.float32) / 255
    pixels = np.asarray(image.convert("RGB"), np.float32)
    # O ponto mais de fora do miolo ainda carrega um pouco do fundo: conta como borda.
    inside = np.asarray(Image.fromarray((alpha > .96).astype(np.uint8) * 255).filter(ImageFilter.MinFilter(3))) > 0
    radius = max(1.5, max(image.size) / 450)

    def spread(plane):
        blurred = Image.fromarray(plane.astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
        return np.asarray(blurred, np.float32)
    weight = spread(inside * 255.0) / 255
    edge = (alpha > 0) & ~inside & (weight > .06)
    if edge.any():
        pixels = pixels.copy()
        for channel in range(3):
            pixels[..., channel][edge] = spread(pixels[..., channel] * inside)[edge] / weight[edge]
    result = np.dstack([pixels, alpha * 255])
    result[alpha <= 0] = 0  # o fundo escondido ainda pesaria no arquivo
    return Image.fromarray(np.clip(result + .5, 0, 255).astype(np.uint8))


def product_mask(image):
    """O produto de uma foto aberta na mesa de edição, ou None se não houver um (ou se o reconhecimento não veio nesta instalação)."""
    if not available():
        return None
    image = image.convert("RGB")
    mask = locate(image)
    if not is_product(mask):
        return None
    return _soften(_fit(image, mask))


def probe() -> bool:
    """Um pote vermelho numa mesa de madeira: o pacote só sai se o produto for encontrado."""
    from PIL import Image, ImageDraw, ImageFilter
    if not available():
        return False
    image = Image.effect_noise((420, 420), 40).convert("RGB").filter(ImageFilter.GaussianBlur(2))
    image = Image.blend(image, Image.new("RGB", image.size, (150, 105, 60)), .75)
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((140, 90, 280, 340), 26, fill=(200, 28, 34))
    pen.rounded_rectangle((155, 60, 265, 100), 10, fill=(245, 245, 240))
    pen.rectangle((150, 170, 270, 260), fill=(250, 235, 200))
    mask = locate(image)
    return is_product(mask) and mask.getpixel((210, 215)) > 200 and mask.getpixel((30, 380)) < 40


# ---- As fotos ------------------------------------------------------------------------------------------
def cut_folder() -> Path:
    """Junto dos dados do programa, e não no cache: limpeza de disco não pode apagar foto de encarte."""
    return Path(os.environ.get("APPDATA") or Path.home() / ".srstudio5") / "SRStudio" / "fotos-sem-fundo"


def wanted() -> bool:
    from srstudio.settings.store import SettingsStore
    return bool(SettingsStore().load().auto_cutout)


def _digest(path: Path) -> str:
    value = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()[:24]


def _shelve(cut: Path, original: Path, digest: str, folder: Path) -> Path:
    """Guarda a foto como veio (a colada fica só na pasta temporária) e anota de qual recorte ela é."""
    kept = folder / f"{digest}-original{original.suffix.lower()}"
    if not kept.is_file():
        partial = kept.with_suffix(".parte")
        shutil.copyfile(original, partial)
        partial.replace(kept)
    (folder / f"{_digest(cut)}.origem").write_text(kept.name, encoding="utf-8")
    return kept


@lru_cache(maxsize=512)
def _origin(path: str, _modified: int, _size: int, folder: str) -> str:
    note = Path(folder) / f"{_digest(Path(path))}.origem"
    try:
        kept = Path(folder) / Path(note.read_text(encoding="utf-8").strip()).name
    except OSError:
        return ""
    return str(kept) if kept.is_file() else ""


def original_of(photo: str | Path, folder: Path | None = None) -> Path | None:
    """A foto com o fundo, se ``photo`` saiu daqui. Vale também para a cópia que foi para a biblioteca."""
    path = Path(str(photo))
    try:
        stat = path.stat()
        found = _origin(str(path), stat.st_mtime_ns, stat.st_size, str(folder or cut_folder())) if path.suffix.lower() == ".png" else ""
    except OSError:
        return None
    return Path(found) if found else None


def keep_background(source: str | Path, folder: Path | None = None) -> None:
    """A pessoa devolveu o fundo: esta foto não é mais recortada sozinha."""
    folder = folder or cut_folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{_digest(Path(source))}.com-fundo").touch()


def cut_photo(source: str | Path, *, trim: bool = False, force: bool = False, folder: Path | None = None) -> Cut:
    """Tira o fundo. Sem certeza de que é a foto de um produto, devolve a original.

    ``trim``: tira também a sobra em volta (fotos que vão para a biblioteca).
    ``force``: a pessoa pediu para esta foto; só não recorta se não houver o que tirar.
    """
    from PIL import Image, ImageOps

    from .image_replace import normalize_local_image_source
    path = normalize_local_image_source(str(source))
    folder = folder or cut_folder()
    with Image.open(path) as opened:
        if already_cut(opened):
            return Cut(path, path, False, ALREADY)
        if min(opened.size) < 24:
            return Cut(path, path, False, NOTHING)
        digest = _digest(path)
        kept, refused = folder / f"{digest}.com-fundo", folder / f"{digest}.inteira{VERSION}"
        if kept.is_file():
            if not force:
                return Cut(path, path, False, CHOSEN)
            kept.unlink(missing_ok=True)
        name = re.sub(r"[^\w-]+", "-", path.stem)[:40].strip("-") or "foto"
        ending, short = f"-sf{VERSION}-{digest}.png", f"-sf{VERSION}r-{digest}.png"
        ready = next(iter(folder.glob(f"*{short if trim else ending}")), None) if folder.is_dir() else None
        if ready is not None:
            return Cut(ready, _shelve(ready, path, digest, folder), True)
        whole = next(iter(folder.glob(f"*{ending}")), None) if folder.is_dir() else None
        if whole is None and refused.is_file() and not force:
            return Cut(path, path, False, NOTHING)
        image = ImageOps.exif_transpose(opened).convert("RGB") if whole is None else None
    folder.mkdir(parents=True, exist_ok=True)
    if whole is None:
        if max(image.size) > LARGEST:
            image.thumbnail((LARGEST, LARGEST), Image.Resampling.LANCZOS)
        mask = locate(image)
        made = _finish(image, mask) if force or is_product(mask) else None
        if made is None or not made.getchannel("A").getextrema()[1] > 200 or made.getchannel("A").getextrema()[0] > 12:
            if not force:
                refused.touch()
            return Cut(path, path, False, NOTHING)
        if not trim:  # para a biblioteca basta a aparada: guardar as duas dobraria o espaço
            whole = _save(made, folder / (name + ending))
    if not trim:
        return Cut(whole, _shelve(whole, path, digest, folder), True)
    if whole is not None:
        with Image.open(whole) as opened:
            made = opened.convert("RGBA")
    box = made.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
    room = max(2, round(max(made.size) * .01))
    made = made.crop((max(0, box[0] - room), max(0, box[1] - room), min(made.width, box[2] + room), min(made.height, box[3] + room)))
    target = _save(made, folder / (name + short))
    return Cut(target, _shelve(target, path, digest, folder), True)


def _save(image, target: Path) -> Path:
    partial = target.with_suffix(".parte.png")
    try:
        image.save(partial, format="PNG", compress_level=4)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def imported_photo(source: str | Path, *, trim: bool = True) -> Cut:
    """O que toda importação chama. Nunca impede a foto de entrar: se algo falhar, ela entra como veio."""
    path = Path(str(source))
    try:
        if not wanted() or not available():
            return Cut(path, path, False)
        return cut_photo(source, trim=trim)
    except Exception as error:  # noqa: BLE001 - foto rara, memória cheia
        import logging
        logging.getLogger(__name__).warning("Recorte automático não terminou: %s: %s", type(error).__name__, error)
        return Cut(path, path, False, "Não consegui tirar o fundo desta foto; ela entrou inteira.")


__all__ = ["Cut", "already_cut", "available", "cut_folder", "cut_photo", "imported_photo", "is_product", "keep_background",
           "locate", "model_folder", "original_of", "probe", "product_mask", "release", "wanted"]
