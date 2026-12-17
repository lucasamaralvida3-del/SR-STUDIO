"""Encarte animado: os produtos entram um a um, o preço bate na tela e o selo pulsa.

O vídeo é montado com as próprias peças do encarte. Cada oferta vira duas figuras
(produto e preço) desenhadas pelo mesmo motor da exportação; aqui só se decide onde
cada uma está em cada instante. O último quadro de cada página é o encarte exato.
"""
from __future__ import annotations

import math
import os
import tempfile
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from queue import Queue
from threading import Thread
from typing import Any

from . import reference_flyers as ref
from .export_center import clean_name, flyer_title
from .layout_swap import _filled
from .model import GraphicsDocument, GraphicsPage, NodeKind, SmartSlot
from .page_lead import lead_slots

FPS = 30
# formato: (largura, altura)
FORMATS = {"status": (1080, 1920), "feed": (1080, 1350)}
INTRO, STAGGER, ENTER, SLAM = .55, .30, .42, .20
HOLD, PER_PRODUCT, LEAVE = 1.7, .34, .35
PULSE = .34
PRICE_ROLES = ("currency", "price_reais", "price_cents", "unit")


class VideoUnavailable(RuntimeError):
    """O codificador de vídeo não veio nesta instalação."""


@dataclass(slots=True)
class Sprite:
    image: Any  # PIL RGBA, já recortada
    x: float  # centro
    y: float
    start: float = 0.0
    kind: str = "photo"  # photo, price ou seal


@dataclass(slots=True)
class Scene:
    """Uma página pronta para animar. ``final`` não tem preços nem selo, que pulsam até o fim."""

    base: Any
    final: Any
    sprites: list[Sprite] = field(default_factory=list)

    @property
    def products(self) -> int:
        return sum(sprite.kind == "price" for sprite in self.sprites)

    @property
    def settled(self) -> float:
        """Quando o último preço termina de entrar."""
        return max((s.start + ENTER + SLAM for s in self.sprites if s.kind == "price"), default=INTRO)

    @property
    def duration(self) -> float:
        return self.settled + HOLD + PER_PRODUCT * self.products + LEAVE


# --------------------------------------------------------------------------
# Movimento
# --------------------------------------------------------------------------
def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def ease_out(t: float) -> float:
    return 1 - (1 - _clamp(t)) ** 3


def spring(t: float) -> float:
    """Passa um pouco do ponto e volta, como um objeto com peso."""
    t = _clamp(t)
    return 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2


def pose(sprite: Sprite, t: float, scene: Scene, order: int) -> tuple[float, float, float, float] | None:
    """(escala, opacidade, deslocamento x, deslocamento y) da peça no instante ``t``; None se ainda não apareceu."""
    if sprite.kind == "seal":
        if t < .12:
            return None
        entered = _clamp((t - .12) / .45)
        breathe = .018 * math.sin((t - .57) * 2 * math.pi / 1.5) if t > .57 else 0.0
        return .55 + .45 * spring(entered) + breathe, ease_out(entered * 1.6), 0.0, 0.0
    if t < sprite.start:
        return None
    if sprite.kind == "photo":
        done = (t - sprite.start) / ENTER
        return .72 + .28 * spring(done), ease_out(done * 1.8), 0.0, 70 * (1 - ease_out(done))
    hit = (t - sprite.start) / SLAM
    if hit < 1:
        return 1.9 - .9 * _clamp(hit) ** 2, _clamp(hit * 2.2), 0.0, 0.0
    recoil = (t - sprite.start - SLAM) / .16
    if recoil < 1:
        return 1 - .07 * math.sin(_clamp(recoil) * math.pi), 1.0, 0.0, 0.0
    # Depois de tudo no lugar, um preço de cada vez chama a atenção.
    beat = (t - scene.settled - .35 - order * PER_PRODUCT) / PULSE
    return 1 + (.14 * math.sin(beat * math.pi) if 0 < beat < 1 else 0.0), 1.0, 0.0, 0.0


def schedule(scene: Scene, order: list[int]) -> None:
    """Dá a vez de cada oferta. ``order``: posição de entrada de cada par (produto, preço)."""
    pairs = [s for s in scene.sprites if s.kind != "seal"]
    for place, index in enumerate(order):
        photo, price = pairs[index * 2], pairs[index * 2 + 1]
        photo.start = INTRO + place * STAGGER
        price.start = photo.start + ENTER * .72


