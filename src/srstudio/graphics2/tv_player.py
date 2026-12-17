"""Prévia do painel animado, tocando com as ofertas do encarte aberto.

Roda em uma linha de trabalho própria. Os quadros saem do mesmo ``Program`` que grava o
vídeo, só que menores; se o computador não der conta, ela pula quadros e não atrasa.
Sem nada do Qt aqui: quem mostra a imagem recebe um aviso e pede ``image()``.
"""
from __future__ import annotations

import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .model import GraphicsDocument
from .tv_layouts import LAYOUTS
from .tv_motion import Stage
from .tv_plan import OPTIONS, Wall, plan_walls
from .tv_plan import options as plan_options
from .tv_styles import FPS, STYLES, Program
from .wall_video import Bank, Cast, make_program, panel_options, preview_bank

SIZE = (1920, 360)
THUMB = (256, 48)
SHOTS = 8  # quadros de cada miniatura


class Player:
    def __init__(self, *, on_frame: Callable[[int, float], None], on_ready: Callable[[dict[str, Any]], None], on_thumb: Callable[[str, int], None],
                 on_problem: Callable[[str], None], size: tuple[int, int] = SIZE) -> None:
        self.on_frame, self.on_ready, self.on_thumb, self.on_problem = on_frame, on_ready, on_thumb, on_problem
        self.size, self.stage = size, Stage(size)
        self.bank = preview_bank()
        self.small = Bank({"made": 2, "scene": 1, "act": 1, "cut": 14})  # miniaturas dos layouts
        self.turn = threading.Condition()
        self.shown = threading.Event()  # a tela já pegou o último quadro
        self.shown.set()
        self.document: GraphicsDocument | None = None
        self.mode, self.screen = "animado", 0
        self.playing = self.visible = self.stopped = False
        self.position = 0.0  # em quadros
        self.moved = self.changed = False
        self.serial = 0
        self._image: Any = None
        self.thumbs: dict[str, Any] = {}
        self._thumb_of = ""
        self._queue: list[tuple[str, int]] = []  # quadros de miniatura que faltam
        self._samples: dict[str, tuple[Program, list[int]]] = {}
        self.program: Program | None = None
        self._folder = tempfile.TemporaryDirectory(prefix="sr-previa-tv-")
        self._thread: threading.Thread | None = None

    # ---- Chamado pela tela -------------------------------------------------
    def _wake(self, **values: Any) -> None:
        with self.turn:
            for key, value in values.items():
                setattr(self, key, value)
            if self._thread is None and not self.stopped:
                self._thread = threading.Thread(target=self._loop, name="sr-previa-tv", daemon=True)
                self._thread.start()
            self.turn.notify_all()

    def load(self, document: GraphicsDocument) -> None:
        """Encarte ou escolhas mudaram. A prévia continua de onde estava."""
        self._wake(document=document, changed=True, visible=True)

    def show(self, mode: str, screen: int) -> None:
        """``normal`` mostra uma tela parada; ``animado`` toca o vídeo."""
        self._wake(mode=mode, screen=screen, moved=True)

    def play(self, on: bool) -> None:
        self._wake(playing=on, moved=True)

    def seek(self, seconds: float) -> None:
        self._wake(position=max(0.0, seconds * FPS), moved=True)

    def hide(self) -> None:
        self._wake(visible=False)

    def stop(self) -> None:
        self._wake(stopped=True)
        if self._thread is not None:
            self._thread.join(timeout=3)
        self._folder.cleanup()

    def image(self) -> Any:
        self.shown.set()
        return self._image

    # ---- Linha de trabalho ---------------------------------------------------
    def _loop(self) -> None:
        clock = time.perf_counter()
        while True:
            with self.turn:
                idle = not (self.playing and self.mode == "animado" and self.program is not None) and not self._queue
                while not self.stopped and (not self.visible or (idle and not self.moved and not self.changed)):
                    self.turn.wait()
                    clock = time.perf_counter()
                if self.stopped:
                    return
                changed, document, moved = self.changed, self.document, self.moved
                self.changed = self.moved = False
            try:
                if changed and document is not None:
                    self._build(document)
                    clock = time.perf_counter()
                    moved = True
                program = self.program
                if program is None:
                    continue
                now = time.perf_counter()
                if moved:
                    clock = now
                running = self.playing and self.mode == "animado"
                if running:
                    with self.turn:
                        if not self.moved:
                            self.position = (self.position + (now - clock) * FPS) % program.total
                    clock = now
                if running or moved:
                    self._publish(program.frame(int(self.position)) if self.mode == "animado" else self._still(program))
                if self._queue:  # um por vez, para a prévia não engasgar
                    self._thumb(*self._queue.pop(0))
                if running:
                    self.shown.wait(.25)
                    spare = 1 / FPS - (time.perf_counter() - now)
                    if spare > 0:
                        time.sleep(spare)
            except Exception as exc:  # a prévia nunca derruba o estúdio
                self.program = None if changed else self.program
                with self.turn:
                    self.playing = False
                    self._queue = []
                self.on_problem(f"{exc}" if isinstance(exc, ValueError) else f"Prévia indisponível ({type(exc).__name__}: {exc}).")

    def _publish(self, image: Any) -> None:
        self._image = image
        self.serial += 1
        self.shown.clear()
        self.on_frame(self.serial, self.position / FPS)

    def _still(self, program: Program) -> Any:
        return program.cast.act(min(self.screen, len(program.cast.walls) - 1)).full

    def _build(self, document: GraphicsDocument) -> None:
        before, place = self.program, None
        if before is not None:
            index, inside = before.at(int(self.position))
            old = before.segments[index]
            place = (old.kind, old.screen, old.label, inside)
        walls = plan_walls(document)
        program = make_program(document, self.stage, Path(self._folder.name), options=panel_options(document), bank=self.bank,
                               sharp=self.size[0] / 5760, walls=walls)
        self.program = program
        if place is not None:
            # Trocou o estilo no meio: continua no mesmo trecho, do começo dele, para ver o efeito novo.
            match = next((s for s in program.segments if (s.kind, s.screen, s.label) == place[:3]),
                         next((s for s in program.segments if (s.kind, s.screen) == place[:2]), program.segments[0]))
            self.position = float(match.start)
        self.on_ready({"seconds": program.seconds, "chapters": program.chapters(), "screens": len(walls)})
        key = program.cast.key(0)
        if key != self._thumb_of:
            self._thumb_of = key
            order = list(dict.fromkeys([plan_options(document)["style"], *STYLES]))
            faces = [(style, STYLES[style].face) for style in order]
            # Primeiro o quadro que fica parado em cada miniatura; depois os que se mexem com o mouse em cima.
            chosen = plan_options(document)["layout"]
            layouts = [(f"layout-{key}", 0) for key in dict.fromkeys([chosen, *LAYOUTS])]
            self._queue = faces[:4] + layouts + faces[4:] + [(style, shot) for style, face in faces for shot in range(SHOTS) if shot != face]
            self._samples, self.thumbs = {}, {}

    def _thumb(self, style: str, shot: int) -> None:
        """Um quadro da miniatura de um estilo ou um layout, com as ofertas da primeira tela."""
        from PIL import Image
        assert self.program is not None and self.document is not None
        if style.startswith("layout-"):
            self.thumbs[style] = self._still_of(style.removeprefix("layout-"))
            self.on_thumb(style, 1)
            return
        if style not in self._samples:
            cast = next(iter(self._samples.values()))[0].cast if self._samples else Cast(
                self.document, self.program.cast.walls[:1], self.stage, Path(self._folder.name), bank=self.bank, sharp=self.size[0] / 5760)
            program = Program(cast, {**OPTIONS, "style": style}, self.stage)
            self._samples[style] = (program, moments(program))
        program, numbers = self._samples[style]
        strip = self.thumbs.get(style) or Image.new("RGB", (THUMB[0] * SHOTS, THUMB[1]))
        strip.paste(program.frame(numbers[shot]).resize(THUMB, Image.Resampling.BILINEAR), (THUMB[0] * shot, 0))
        self.thumbs[style] = strip
        if shot == STYLES[style].face or not any(name == style for name, _shot in self._queue):
            self.on_thumb(style, SHOTS)


    def _still_of(self, layout: str) -> Any:
        from PIL import Image
        assert self.program is not None and self.document is not None
        walls = self.program.cast.walls
        items = [item for wall in walls for item in wall.items][:LAYOUTS[layout].most]
        wall = Wall(walls[0].page, items, layout=layout)
        cast = Cast(self.document, [wall], Stage((960, 180)), Path(self._folder.name), bank=self.small, sharp=1 / 6)
        return cast.act(0).full.resize((THUMB[0] * 2, THUMB[1] * 2), Image.Resampling.LANCZOS)


def moments(program: Program) -> list[int]:
    """Os quadros que melhor mostram o estilo: entrada, vez das ofertas e destaque."""
    by_kind = {segment.kind: segment for segment in reversed(program.segments)}
    if {"entrada", "vez", "gigante"} <= set(by_kind):
        enter, turn, giant = by_kind["entrada"], by_kind["vez"], by_kind["gigante"]
        wanted = [(enter, .16), (enter, .34), (enter, .52), (turn, .12), (turn, .37), (giant, .10), (giant, .34), (giant, .75)]
        return [segment.start + int(segment.frames * share) for segment, share in wanted]
    return [int(program.total * (place + .4) / SHOTS) for place in range(SHOTS)]


__all__ = ["SHOTS", "SIZE", "THUMB", "Player", "moments"]
