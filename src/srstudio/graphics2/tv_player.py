"""Prévia do painel animado, tocando com as ofertas do encarte aberto.

Três tarefas, nenhuma na linha da tela:
* **tocar**: desenha os quadros do mesmo ``Program`` que grava o vídeo, só que menores. Se o
  computador não der conta, pula quadros; se ainda assim pesar, passa a desenhar menor;
* **adiantar**: uma segunda linha prepara as próximas telas antes de a prévia chegar nelas;
* **miniaturas**: só no tempo que sobra entre um quadro e outro.

Sem nada do Qt aqui: quem mostra a imagem recebe um aviso e pede ``image()``.
"""
from __future__ import annotations

import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from srstudio.diagnostics.error_log import note_error
from typing import Any

from .model import GraphicsDocument
from .tv_layouts import LAYOUTS
from .tv_motion import Stage
from .tv_plan import OPTIONS, Wall, plan_walls
from .tv_plan import options as plan_options
from .tv_styles import FPS, STYLES, Program
from .wall_video import Bank, Cast, make_program, panel_options, preview_bank

SIZE = (1920, 360)
LIGHT = (1280, 240)  # computador lento
SLOW = .048  # segundos por quadro a partir dos quais a prévia passa para o tamanho menor
THUMB = (256, 48)
SHOTS = 8  # quadros de cada miniatura
QUIET = .9  # as miniaturas esperam a pessoa parar de mexer