def frames(scene: Scene, size: tuple[int, int], backdrop, origin: tuple[int, int]) -> Iterator[Any]:
    """Quadros RGB da página, do fundo vazio até a saída."""
    from PIL import Image
    moving = list(scene.sprites)
    canvas = backdrop.copy()
    canvas.paste(scene.base, origin)
    prices = [s for s in scene.sprites if s.kind == "price"]
    ranks = {id(s): i for i, s in enumerate(sorted(prices, key=lambda s: s.start))}
    settled = False
    total = round(scene.duration * FPS)
    black = Image.new("RGB", size, (0, 0, 0))
    for number in range(total):
        t = number / FPS
        if not settled:
            # Foto que terminou de entrar passa a fazer parte do fundo.
            for sprite in [s for s in moving if s.kind == "photo" and t >= s.start + ENTER]:
                _draw(canvas, sprite, (1.0, 1.0, 0.0, 0.0), origin)
                moving.remove(sprite)
            if t >= scene.settled + .2:
                canvas.paste(scene.final, origin)
                settled = True
        frame = canvas.copy()
        shake = 0
        for sprite in moving:
            placed = pose(sprite, t, scene, ranks.get(id(sprite), 0))
            if placed is not None:
                _draw(frame, sprite, placed, origin)
            if sprite.kind == "price" and 0 <= t - sprite.start - SLAM < .1:
                shake = 4 if number % 2 else -4
        if shake:
            frame = frame.transform(size, Image.Transform.AFFINE, (1, 0, 0, 0, 1, -shake), Image.Resampling.NEAREST)
        dark = max(1 - t / .25, (t - (scene.duration - LEAVE)) / LEAVE)
        if dark > 0:
            frame = Image.blend(frame, black, _clamp(dark))
        yield frame


def _draw(frame, sprite: Sprite, placed: tuple[float, float, float, float], origin: tuple[int, int]) -> None:
    from PIL import Image
    scale, opacity, dx, dy = placed
    if opacity <= .01:
        return
    image = sprite.image
    if abs(scale - 1) > .002:
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.Resampling.BILINEAR)
    mask = image.getchannel("A")
    if opacity < .99:
        mask = mask.point(lambda value: round(value * opacity))
    frame.paste(image.convert("RGB"), (round(origin[0] + sprite.x + dx - image.width / 2), round(origin[1] + sprite.y + dy - image.height / 2)), mask)


# --------------------------------------------------------------------------
# Peças do encarte
# --------------------------------------------------------------------------
def _price_nodes(page: GraphicsPage, slot: SmartSlot) -> set[str]:
    found = {str(slot.node_by_role.get(role) or "") for role in PRICE_ROLES}
    found |= {str(node) for node in (slot.metadata.get("reference_extra") or {}).values()}
    root = str(slot.metadata.get("root_node_id") or "")
    for node_id in page.descendants(root) if page.node(root) is not None else ():
        node = page.node(node_id)
        if node is not None and node.kind is NodeKind.RECT and "preço" in node.name.casefold():
            found.add(node_id)
    return {node for node in found if node and page.node(node) is not None}


def _tree(page: GraphicsPage, slot: SmartSlot) -> set[str]:
    root = str(slot.metadata.get("root_node_id") or "")
    return {root, *page.descendants(root)} if page.node(root) is not None else {str(n) for n in slot.node_by_role.values()}


