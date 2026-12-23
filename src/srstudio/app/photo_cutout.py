"""O recorte de fotos visto do programa principal: quem tem o reconhecimento é o Estúdio, chamado sem janela."""
from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from srstudio.graphics2 import product_cutout

TIMEOUT = 120.0


@dataclass(frozen=True, slots=True)
class Made:
    path: str
    cut: bool = False
    note: str = ""


def wanted(photo: str | Path) -> bool:
    """Se vale chamar o Estúdio: a opção está ligada e a foto ainda tem fundo."""
    from PIL import Image
    if not product_cutout.wanted():
        return False
    try:
        with Image.open(photo) as image:
            return not product_cutout.already_cut(image)
    except (OSError, ValueError):
        return False  # não é foto: quem guarda avisa


def cut(photo: str | Path, host: Callable[..., dict[str, Any]] | None = None) -> Made:
    """Fora da tela. Se o Estúdio não responder, a foto entra como veio."""
    if host is None:
        from srstudio.mobile.jobs import run_host as host
    with tempfile.TemporaryDirectory(prefix="sr-recorte-") as folder:
        try:
            answer = host({"job": {"kind": "cutout"}, "file": str(photo)}, Path(folder), timeout=TIMEOUT)
        except ValueError:
            answer = {}
    made = str(answer.get("photo") or "")
    if not answer.get("ok") or not made or not Path(made).is_file():
        return Made(str(photo), note="não consegui tirar o fundo; a foto entrou inteira.")
    if answer.get("cut"):
        return Made(made, True, "fundo removido.")
    return Made(made, note=str(answer.get("message") or ""))


__all__ = ["Made", "cut", "wanted"]