class Player:
    def __init__(self, *, on_frame: Callable[[int, float], None], on_ready: Callable[[dict[str, Any]], None], on_thumb: Callable[[str, int], None],
                 on_problem: Callable[[str], None], size: tuple[int, int] = SIZE, light: tuple[int, int] | None = LIGHT) -> None:
        self.on_frame, self.on_ready, self.on_thumb, self.on_problem = on_frame, on_ready, on_thumb, on_problem
        self.size, self.light, self.stage = size, light, Stage(size)
        self.bank = preview_bank()
        self.small = Bank({"ground": 1, "base": 1, "texts": 30, "piece": 1, "card": 14, "scene": 1, "act": 1, "view": 1, "cut": 14, "made": 1})
        self.turn = threading.Condition()
        self.shown = threading.Event()  # a tela já pegou o último quadro
        self.shown.set()
        self.source: dict[str, Any] | None = None
        self.document: GraphicsDocument | None = None
        self.mode, self.screen, self.shelf = "animado", 0, "layouts"
        self.playing = self.visible = self.stopped = self.resting = False
        self.position = 0.0  # em quadros
        self.moved = self.changed = False
        self.serial = 0
        self._image: Any = None
        self._still_key: Any = None  # o que está na tela, quando é uma imagem parada
        self.thumbs: dict[str, Any] = {}
        self._thumb_of: Any = None
        self._queue: list[tuple[str, int]] = []  # quadros de miniatura que faltam
        self._samples: dict[str, tuple[Program, list[int]]] = {}
        self._thumb_cost, self._waited, self._calm = .02, 0, 0.0
        self._spent: deque[float] = deque(maxlen=24)
        self.program: Program | None = None
        self._on = -1  # tela que está tocando
        self._ahead: tuple[Program, int] | None = None  # o que a segunda linha deve adiantar
        self._folder = tempfile.TemporaryDirectory(prefix="sr-previa-tv-")
        self._threads: list[threading.Thread] = []

    # ---- Chamado pela tela -------------------------------------------------
    def _wake(self, **values: Any) -> None:
        with self.turn:
            for key, value in values.items():
                setattr(self, key, value)
            if not self._threads and not self.stopped:
                self._threads = [threading.Thread(target=self._loop, name="sr-previa-tv", daemon=True),
                                 threading.Thread(target=self._prepare, name="sr-previa-tv-adiante", daemon=True)]
                for thread in self._threads:
                    thread.start()
            self.turn.notify_all()

    def load(self, source: dict[str, Any]) -> None:
        """Encarte ou escolhas mudaram: recebe o documento já em ``to_dict``. A prévia continua de onde estava."""
        if source == self.source and self.visible and self.program is not None:
            return
        self._wake(source=source, changed=True, visible=True)

    def show(self, mode: str, screen: int) -> None:
        """``normal`` mostra uma tela parada; ``animado`` toca o vídeo."""
        self._wake(mode=mode, screen=screen, moved=True)

    def play(self, on: bool) -> None:
        self._wake(playing=on, moved=True)

    def seek(self, seconds: float) -> None:
        self._wake(position=max(0.0, seconds * FPS), moved=True)

    def choose_shelf(self, name: str) -> None:
        """Qual lista de miniaturas está aberta: ela fica pronta primeiro."""
        self._wake(shelf=name)

    def rest(self, on: bool) -> None:
        """Enquanto um arquivo é gravado, a prévia não disputa o processador."""
        self._wake(resting=on)

    def hide(self) -> None:
        self._wake(visible=False)

    def stop(self) -> None:
        self._wake(stopped=True)
        for thread in self._threads:
            thread.join(timeout=3)
        self._folder.cleanup()

    def image(self) -> Any:
        self.shown.set()
        return self._image

    # ---- Tocar -----------------------------------------------------------------
    def _idle(self) -> bool:
        """Nada para desenhar agora."""
        if self.moved or self.changed:
            return False
        if self.program is not None and self.playing and self.mode == "animado":
            return False
        return not self._queue or self.resting

    def _loop(self) -> None:
        clock = time.perf_counter()
        while True:
            with self.turn:
                while not self.stopped and (not self.visible or self._idle()):
                    self.turn.wait()
                    clock = time.perf_counter()
                if self.stopped:
                    return
                changed, source, moved = self.changed, self.source, self.moved
                self.changed = self.moved = False
            try:
                if changed and source is not None:
                    self._build(GraphicsDocument.from_dict(source))
                    moved = True
                program = self.program
                if program is None:
                    continue
                now = time.perf_counter()
                running = self.playing and self.mode == "animado"
                if running and not moved:
                    with self.turn:
                        if not self.moved:
                            # Depois de um atraso continua de onde estava, em vez de saltar o trecho perdido.
                            self.position = (self.position + min(now - clock, .1) * FPS) % program.total
                clock = now
                drew = False
                if running or moved:
                    drew = self._publish(program)
                spent = time.perf_counter() - now
                if running and drew:
                    self._weigh(spent)
                self._thumbs(running, 1 / FPS - spent)
                if running:
                    if drew:
                        self.shown.wait(.25)
                    spare = 1 / FPS - (time.perf_counter() - now)
                    if spare > 0:
                        time.sleep(spare)
                elif self._queue and not self.resting:
                    time.sleep(.004)
            except Exception as exc:  # a prévia nunca derruba o estúdio
                self._failed(exc, changed)

    def _failed(self, exc: Exception, building: bool) -> None:
        with self.turn:
            if building:
                self.program, self.source = None, None
            self.playing, self._queue, self._ahead = False, [], None
            visible = self.visible
        if visible:
            self.on_problem(f"{exc}" if isinstance(exc, ValueError) else f"Prévia indisponível ({type(exc).__name__}: {exc}).")

    def _publish(self, program: Program) -> bool:
        """Entrega um quadro. Trecho parado não é desenhado de novo: só o ponteiro do tempo anda."""
        number = int(self.position) % program.total
        if self.mode != "animado":
            screen = min(self.screen, len(program.cast.walls) - 1)
            still, draw = (id(program), "tela", screen), lambda: program.cast.act(screen).full
        else:
            still, draw = program.still(number), lambda: program.frame(number)
            still = (id(program), *still) if still else None
        if still is not None and still == self._still_key:
            self.on_frame(self.serial, self.position / FPS)
            return False
        if self.mode == "animado":
            screen = program.segments[program.at(number)[0]].screen
            if screen != self._on:  # entrou em outra tela: a segunda linha adianta as seguintes
                self._on = screen
                self._wake(_ahead=(program, screen))
        self._image = draw()
        self._still_key = still
        self.serial += 1
        self.shown.clear()
        self.on_frame(self.serial, self.position / FPS)
        return True

    def _weigh(self, spent: float) -> None:
        """Computador lento: depois de alguns segundos pesados, a prévia passa a ser desenhada menor."""
        self._spent.append(spent)
        if self.light is None or len(self._spent) < 24 or sorted(self._spent)[12] < SLOW:
            return
        self.size, self.light, self.stage, self.bank = self.light, None, Stage(self.light), preview_bank()
        self._spent.clear()
        self._samples = {}
        with self.turn:
            self.changed = True

    def _build(self, document: GraphicsDocument) -> None:
        before, place = self.program, None
        if before is not None:
            index, inside = before.at(int(self.position))
            old = before.segments[index]
            place = (old.kind, old.screen, old.label)
        walls = plan_walls(document)
        missing: set[str] = set()
        info: dict[str, Any] = {}

        def missed(name: str) -> None:
            """Uma foto que não abre não derruba a prévia: a oferta aparece sem ela, com um aviso."""
            if name not in missing:
                missing.add(name)
                self.on_ready({**info, "missing": sorted(missing)})
        program = make_program(document, self.stage, Path(self._folder.name), options=panel_options(document), bank=self.bank,
                               sharp=self.size[0] / 5760, walls=walls)
        if before is not None and place is not None and not self.moved:
            match = next((s for s in program.segments if (s.kind, s.screen, s.label) == place),
                         next((s for s in program.segments if (s.kind, s.screen) == place[:2]), program.segments[0]))
            # Trocou a animação: volta ao começo do trecho, para ver o efeito novo. Mexeu só nas ofertas: segue tocando.
            same = program.style == before.style and (match.kind, match.screen) == place[:2]
            self.position = float(match.start + (min(round(inside * FPS), match.frames - 1) if same else 0))
        program.cast.missing = missed
        info.update(seconds=program.seconds, chapters=program.chapters(), screens=len(walls))
        with self.turn:
            self.document, self.program = document, program
            self._still_key, self._calm, self._on = None, time.perf_counter(), -1
            self.turn.notify_all()
        self.on_ready(info)
        # As miniaturas só mudam quando mudam os produtos da primeira tela, e não a ordem deles.
        cast = program.cast
        of = (cast.color(0), tuple(sorted(cast._item_key(0, place)[0] for place in range(len(walls[0].items)))))
        if of != self._thumb_of:
            self._thumb_of, self._samples = of, {}
            chosen = plan_options(document)
            styles = list(dict.fromkeys([chosen["style"], *STYLES]))
            faces = [(style, STYLES[style].face) for style in styles]
            # Primeiro o quadro que fica parado em cada miniatura; depois os que se mexem com o mouse em cima.
            self._queue = [*((f"layout-{key}", 0) for key in dict.fromkeys([chosen["layout"], *LAYOUTS])), *faces,
                           *((style, shot) for style, face in faces for shot in range(SHOTS) if shot != face)]

    # ---- Adiantar ----------------------------------------------------------------
    def _prepare(self) -> None:
        """Deixa pronto, aos poucos, o que os próximos trechos usam."""
        while True:
            with self.turn:
                while not self.stopped and (self._ahead is None or not self.visible or self.resting):
                    self.turn.wait()
                if self.stopped:
                    return
                assert self._ahead is not None
                (program, screen), self._ahead = self._ahead, None
            try:
                for job in program.jobs(screen):
                    if self.program is not program or not self.visible or self.resting or self.stopped:
                        break
                    job()
                    time.sleep(.002)  # dá a vez para a linha que está tocando
            except Exception:  # noqa: BLE001 - quem toca vai tentar de novo e avisar
                note_error("Adiantar a tela da TV")
                continue

    # ---- Miniaturas ----------------------------------------------------------------
    def _thumbs(self, running: bool, spare: float) -> None:
        """Faz um quadro de miniatura se couber no tempo que sobrou; no aperto, um a cada meio segundo."""
        if not self._queue or self.resting or time.perf_counter() - self._calm < QUIET:
            return
        self._waited += 1
        if running and spare < self._thumb_cost * 1.2 and self._waited < 15:
            return
        self._waited, started = 0, time.perf_counter()
        wanted = self.shelf == "layouts"
        place = next((i for i, (name, _shot) in enumerate(self._queue) if name.startswith("layout-") == wanted), 0)
        self._thumb(*self._queue.pop(place))
        self._thumb_cost = .7 * self._thumb_cost + .3 * (time.perf_counter() - started)

    def _thumb(self, name: str, shot: int) -> None:
        """Um quadro da miniatura de um estilo ou de um layout, com as ofertas da primeira tela."""
        from PIL import Image
        assert self.program is not None and self.document is not None
        if name.startswith("layout-"):
            self.thumbs[name] = self._still_of(name.removeprefix("layout-"))
            self.on_thumb(name, 1)
            return
        if name not in self._samples:
            cast = next(iter(self._samples.values()))[0].cast if self._samples else Cast(
                self.document, self.program.cast.walls[:1], self.stage, Path(self._folder.name), bank=self.bank, sharp=self.size[0] / 5760)
            cast.missing = self.program.cast.missing
            program = Program(cast, {**OPTIONS, "style": name}, self.stage)
            self._samples[name] = (program, moments(program))
        program, numbers = self._samples[name]
        strip = self.thumbs[name].copy() if name in self.thumbs else Image.new("RGB", (THUMB[0] * SHOTS, THUMB[1]))
        strip.paste(program.frame(numbers[shot]).resize(THUMB, Image.Resampling.BILINEAR), (THUMB[0] * shot, 0))
        self.thumbs[name] = strip  # troca inteira: a tela pode estar lendo a anterior
        if shot == STYLES[name].face or not any(other == name for other, _shot in self._queue):
            self.on_thumb(name, SHOTS)

    def _still_of(self, layout: str) -> Any:
        from PIL import Image
        assert self.program is not None and self.document is not None
        walls = self.program.cast.walls
        items = [item for wall in walls for item in wall.items][:LAYOUTS[layout].most]
        cast = Cast(self.document, [Wall(walls[0].page, items, layout=layout)], Stage((960, 180)), Path(self._folder.name), bank=self.small, sharp=1 / 6)
        cast.missing = self.program.cast.missing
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
