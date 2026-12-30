"""Telas que cabem em janela pequena: texto que quebra a linha, botão que encurta o nome e imagem do tamanho do lugar dela."""
from __future__ import annotations

import tkinter as tk
from time import monotonic

STEADY = 3  # folga, em pontos: menos que isto não vale refazer a linha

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
    """O texto quebra a linha na largura que houver, em vez de sair cortado.

    A quebra só muda quando faz diferença. Seguindo cada ponto, o texto mudava a largura da coluna, que mudava o texto, sem parar:
    na janela com 1270 de largura o Cartaz manual gastava processador à toa e podia travar ao abrir outra janela por cima.
    Com vários textos na mesma coluna isso ainda acontecia entre eles (a Central travou assim na 2.01): a largura que acabou de não caber não é
    tentada de novo na mesma hora.
    """
    label.configure(justify="left")
    now, failed = [0], [0, 0.0]

    def follow(event) -> None:
        wanted = max(least, event.width - spare)
        if now[0] > max(least, event.width - 2):
            failed[:] = now[0], monotonic()
        elif failed[0] and wanted >= failed[0] - STEADY and monotonic() - failed[1] < 1:
            return
        if now[0] > max(least, event.width - 2) or wanted > now[0] + STEADY:  # não cabe mais, ou sobrou lugar de verdade
            now[0] = wanted
            label.configure(wraplength=wanted)
    (around or label).bind("<Configure>", follow, add="+")


def room(widget, most: tuple[int, int], *, margin: int = 8, least: int = 60) -> tuple[int, int]:
    """O espaço de verdade para a imagem; antes de a tela aparecer, vale ``most``."""
    size = []
    for limit, real in zip(most, (widget.winfo_width(), widget.winfo_height()), strict=True):
        size.append(limit if real <= 1 else max(least, min(limit, real - margin)))
    return size[0], size[1]


__all__ = ["SHORTER", "room", "shorten", "wrap"]
