"""Pixels de uma imagem do Pillow como lista, nas versões antigas e novas do Pillow."""
from __future__ import annotations


def pixel_list(image) -> list:
    """O mesmo que ``list(image.getdata())``; ``getdata`` sai no Pillow 14 (2027)."""
    flattened = getattr(image, "get_flattened_data", None)
    return list(flattened() if flattened is not None else image.getdata())
