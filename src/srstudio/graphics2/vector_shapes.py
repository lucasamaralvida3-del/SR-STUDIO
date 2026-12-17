"""Formas prontas e caneta: figuras em vetor que o editor, o PNG e o PDF já sabem desenhar (``custom_path``)."""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Any

from .model import GraphicsNode, NodeKind, Transform

Commands = list[dict[str, Any]]
ROUND = .5522847498  # alça de Bézier que faz um quarto de círculo


def _poly(points: Iterable[tuple[float, float]]) -> Commands:
    points = list(points)
    return [{"op": "M", "points": [list(points[0])]}, *({"op": "L", "points": [list(p)]} for p in points[1:]), {"op": "Z"}]


def _move(x: float, y: float) -> dict[str, Any]:
    return {"op": "M", "points": [[x, y]]}


def _line(x: float, y: float) -> dict[str, Any]:
    return {"op": "L", "points": [[x, y]]}


def _curve(*p: float) -> dict[str, Any]:
    return {"op": "C", "points": [[p[0], p[1]], [p[2], p[3]], [p[4], p[5]]]}


def _bend(*p: float) -> dict[str, Any]:
    return {"op": "Q", "points": [[p[0], p[1]], [p[2], p[3]]]}


END = {"op": "Z"}


def _star(tips: int, inner: float, jitter: tuple[float, ...] = (0,)) -> Commands:
    made = []
    for number in range(tips * 2):
        angle = math.pi * number / tips - math.pi / 2
        radius = 50 * (1 - jitter[number // 2 % len(jitter)] if number % 2 == 0 else inner)
        made.append((50 + math.cos(angle) * radius, 50 + math.sin(angle) * radius))
    return _poly(made)


def _regular(sides: int) -> Commands:
    return _poly((50 + 50 * math.cos(math.tau * n / sides - math.pi / 2), 50 + 50 * math.sin(math.tau * n / sides - math.pi / 2)) for n in range(sides))


def _scallop(waves: int, depth: float) -> Commands:
    """Selo de borda ondulada."""
    made: Commands = []
    for number in range(waves):
        a, m, b = (math.tau * (number + share) / waves - math.pi / 2 for share in (0, .5, 1))
        low, high = 50 * (1 - depth), 50 * (1 + depth * .95)
        if not number:
            made.append(_move(50 + low * math.cos(a), 50 + low * math.sin(a)))
        made.append(_bend(50 + high * math.cos(m), 50 + high * math.sin(m), 50 + low * math.cos(b), 50 + low * math.sin(b)))
    return [*made, END]


def _circle(cx: float, cy: float, r: float, *, hole: bool = False) -> Commands:
    k, s = r * ROUND, -1 if hole else 1
    return [_move(cx, cy - r), _curve(cx + s * k, cy - r, cx + s * r, cy - k, cx + s * r, cy), _curve(cx + s * r, cy + k, cx + s * k, cy + r, cx, cy + r),
            _curve(cx - s * k, cy + r, cx - s * r, cy + k, cx - s * r, cy), _curve(cx - s * r, cy - k, cx - s * k, cy - r, cx, cy - r), END]


def _box(x0: float, y0: float, x1: float, y1: float, r: float, tail: Commands | None = None) -> Commands:
    k = r * (1 - ROUND)
    return [_move(x0 + r, y0), _line(x1 - r, y0), _curve(x1 - k, y0, x1, y0 + k, x1, y0 + r), _line(x1, y1 - r), _curve(x1, y1 - k, x1 - k, y1, x1 - r, y1),
            *(tail or []), _line(x0 + r, y1), _curve(x0 + k, y1, x0, y1 - k, x0, y1 - r), _line(x0, y0 + r), _curve(x0, y0 + k, x0 + k, y0, x0 + r, y0), END]


# nome -> (rótulo, largura / altura, desenho num quadro de 100 x 100)
SHAPES: dict[str, tuple[str, float, Callable[[], Commands]]] = {
    "caixa": ("Caixa redonda", 1.6, lambda: _box(0, 0, 100, 100, 12)),
    "circulo": ("Círculo", 1, lambda: _circle(50, 50, 50)),
    "triangulo": ("Triângulo", 1.15, lambda: _poly([(50, 0), (100, 100), (0, 100)])),
    "losango": ("Losango", 1, lambda: _poly([(50, 0), (100, 50), (50, 100), (0, 50)])),
    "hexagono": ("Hexágono", .87, lambda: _regular(6)),
    "estrela": ("Estrela", 1, lambda: _star(5, .42)),
    "explosao": ("Explosão", 1, lambda: _star(16, .74)),
    "explosao_fina": ("Explosão fina", 1, lambda: _star(28, .82)),
    "estouro": ("Estouro", 1.35, lambda: _star(13, .62, (0, .20, .07, .26, .02, .16))),
    "selo": ("Selo", 1, lambda: _scallop(16, .07)),
    "flor": ("Flor", 1, lambda: _scallop(8, .16)),
    "etiqueta": ("Etiqueta", 1.7, lambda: [_move(24, 0), _line(94, 0), _bend(100, 0, 100, 8), _line(100, 92), _bend(100, 100, 94, 100), _line(24, 100), _line(0, 50), END, *_hole(22, 50, 5.5, 1.7)]),
    "faixa": ("Faixa", 4, lambda: _poly([(0, 0), (100, 0), (94, 50), (100, 100), (0, 100), (6, 50)])),
    "faixa_seta": ("Faixa com ponta", 3.2, lambda: _poly([(0, 0), (86, 0), (100, 50), (86, 100), (0, 100)])),
    "bandeira": ("Bandeirinha", .8, lambda: _poly([(0, 0), (100, 0), (100, 100), (50, 74), (0, 100)])),
    "inclinada": ("Caixa inclinada", 2.4, lambda: _poly([(12, 0), (100, 0), (88, 100), (0, 100)])),
    "pincelada": ("Pincelada", 3.6, lambda: [_move(3, 30), _bend(0, 12, 12, 14), _bend(40, 4, 62, 7), _bend(84, 0, 98, 10), _bend(92, 22, 100, 30), _bend(94, 44, 99, 58), _bend(92, 70, 96, 86),
                                           _bend(70, 90, 52, 94), _bend(26, 92, 8, 100), _bend(12, 84, 1, 78), _bend(9, 58, 3, 30), END]),
    "balao": ("Balão de fala", 1.5, lambda: _box(0, 0, 100, 78, 16, [_line(42, 78), _line(20, 100), _line(25, 78)])),
    "nuvem": ("Nuvem", 1.6, lambda: [_move(22, 92), _curve(6, 92, 0, 78, 2, 66), _curve(3, 54, 11, 47, 20, 46), _curve(18, 26, 32, 12, 48, 14), _curve(60, 15, 68, 23, 72, 34),
                                     _curve(88, 32, 100, 46, 99, 64), _curve(98, 82, 88, 92, 76, 92), END]),
    "coracao": ("Coração", 1.1, lambda: [_move(50, 100), _curve(20, 76, 0, 56, 0, 30), _curve(0, 10, 13, 0, 26, 0), _curve(38, 0, 46, 8, 50, 18), _curve(54, 8, 62, 0, 74, 0), _curve(87, 0, 100, 10, 100, 30),
                                        _curve(100, 56, 80, 76, 50, 100), END]),
    "folha": ("Folha", 1.5, lambda: [_move(0, 100), _curve(0, 35, 35, 0, 100, 0), _curve(100, 65, 65, 100, 0, 100), END]),
    "gota": ("Gota", .72, lambda: [_move(50, 0), _curve(62, 22, 100, 46, 100, 68), _curve(100, 87, 78, 100, 50, 100), _curve(22, 100, 0, 87, 0, 68), _curve(0, 46, 38, 22, 50, 0), END]),
    "chama": ("Chama", .74, lambda: [_move(52, 0), _curve(60, 22, 96, 38, 96, 68), _curve(96, 88, 76, 100, 50, 100), _curve(22, 100, 4, 88, 4, 66), _curve(4, 50, 14, 40, 22, 30), _curve(24, 40, 28, 46, 35, 48),
                                     _curve(34, 28, 40, 12, 52, 0), END]),
    "raio": ("Raio", .7, lambda: _poly([(62, 0), (8, 56), (44, 56), (30, 100), (94, 38), (56, 38)])),
    "seta": ("Seta", 1.7, lambda: _poly([(0, 30), (60, 30), (60, 0), (100, 50), (60, 100), (60, 70), (0, 70)])),
    "onda": ("Onda", 3, lambda: [_move(0, 26), _curve(22, -12, 34, -2, 50, 20), _curve(68, 44, 82, 40, 100, 12), _line(100, 100), _line(0, 100), END]),
    "certo": ("Certo", 1.2, lambda: _poly([(0, 56), (14, 40), (38, 62), (86, 2), (100, 16), (40, 98)])),
    "moldura": ("Moldura", 1.2, lambda: [*_box(0, 0, 100, 100, 10), *_frame_hole(8)]),
}


def _hole(cx: float, cy: float, r: float, ratio: float) -> Commands:
    """Furo redondo mesmo com a figura mais larga que alta. Vai no sentido contrário: fica vazado em qualquer regra de pintura."""
    made = _circle(0, 0, r, hole=True)
    return [{**step, "points": [[cx + x, cy + y * ratio] for x, y in step["points"]]} if step.get("points") else step for step in made]


def _frame_hole(edge: float) -> Commands:
    return [_move(edge, edge), _line(edge, 100 - edge), _line(100 - edge, 100 - edge), _line(100 - edge, edge), END]


@lru_cache(maxsize=64)
def shape_spec(name: str) -> dict[str, Any]:
    if name not in SHAPES:
        raise ValueError("Forma desconhecida.")
    return {"width": 100, "height": 100, "paths": [{"width": 100, "height": 100, "commands": SHAPES[name][2]()}]}


def library() -> list[dict[str, Any]]:
    return [{"id": key, "label": label, "ratio": ratio, "commands": shape_spec(key)["paths"][0]["commands"]} for key, (label, ratio, _draw) in SHAPES.items()]


def shape_node(name: str, x: float, y: float, size: float, fill: str = "#E11D2E") -> GraphicsNode:
    """``x``, ``y`` é o centro; ``size`` é o lado maior."""
    import copy
    spec, (label, ratio, _draw) = shape_spec(name), SHAPES[name]
    width, height = (size, size / ratio) if ratio >= 1 else (size * ratio, size)
    return GraphicsNode(kind=NodeKind.PATH, name=label, transform=Transform(x=x - width / 2, y=y - height / 2, width=width, height=height),
                        style={"fill": fill, "stroke": "transparent", "stroke_width": 0.0}, metadata={"custom_path": copy.deepcopy(spec), "shape": name})


# --------------------------------------------------------------------------
# Caneta
# --------------------------------------------------------------------------
def _number(value: object) -> float:
    number = float(value)  # type: ignore[arg-type]
    if not math.isfinite(number) or abs(number) > 1e6:
        raise ValueError("Ponto inválido.")
    return number


def clean_anchors(raw: object) -> list[dict[str, list[float]]]:
    """Cada ponto: ``p`` (lugar), ``a`` e ``b`` (alças de chegada e de saída), tudo em medidas da página."""
    made = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or len(item.get("p") or []) != 2:
            raise ValueError("Ponto inválido.")
        p = [_number(v) for v in item["p"]]
        made.append({"p": p, "a": [_number(v) for v in item.get("a") or p], "b": [_number(v) for v in item.get("b") or p]})
    if len(made) < 2:
        raise ValueError("Desenhe pelo menos dois pontos.")
    if len(made) > 500:
        raise ValueError("Desenho com pontos demais.")
    return made


def _edges(anchors: list[dict[str, list[float]]], closed: bool):
    pairs = list(zip(anchors, anchors[1:], strict=False))
    return [*pairs, (anchors[-1], anchors[0])] if closed else pairs


def _extent(anchors: list[dict[str, list[float]]], closed: bool) -> tuple[float, float, float, float]:
    """A caixa do traço de verdade (a alça pode ficar longe da curva)."""
    xs, ys = [a["p"][0] for a in anchors], [a["p"][1] for a in anchors]
    for first, second in _edges(anchors, closed):
        for axis, found in ((0, xs), (1, ys)):
            p0, p1, p2, p3 = first["p"][axis], first["b"][axis], second["a"][axis], second["p"][axis]
            a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0
            if abs(a) < 1e-9:
                roots = [-c / b] if abs(b) > 1e-9 else []
            else:
                inside = b * b - 4 * a * c
                roots = [(-b + s * math.sqrt(inside)) / (2 * a) for s in (1, -1)] if inside >= 0 else []
            for t in roots:
                if 0 < t < 1:
                    found.append((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3)
    return min(xs), min(ys), max(xs), max(ys)


def draw_anchors(node: GraphicsNode, raw: object, closed: bool) -> None:
    """Põe o desenho da caneta no item: caixa, caminho em vetor e os pontos, para poder mexer de novo."""
    anchors = clean_anchors(raw)
    x0, y0, x1, y1 = _extent(anchors, closed)
    width, height = max(1.0, x1 - x0), max(1.0, y1 - y0)
    local = [{key: [point[0] - x0, point[1] - y0] for key, point in item.items()} for item in anchors]
    steps: Commands = [_move(*local[0]["p"])]
    for first, second in _edges(local, closed):
        straight = first["b"] == first["p"] and second["a"] == second["p"]
        steps.append(_line(*second["p"]) if straight else _curve(*first["b"], *second["a"], *second["p"]))
    if closed:
        steps.append(END)
    node.transform = Transform(x=x0, y=y0, width=width, height=height)
    node.metadata["custom_path"] = {"width": width, "height": height, "paths": [{"width": width, "height": height, "commands": steps}]}
    node.metadata["pen"] = {"closed": bool(closed), "width": width, "height": height, "points": local}
    node.metadata.pop("shape", None)


def anchors_on_page(node: GraphicsNode) -> tuple[list[dict[str, list[float]]], bool]:
    """Os pontos da caneta onde o item está agora, depois de movido ou redimensionado."""
    pen = node.metadata.get("pen")
    if not isinstance(pen, dict):
        return _anchors_of_path(node)
    t = node.transform
    kx, ky = t.width / pen["width"], t.height / pen["height"]
    return [{key: [t.x + point[0] * kx, t.y + point[1] * ky] for key, point in item.items()} for item in pen["points"]], bool(pen["closed"])


def _anchors_of_path(node: GraphicsNode) -> tuple[list[dict[str, list[float]]], bool]:
    """Forma pronta também vira pontos, se for um traço só."""
    spec = node.metadata.get("custom_path") or {}
    paths = spec.get("paths") or []
    steps = paths[0].get("commands") if len(paths) == 1 else None
    if not steps or sum(step["op"] == "M" for step in steps) != 1:
        raise ValueError("Este item não tem pontos para mexer.")
    t = node.transform
    kx, ky = t.width / float(paths[0].get("width") or spec["width"]), t.height / float(paths[0].get("height") or spec["height"])

    def at(point):
        return [t.x + point[0] * kx, t.y + point[1] * ky]
    made: list[dict[str, list[float]]] = []
    closed = False
    for step in steps:
        points = [at(p) for p in step.get("points") or []]
        if step["op"] in "ML":
            made.append({"p": points[0], "a": points[0], "b": points[0]})
        elif step["op"] == "C":
            made[-1]["b"] = points[0]
            made.append({"p": points[2], "a": points[1], "b": points[2]})
        elif step["op"] == "Q":
            start, (middle, end) = made[-1]["p"], points
            made[-1]["b"] = [start[i] + (middle[i] - start[i]) * 2 / 3 for i in (0, 1)]
            made.append({"p": end, "a": [end[i] + (middle[i] - end[i]) * 2 / 3 for i in (0, 1)], "b": end})
        elif step["op"] == "Z":
            closed = True
    if closed and len(made) > 2 and math.dist(made[0]["p"], made[-1]["p"]) < .01:  # o último ponto é o primeiro de novo
        made[0]["a"] = made.pop()["a"]
    return made, closed


def pen_node(raw: object, closed: bool, style: dict[str, Any] | None = None) -> GraphicsNode:
    chosen = {"fill": "#E11D2E" if closed else "transparent", "stroke": "transparent" if closed else "#E11D2E", "stroke_width": 0.0 if closed else 5.0, **(style or {})}
    node = GraphicsNode(kind=NodeKind.PATH, name="Desenho", transform=Transform(), style=chosen)
    draw_anchors(node, raw, closed)
    return node


__all__ = ["SHAPES", "anchors_on_page", "clean_anchors", "draw_anchors", "library", "pen_node", "shape_node", "shape_spec"]
