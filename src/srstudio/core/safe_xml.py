"""Leitura do XML que vem dentro de PowerPoint e Excel de fora.

Arquivo do Office nunca traz DOCTYPE. Quem traz quer declarar entidades: umas crescem até acabar com a memória, outras
apontam para arquivos do computador. Aqui esse arquivo é recusado antes de ser lido, e um XML grande demais também.
"""
from __future__ import annotations

import codecs
import re
from typing import Any
from xml.etree import ElementTree

LARGEST = 80 * 1024 * 1024
_DOCTYPE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class UnsafeXml(ElementTree.ParseError):
    """É um ``ParseError``: quem já trata arquivo estragado trata este do mesmo jeito."""


def _checked(data: bytes | str) -> bytes:
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    if len(raw) > LARGEST:
        raise UnsafeXml("O arquivo tem uma parte grande demais para ser lida.")
    plain = raw
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) or b"\x00" in raw[:8]:  # UTF-16 e UTF-32 esconderiam a palavra
        plain = raw.replace(b"\x00", b"")
    if _DOCTYPE.search(plain):
        raise UnsafeXml("O arquivo tem uma declaração que o Office não usa e não foi aberto.")
    return raw


def fromstring(data: bytes | str) -> ElementTree.Element:
    return ElementTree.fromstring(_checked(data))


def lxml_fromstring(data: bytes | str) -> Any:
    """Para quem precisa do lxml: sem entidades, sem rede e sem DTD."""
    from lxml import etree
    return etree.fromstring(_checked(data), etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))


__all__ = ["LARGEST", "UnsafeXml", "fromstring", "lxml_fromstring"]
