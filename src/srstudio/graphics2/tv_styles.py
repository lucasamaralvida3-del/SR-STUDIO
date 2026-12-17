"""Estilos do painel animado e a linha do tempo que junta tudo.

Um ``Program`` sabe desenhar qualquer quadro do vídeo. A prévia pede os quadros que
conseguir mostrar; a gravação pede todos. Por isso o que aparece na prévia é o que sai.
"""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from .tv_motion import ENTRANCES, GIANTS, TRANSITIONS, TURNS, Effect, Look, Stage, light_of, mix
from .tv_plan import PACES
from .video_export import FPS

STAGE, READ, TURN, GIANT, SOLO, OPENING = 2.5, 1.5, 1.6, 4.6, 3.4, 3.6


@dataclass(frozen=True, slots=True)
class Style:
    label: str
    detail: str
    transition: str = "risco"
    entrance: str = "pulo"
    turns: str = "crescer"
    giant: str = "classico"
    effect: str = "nenhum"
    accent: str = "#FFD23F"
    kind: str = "cartoes"  # cartoes, gigante ou esteira
    pace: float = 1.0
    face: int = 0  # quadro da miniatura que fica parado, o mais marcante do estilo


STYLES: dict[str, Style] = {
    "risco": Style("Risco de luz", "Uma luz corta as 3 TVs e os cartões entram atrás dela", effect="brasas"),
    "cutelo": Style("Cutelo", "Um golpe de faca parte a tela ao meio e os cartões caem como carimbo", "corte", "carimbo", "brilho", "estouro", "brasas", face=6),
    "brasa": Style("Brasa", "A tela pega fogo e a próxima aparece atrás das chamas", "fogo", "subida", "crescer", "pertinho", "brasas", "#FF8A1F", face=5),
    "baralho": Style("Baralho", "As ofertas são dadas como cartas e viram mostrando o preço", "empurrao", "baralho", "virar", "palco", face=3),
    "roleta": Style("Roleta", "As TVs rolam como caça-níquel e o preço do destaque gira até parar", "bobina", "cacaniquel", "batida", "roleta", "confete", face=6),
    "cortina": Style("Cortina de teatro", "A cortina abre e os holofotes passeiam pelas ofertas", "cortina", "suave", "holofote", "palco", "estrelas"),
    "neon": Style("Neon", "Tudo apagado: as molduras acendem como letreiro", "letreiro", "neon", "luz", "neon", accent="#39FFC8", face=2),
    "explosao": Style("Explosão", "Discos de luz explodem em cada TV, com raios girando atrás do destaque", "disco", "carimbo", "batida", "estouro", "confete"),
    "trio": Style("Três de uma vez", "Cada TV mostra uma oferta inteira, gigante, e as três trocam juntas", "portas", "cruzada", "trio", "pertinho", face=3),
    "manchete": Style("Manchete", "O nome do destaque corre enorme pelas 3 TVs, atrás do produto", "persiana", "cruzada", "brilho", "manchete", face=6),
    "pertinho": Style("De pertinho", "Mergulho de câmera: o produto chega tão perto que enche a TV", "mergulho", "suave", "crescer", "pertinho", "brasas", face=7),
    "festa": Style("Festa", "Confete, azulejos virando e os cartões pulando no compasso", "mosaico", "pulo", "batida", "estouro", "confete", "#FF4D9D"),
    "gelada": Style("Geladinha", "Uma onda com espuma sobe pelas TVs, com bolhas", "onda", "lencol", "crista", "classico", "bolhas", "#7FE3FF"),
    "neve": Style("Noite de neve", "A tela congela e a neve cai devagar em cima da arte", "gelo", "suave", "brilho", "palco", "neve", "#DFF4FF", pace=1.12),
    "domino": Style("Dominó", "Os cartões viram em fila, de uma ponta à outra do painel", "bobina", "domino", "virar", "blocos", face=1),
    "vitrine": Style("Vitrine", "Calmo e elegante, com brilho passando: todos os preços sempre à vista", "suave", "suave", "brilho", "classico", "estrelas", pace=1.25, face=2),
    "turbo": Style("Turbo", "Rápido e direto: empurrão de lado, blocos de cor e preço batendo", "empurrao", "cruzada", "batida", "blocos", pace=.72, face=7),
    "mosaico": Style("Mosaico", "A tela vira em azulejos e a luz corre em volta da oferta da vez", "mosaico", "domino", "luz", "manchete", accent="#FFB703", face=4),
    "holofote": Style("Holofotes", "Painel escuro com um facho de luz por TV procurando a oferta", "portas", "pulo", "holofote", "neon", face=3),
    "gigante": Style("Um por vez", "Cada oferta ocupa as 3 TVs: nome, foto e preço enormes", effect="brasas", kind="gigante", face=7),
    "esteira": Style("Esteira", "A arte fica parada e as ofertas passam sem parar", kind="esteira"),
}