def build_scene(document: GraphicsDocument, page: GraphicsPage, width: int, folder: Path) -> Scene:
    """Desenha cada peça separada, na resolução do vídeo."""
    from PIL import Image

    from .export_output import draw_page
    raw = {**document.to_dict(), "active_page_id": page.id, "metadata": {}}
    raw["pages"] = [item for item in raw["pages"] if item["id"] == page.id]
    copy = GraphicsDocument.from_dict(raw)
    page = copy.pages[0]
    shown = {node_id: node.visible for node_id, node in page.nodes.items()}
    slots = [slot for slot in _filled(page) if ref.is_reference_slot(slot)]
    trees = {slot.id: _tree(page, slot) for slot in slots}
    prices = {slot.id: _price_nodes(page, slot) for slot in slots}
    seals = {node_id for node_id, node in page.nodes.items() if node.metadata.get("campaign_art") == "seal" and shown[node_id]}
    all_prices = set().union(*prices.values()) if prices else set()
    all_slots = set().union(*trees.values()) if trees else set()

    def draw(keep: Callable[[str], bool], *, transparent: bool):
        for node_id, node in page.nodes.items():
            # Grupo não desenha nada, mas esconde os filhos: fica sempre como estava.
            node.visible = shown[node_id] and (node.kind is NodeKind.GROUP or keep(node_id))
        return draw_page(copy, 0, width, transparent=transparent)

    def sprite(keep: set[str], kind: str) -> Sprite | None:
        image = draw(lambda node_id: node_id in keep, transparent=True)
        box = image.getchannel("A").getbbox()
        if box is None:
            return None
        return Sprite(image.crop(box), (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, kind=kind)

    scene = Scene(draw(lambda node_id: node_id not in all_slots and node_id not in seals, transparent=False),
                  draw(lambda node_id: node_id not in all_prices and node_id not in seals, transparent=False))
    if seals and (found := sprite(seals, "seal")) is not None:
        scene.sprites.append(found)
    empty = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    for slot in slots:
        for nodes, kind in ((trees[slot.id] - prices[slot.id], "photo"), (prices[slot.id], "price")):
            scene.sprites.append(sprite(nodes, kind) or Sprite(empty, 0, 0, kind=kind))
    leads = {slot.id for slot in lead_slots(page)}
    # De cima para baixo, com o destaque por último: é o que fica na memória.
    boxes = [scene.sprites[len(scene.sprites) - 2 * len(slots) + 2 * i] for i in range(len(slots))]
    order = sorted(range(len(slots)), key=lambda i: (slots[i].id in leads, round(boxes[i].y / 120), boxes[i].x))
    schedule(scene, order)
    return scene


def _backdrop(art, size: tuple[int, int]):
    """Fundo da própria página, desfocado, para preencher o que sobra em cima e embaixo."""
    from PIL import Image, ImageEnhance, ImageFilter
    width, height = size
    # Só o meio da página: logo e selo desfocados viravam manchas coloridas em cima.
    art = art.crop((0, round(art.height * .42), art.width, round(art.height * .78)))
    scale = max(width / art.width, height / art.height)
    small = art.resize((max(1, round(art.width * scale / 4)), max(1, round(art.height * scale / 4))), Image.Resampling.BILINEAR)
    left, top = (small.width - width // 4) // 2, (small.height - height // 4) // 2
    small = small.crop((left, top, left + width // 4, top + height // 4)).filter(ImageFilter.GaussianBlur(16))
    return ImageEnhance.Brightness(small.resize(size, Image.Resampling.BICUBIC)).enhance(.72)


# --------------------------------------------------------------------------
# Gravação
# --------------------------------------------------------------------------
class Mp4Writer:
    """MP4 em H.264, o formato que WhatsApp, Instagram e TV abrem sem converter.

    Aceita o quadro com metade das linhas: cada uma sai duas vezes.
    """

    doubles_rows = True

    def __init__(self, path: Path, size: tuple[int, int], codec: str = "") -> None:
        """``codec``: gravador da placa de vídeo já aprovado por ``video_gpu``; vazio usa o processador."""
        try:
            import av
        except ImportError as exc:
            raise VideoUnavailable("Esta instalação não tem o gerador de vídeo. Atualize o SR Studio.") from exc
        self._av, self._count, self._size, self.pixels = av, 0, size, "nv12" if codec else "yuv420p"
        self._container = av.open(str(path), "w", format="mp4", options={"movflags": "+faststart"})
        if codec:
            from .video_gpu import CODECS
            self._stream = self._container.add_stream(codec, rate=FPS)
            self._stream.options = dict(CODECS[codec])
            self._stream.width, self._stream.height = size
            self._stream.pix_fmt = self.pixels
            return
        try:
            self._stream = self._container.add_stream("libx264", rate=FPS)
            self._stream.options = {"preset": "veryfast", "crf": "20", "profile": "high"}
        except Exception:
            self._stream = self._container.add_stream("h264", rate=FPS)
            self._stream.bit_rate = 8_000_000
        self._stream.width, self._stream.height = size
        self._stream.pix_fmt = "yuv420p"
        self._stream.thread_type = "FRAME"  # vários quadros ao mesmo tempo: usa todos os núcleos

    def prepare(self, image):
        """Converte as cores do quadro. Pode ser feito em várias linhas ao mesmo tempo, antes de ``write``."""
        frame = self._av.VideoFrame.from_image(image)
        if image.size == (self._size[0], self._size[1] // 2):
            return self._doubled(frame)
        return frame.reformat(format=self.pixels)

    def _doubled(self, frame):
        """Repete cada linha sem esticar a imagem: a cor, que no vídeo já tem metade das linhas, é copiada como está."""
        from PIL import Image
        width, height = self._size
        half = frame.reformat(format="nv16" if self.pixels == "nv12" else "yuv422p")
        made = self._av.VideoFrame(width, height, self.pixels)
        if any(a.line_size != b.line_size for a, b in zip(half.planes, made.planes, strict=True)):  # largura fora do comum: do jeito demorado
            return frame.reformat(width=width, height=height, format=self.pixels)
        light = half.planes[0]
        rows = Image.frombuffer("L", (light.line_size, height // 2), bytes(light)[:light.line_size * (height // 2)], "raw", "L", 0, 1)
        _fill(made.planes[0], rows.resize((light.line_size, height), Image.Resampling.NEAREST).tobytes())
        for old, new in zip(half.planes[1:], made.planes[1:], strict=True):
            _fill(new, bytes(old))
        return made

    def write(self, image) -> None:
        frame = image if isinstance(image, self._av.VideoFrame) else self.prepare(image)
        frame.pts, self._count = self._count, self._count + 1
        for packet in self._stream.encode(frame):
            self._container.mux(packet)

    def close(self) -> None:
        for packet in self._stream.encode():
            self._container.mux(packet)
        self._container.close()

    def abort(self) -> None:
        try:
            self._container.close()
        except Exception:  # noqa: BLE001 - já falhou; o arquivo incompleto será apagado
            pass


def _fill(plane, data: bytes) -> None:
    plane.update(data[:plane.buffer_size].ljust(plane.buffer_size, b"\0"))


def drawn_together(total: int, draw: Callable[[int], Any], same: Callable[[int], Any] | None = None, workers: int | None = None) -> Iterator[Any]:
    """Os quadros de 0 a ``total``, na ordem, desenhados por várias linhas ao mesmo tempo.

    ``same``: quadros seguidos com o mesmo valor são iguais e são desenhados uma vez só.
    Poucos quadros ficam prontos à espera: em 4K cada um ocupa dezenas de MB.
    """
    workers = workers or max(2, min(4, os.cpu_count() or 2))
    waiting: deque[tuple[Any, Any]] = deque()
    with ThreadPoolExecutor(workers, thread_name_prefix="sr-quadro") as pool:
        try:
            last_key, last = None, None
            for number in range(total):
                key = same(number) if same else None
                if key is None or key != last_key:
                    last = pool.submit(draw, number)
                last_key = key
                waiting.append((number, last))
                while len(waiting) > workers + 1:
                    yield waiting.popleft()[1].result()
            while waiting:
                yield waiting.popleft()[1].result()
        finally:
            for _number, job in waiting:
                job.cancel()


class Queued:
    """Grava em outra linha: enquanto um quadro é comprimido, o próximo já está sendo desenhado."""

    def __init__(self, writer, waiting: int = 3) -> None:
        self._writer, self._queue, self._error = writer, Queue(maxsize=waiting), None
        self._thread = Thread(target=self._work, name="sr-video", daemon=True)
        self._thread.start()

    def _work(self) -> None:
        while (image := self._queue.get()) is not None:
            if self._error is None:
                try:
                    self._writer.write(image)
                except BaseException as exc:  # noqa: BLE001 - quem desenha recebe o erro no próximo quadro
                    self._error = exc

    def _finish(self) -> None:
        if self._thread.is_alive():
            self._queue.put(None)
            self._thread.join()

    def write(self, image) -> None:
        if self._error is not None:
            raise self._error
        self._queue.put(image)

    def close(self) -> None:
        self._finish()
        if self._error is not None:
            raise self._error
        self._writer.close()

    def abort(self) -> None:
        self._finish()
        self._writer.abort()


def export_video(document: GraphicsDocument, target: Path, *, video_format: str = "status", indices: list[int] | None = None,
                 progress: Callable[[int, str], None] | None = None, writer=Mp4Writer) -> tuple[Path, float]:
    """Grava o vídeo e devolve o arquivo e a duração. Falhou no meio: não deixa arquivo pela metade."""
    size = FORMATS.get(video_format, FORMATS["status"])
    chosen = [document.pages[i] for i in (range(len(document.pages)) if indices is None else indices)]
    chosen = [page for page in chosen if any(ref.is_reference_slot(slot) for slot in _filled(page))]
    if not chosen:
        raise ValueError("Monte o encarte antes de gerar o vídeo.")
    say = progress or (lambda _percent, _text: None)
    target = Path(target)
    if target.suffix.lower() != ".mp4":
        target = target.with_name(target.name + ".mp4")
    partial = target.with_name(f".{target.stem}.parte.mp4")
    output = writer(partial, size)
    seconds = 0.0
    try:
        with tempfile.TemporaryDirectory(prefix="sr-video-") as temporary:
            for number, page in enumerate(chosen):
                start = 100 * number / len(chosen)
                say(round(start), f"Preparando a página {number + 1} de {len(chosen)}")
                width = min(size[0], round(size[1] * page.width / page.height))
                scene = build_scene(document, page, width, Path(temporary))
                origin = ((size[0] - scene.base.width) // 2, (size[1] - scene.base.height) // 2)
                backdrop = _backdrop(scene.base, size)
                total = round(scene.duration * FPS)
                for index, frame in enumerate(frames(scene, size, backdrop, origin)):
                    output.write(frame)
                    if index % 15 == 0:
                        say(round(start + 100 / len(chosen) * index / total), f"Gravando a página {number + 1} de {len(chosen)}")
                seconds += total / FPS
        output.close()
        partial.replace(target)
    except BaseException:
        output.abort()
        partial.unlink(missing_ok=True)
        raise
    return target, seconds


def video_name(document: GraphicsDocument) -> str:
    return clean_name(f"{flyer_title(document)} vídeo") + ".mp4"
