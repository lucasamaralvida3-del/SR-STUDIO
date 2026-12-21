"""Validade da oferta: avisa quando ela já terminou ou termina hoje (Beta 1.14)."""
from __future__ import annotations

from datetime import date


def validity_end(text: str) -> date | None:
    """O último dia da oferta ("18/12 a 20/12/2026" → 20/12/2026), ou None se não der para ler."""
    if not str(text or "").strip():
        return None
    from srstudio.mobile.catalog import validity_bounds

    try:
        bounds = validity_bounds(str(text))
    except (ValueError, TypeError, AttributeError):
        return None
    return bounds[1] if bounds else None


def validity_note(text: str, today: date | None = None) -> str:
    """Frase para o aviso; vazia quando a validade está em dia ou não dá para ler."""
    end = validity_end(text)
    if end is None:
        return ""
    today = today or date.today()
    if end < today:
        return f"A validade terminou em {end:%d/%m/%Y}."
    if end == today:
        return f"A validade termina hoje ({end:%d/%m})."
    return ""


def is_over(text: str, today: date | None = None) -> bool:
    end = validity_end(text)
    return end is not None and end < (today or date.today())
