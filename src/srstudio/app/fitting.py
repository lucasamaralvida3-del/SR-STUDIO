"""Telas que cabem em janela pequena: texto que quebra a linha, botão que encurta o nome e imagem do tamanho do lugar dela."""
from __future__ import annotations

import tkinter as tk

SHORTER = {
    "＋ Importar Relatório 782 / Excel": "＋ Importar 782 / Excel",
    "＋ Importar planilha de Promoções": "＋ Importar planilha",
    "▣ Importar modelo PPTX": "▣ Modelo PPTX",
    "✓ Selecionar todos": "✓ Todos",
    "Desmarcar todos": "Nenhum",
    "Gestão Atacado": "Gestão",
    "Gerar cartazes com erro?": "Gerar com erro?",
    "✓ Pré-validar lote": "✓ Validar",
    "Gerar PDF para impressão": "Gerar PDF",
}


def _text(widget) -> str:
    try:
        return str(widget.cget("text"))
    except tk.TclError:
        return ""


def shorten(box, names: dict | None = None) -> None:
    """Quando a linha não cabe em ``box``, os botões trocam para o nome curto; cabendo de novo, voltam."""
    state: dict = {"need": 0, "long": {}}

    def settle(_event=None) -> None:
        width = box.winfo_width()
        if width <= 1:
            return
        if not state["long"]:
            need = box.winfo_reqwidth()
            if need <= width + 1:
                return
            chosen = names or {child: SHORTER[_text(child)] for child in box.winfo_children() if _text(child) in SHORTER}
            state.update(need=need, long={widget: _text(widget) for widget in chosen})
            for widget, short in chosen.items():
                widget.configure(text=short)
        elif width >= state["need"]:
            kept, state["long"] = state["long"], {}
            for widget, text in kept.items():
                if widget.winfo_exists():
                    widget.configure(text=text)
    box.bind("<Configure>", settle, add="+")
    box.after_idle(settle)


def wrap(label, around=None, *, spare: int = 4, least: int = 60) -> None:
    """O texto quebra a linha na largura que houver, em vez de sair cortado."""
    label.configure(justify="left")
    (around or label).bind("<Configure>", lambda event: label.configure(wraplength=max(least, event.width - spare)), add="+")


def room(widget, most: tuple[int, int], *, margin: int = 8, least: int = 60) -> tuple[int, int]:
    """O espaço de verdade para a imagem; antes de a tela aparecer, vale ``most``."""
    size = []
    for limit, real in zip(most, (widget.winfo_width(), widget.winfo_height()), strict=True):
        size.append(limit if real <= 1 else max(least, min(limit, real - margin)))
    return size[0], size[1]


__all__ = ["SHORTER", "room", "shorten", "wrap"]
