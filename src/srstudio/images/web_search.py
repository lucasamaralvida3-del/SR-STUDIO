"""Pesquisa da foto de um produto no Google Imagens e a foto copiada de volta para o SR Studio.

O caminho é: pesquisar → no navegador, botão direito na foto › "Copiar imagem" → "Colar imagem copiada"
no produto. Nada é baixado sozinho da internet: a pessoa escolhe a foto.
"""
from __future__ import annotations

import re
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

GOOGLE_IMAGES = "https://www.google.com/search?tbm=isch&q="
PASTE_HINT = "Copie uma foto primeiro: no Google Imagens, clique com o botão direito na foto e escolha \"Copiar imagem\"."


def image_search_query(name: str) -> str:
    """Nome do produto como se escreve na busca: sem espaços sobrando nem códigos soltos no começo."""
    text = " ".join(str(name or "").split())
    text = re.sub(r"^\d{4,}\s+", "", text)  # código de barras ou interno colado no nome
    return text


def image_search_url(name: str) -> str:
    query = image_search_query(name)
    if not query:
        raise ValueError("Produto sem nome para pesquisar.")
    return GOOGLE_IMAGES + quote_plus(query)


def open_image_search(name: str, opener=webbrowser.open) -> str:
    """Abre o Google Imagens no navegador já com o nome do produto. Devolve o endereço aberto."""
    url = image_search_url(name)
    opener(url)
    return url


def save_clipboard_image(image, folder: Path | None = None) -> Path:
    """Guarda a foto copiada (uma imagem PIL) num arquivo temporário PNG, pronto para virar foto do produto."""
    if image is None:
        raise ValueError(PASTE_HINT)
    width, height = getattr(image, "size", (0, 0))
    if width < 40 or height < 40:
        raise ValueError("A imagem copiada é pequena demais para um encarte.")
    target_dir = Path(folder or tempfile.gettempdir()) / "sr-studio-colar"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"foto-colada-{int(time.time() * 1000)}.png"
    picture = image if image.mode in ("RGB", "RGBA") else image.convert("RGBA")
    picture.save(target)
    return target


def clipboard_picture(grab=None):
    """A foto que está na área de transferência (ou o primeiro arquivo de imagem copiado), como PIL."""
    from PIL import Image

    if grab is None:
        from PIL import ImageGrab

        grab = ImageGrab.grabclipboard
    try:
        found = grab()
    except (OSError, NotImplementedError):
        return None
    if isinstance(found, list):  # arquivos copiados no Explorer
        for item in found:
            path = Path(str(item))
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"} and path.is_file():
                try:
                    with Image.open(path) as picture:
                        return picture.copy()
                except OSError:
                    continue
        return None
    return found
