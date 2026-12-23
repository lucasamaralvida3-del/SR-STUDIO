"""Textos prontos do Estúdio: a pessoa escolhe a frase já com letra, cor e efeito."""
from __future__ import annotations

from typing import Any

from . import node_effects
from .direct_edit import top_layer
from .model import GraphicsNode, NodeKind, Transform

# id: (nome, frase, tamanho da letra, cor, efeito, fundo da miniatura)
READY: dict[str, tuple[str, str, int, str, str, str]] = {
    "oferta": ("Título de oferta", "SUPER OFERTA", 120, "#FFD21F", "volume", "#7F1022"),
    "hoje": ("Só hoje", "SÓ HOJE", 104, "#FFFFFF", "varejo", "#B00018"),
    "leve": ("Leve mais", "LEVE 3 PAGUE 2", 84, "#111827", "adesivo", "#FFD21F"),
    "clube": ("Preço do clube", "PREÇO CLUBE SR", 72, "#FFFFFF", "dura", "#C8102E"),
    "validade": ("Validade", "OFERTA VÁLIDA ATÉ {data}", 46, "#FFFFFF", "dura", "#1E3A8A"),
    "estoque": ("Estoque", "ENQUANTO DURAR O ESTOQUE", 40, "#FFFFFF", "dura", "#334155"),
    "limite": ("Limite", "LIMITE DE 5 UNIDADES POR CLIENTE", 34, "#FFFFFF", "dura", "#334155"),
    "simples": ("Texto simples", "Seu texto", 48, "#111827", "", "#FFFFFF"),
}


def catalog() -> list[dict[str, Any]]:
    return [{"id": key, "label": label, "text": text.replace(" {data}", ""), "color": color, "ground": ground, "effect": effect}
            for key, (label, text, _size, color, effect, ground) in READY.items()]


def add(session, key: str, x: float | None = None, y: float | None = None) -> GraphicsNode:
    if key not in READY:
        raise ValueError("Texto pronto desconhecido.")
    label, text, size, color, effect, _ground = READY[key]
    page = session.page
    until = str(page.metadata.get("campaign_date_display") or "").strip()
    text = text.replace("ATÉ {data}", until if " A " in until.upper() else f"ATÉ {until}" if until else "ATÉ DD/MM")
    size *= page.width / 1080
    # A letra é estreita: cerca de meio corpo por caractere, com folga para o efeito não encostar.
    width, height = min(page.width * .94, len(text) * size * .52 + size), size * 1.5
    x, y = page.width / 2 if x is None else float(x), page.height / 2 if y is None else float(y)
    style: dict[str, Any] = {"font_family": "SR Anton", "font_size": size, "font_size_unit": "px", "font_weight": 400,
                             "color": color, "align": "center", "v_align": "center", "single_line": True, "fit_inside_box": True}
    if effect:
        style["effects"] = node_effects.clean(node_effects.resized(
            node_effects.clean(node_effects.PRESETS[effect][1]), max(.16, min(1.8, size / 70))))
    left = max(0.0, min(page.width - width, x - width / 2))
    top = max(0.0, min(page.height - height, y - height / 2))
    node = GraphicsNode(kind=NodeKind.TEXT, name=label, text=text, style=style, z_index=top_layer(page) + 1,
                        transform=Transform(x=left, y=top, width=width, height=height))
    session.add_node(node, label="Adicionar texto pronto")
    return node
