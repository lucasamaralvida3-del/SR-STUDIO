"""Excel e PDF só quando forem usados.

``openpyxl`` e ``pypdf`` são grandes e só servem para importar planilhas e montar PDFs. Carregar os
dois ao abrir o SR Studio deixava a abertura mais lenta para todo mundo, todas as vezes.
"""
from __future__ import annotations


def load_workbook(*args, **kwargs):
    from openpyxl import load_workbook as real
    return real(*args, **kwargs)


def PdfReader(*args, **kwargs):  # noqa: N802 - mesmo nome da classe que ele cria
    from pypdf import PdfReader as Real
    return Real(*args, **kwargs)


def PdfWriter(*args, **kwargs):  # noqa: N802
    from pypdf import PdfWriter as Real
    return Real(*args, **kwargs)