def resolved(options: dict[str, Any]) -> Style:
    """O estilo com as peças que a pessoa trocou."""
    from dataclasses import replace
    style = STYLES[options["style"]]
    changes = {key: options[key] for key in ("transition", "entrance", "turns", "giant", "effect", "accent") if options.get(key)}
    return replace(style, **changes, pace=style.pace * PACES[options["pace"]])


@dataclass(slots=True)
class Segment:
    label: str
    kind: str
    screen: int
    seconds: float
    draw: Callable[[float], Any]
    transition: str = ""
    frames: int = 0
    start: int = 0


class Program:
    """Linha do tempo do vídeo. ``cast`` entrega as peças desenhadas de cada tela."""

    def __init__(self, cast, options: dict[str, Any], stage: Stage) -> None:
        self.cast, self.options, self.stage = cast, options, stage
        self.style = resolved(options)
        self.effect = Effect(stage, self.style.effect, self.style.accent) if self.style.effect in Effect.KINDS else None
        self.segments: list[Segment] = []
        self._last: OrderedDict[int, Any] = OrderedDict()
        getattr(self, f"_plan_{self.style.kind}")()
        at = 0
        for segment in self.segments:
            segment.frames, segment.start = max(1, round(segment.seconds * FPS)), at
            at += segment.frames
        self.total = at

    @property
    def seconds(self) -> float:
        return self.total / FPS

    def look(self, screen: int) -> Look:
        return Look(self.stage, self.cast.color(screen), self.style.accent, self.effect)

    # ---- Roteiro ----------------------------------------------------------
    def _add(self, label: str, kind: str, screen: int, seconds: float, draw, transition: str = "") -> None:
        self.segments.append(Segment(label, kind, screen, seconds, draw, transition))

    def _opening(self) -> None:
        if self.options["opening"]:
            self._add("Abertura", "abertura", 0, OPENING, lambda t: opening(self.look(0), *self.cast.opening(0, self.options), t),
                      self.style.transition)

    def _giant(self, screen: int, place: int, seconds: float, transition: str) -> None:
        lead = TRANSITIONS[transition][3]
        draw = GIANTS[self.style.giant][1]
        self._add(self.cast.name(screen, place), "gigante", screen, seconds + lead,
                  lambda t: draw(self.look(screen), self.cast.giant(screen, place, self.options["note"], self.options["photo"]), t - lead), transition)

    def _plan_cartoes(self) -> None:
        style, pace = self.style, self.style.pace
        lead = TRANSITIONS[style.transition][3]
        enter, turn = ENTRANCES[style.entrance][1], TURNS[style.turns][1]
        many = len(self.cast.walls) > 1
        self._opening()
        for number, wall in enumerate(self.cast.walls):
            title = f"Tela {number + 1}" if many else "Ofertas"

            def cards(t: float, draw, number: int = number, airy: bool = True):
                look, act = self.look(number), self.cast.act(number, style.turns, self.options["who"])
                frame = draw(look, act, t)
                if self.effect is not None and airy:
                    for left, right, bottom in act.air:
                        self.effect.draw(frame, t, left=left, right=right, bottom=bottom)
                return frame
            self._add(f"{title} · entrada", "entrada", number, STAGE + lead, lambda t, cards=cards: cards(t - lead, enter), style.transition)
            self._add(f"{title} · todas as ofertas", "leitura", number, READ * pace, lambda t, cards=cards: cards(t, lambda _l, act, _t: act.full.copy()))
            rounds = self.cast.rounds(number, self.options["who"])
            if rounds:
                each = TURN * (.78 + .22 * pace if pace < 1 else pace) * (1.75 if style.turns == "trio" else 1.0)
                self._add(f"{title} · vez das ofertas", "vez", number, each * rounds,
                          lambda t, cards=cards, each=each: cards(t, lambda look, act, at: turn(look, act, min(at, each * len(act.rounds) - .001), each),
                                                                 airy=style.turns != "trio"))
                self._add(f"{title} · todas as ofertas", "leitura", number, READ / 2 * pace, lambda t, cards=cards: cards(t, lambda _l, act, _t: act.full.copy()))
            for place in wall.giants:
                self._giant(number, place, GIANT * (.55 + .45 * pace), style.transition)

    def _plan_gigante(self) -> None:
        self._opening()
        for number, wall in enumerate(self.cast.walls):
            for place in range(len(wall.items)):
                seconds = SOLO * (.5 + .5 * self.style.pace) * (1.35 if place in wall.giants else 1)
                self._giant(number, place, seconds, self.style.transition)

    def _plan_esteira(self) -> None:
        self._opening()
        pace = self.style.pace  # a esteira só é montada quando aparece: montar aqui seguraria a troca de estilo
        self._add("Esteira", "esteira", 0, self.cast.belt_seconds(pace), lambda t: self.cast.belt(pace).draw(self.look, t),
                  self.style.transition if self.options["opening"] else "")

    # ---- Quadros ----------------------------------------------------------
    def at(self, number: int) -> tuple[int, float]:
        """(trecho, segundos dentro dele) de um quadro."""
        number %= max(1, self.total)
        for index, segment in enumerate(self.segments):
            if number < segment.start + segment.frames:
                return index, (number - segment.start) / FPS
        return len(self.segments) - 1, self.segments[-1].seconds

    def _draw(self, index: int, t: float):
        segment = self.segments[index]
        if self.effect is not None:
            self.effect.clock = segment.start / FPS
        return segment.draw(t)

    def _end_of(self, index: int):
        index %= len(self.segments)
        if index not in self._last:
            self._last[index] = self._draw(index, self.segments[index].seconds)
            while len(self._last) > 2:
                self._last.popitem(last=False)
        return self._last[index]

    def frame(self, number: int):
        index, t = self.at(number)
        segment = self.segments[index]
        image = self._draw(index, t)
        if segment.transition:
            _label, paint, length, _lead = TRANSITIONS[segment.transition]
            if t < length:
                image = paint(self.look(segment.screen), self._end_of(index - 1), image, t / length)
        return image

    def still(self, number: int) -> tuple[int, ...] | None:
        """Trecho em que nada se mexe: quadros com o mesmo valor são iguais."""
        index, _t = self.at(number)
        return (index,) if self.segments[index].kind == "leitura" and self.effect is None else None

    def jobs(self, screen: int, reach: int = 3) -> Iterator[Callable[[], Any]]:
        """Pedaços pequenos de preparo para a tela de agora e as próximas, na ordem em que vão aparecer."""
        cast, style, options = self.cast, self.style, self.options
        walls, count = cast.walls, len(cast.walls)
        note, photo, who = options["note"], options["photo"], options["who"]

        def offers(number: int) -> Iterator[Callable[[], Any]]:
            for place in range(len(walls[number].items)):
                yield lambda place=place: cast.texts(number, place)
                yield lambda place=place: cast.cutout(number, place)
        if options["opening"] and screen == 0:
            yield lambda: cast.opening(0, options)
        if style.kind == "esteira":
            for number in range(count):
                yield from offers(number)
            yield lambda: cast.belt(style.pace)
            return
        order = [(screen + step) % count for step in range(min(reach, count))]
        for number in order:
            yield lambda number=number: cast.ground(number)
            yield from offers(number)
            if style.kind == "gigante":
                places = range(len(walls[number].items))
            else:
                places = walls[number].giants
                if walls[number].layout != "cartoes":
                    for index in range(len(cast.plan(number).spots)):
                        yield lambda number=number, index=index: cast.card(number, index)
                if style.turns == "trio" and who != "nenhuma":
                    for place in range(len(walls[number].items)):
                        yield lambda number=number, place=place: cast.solo(number, place)
                yield lambda number=number: cast.act(number, style.turns, who)
            for place in places:
                yield lambda number=number, place=place: cast.giant(number, place, note, photo)

    def frames(self) -> Iterator[Any]:
        for number in range(self.total):
            yield self.frame(number)

    def chapters(self) -> list[dict[str, Any]]:
        """Trechos para a régua da prévia."""
        return [{"label": s.label, "kind": s.kind, "screen": s.screen, "start": s.start / FPS, "seconds": s.frames / FPS} for s in self.segments]


def opening(look: Look, header, phrases: tuple[Any, Any], t: float):
    """Chamada: o selo da campanha no meio e uma frase de cada lado."""
    from PIL import Image

    from .tv_motion import _rays, spring, ease_out
    from .wall_export import HEIGHT, WIDTH
    base = look.color if light_of(look.color) < 150 else mix(look.color, "#000000", .35)
    frame = Image.new("RGB", look.stage.size, mix(base, "#000000", .25))
    _rays(look, frame, t, (WIDTH / 2, HEIGHT / 2), base, turn=.22)
    if look.effect is not None:
        look.effect.draw(frame, t)
    look.stage.draw(frame, header, .62 + .38 * spring((t - .15) / .55) + .012 * t, ease_out((t - .15) / .2))
    for side, phrase in enumerate(phrases):
        done = (t - .75 - side * .22) / .18
        if phrase is not None and done > 0:
            look.stage.draw(frame, phrase, 1.7 - .7 * min(1.0, done) ** 2 if done < 1 else 1 + .03 * abs(((t * 1.2) % 2) - 1), min(1.0, done * 2))
    return frame
