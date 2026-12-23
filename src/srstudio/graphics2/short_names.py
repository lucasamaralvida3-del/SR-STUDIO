"""Nome comprido em espaço pequeno: abrevia o que todo mercado abrevia, só até a letra dar para ler.

Marca, peso, volume e sabor nunca são cortados. O nome do produto na lista e no banco continua inteiro.
"""
from __future__ import annotations

from typing import Callable

LEGIBLE = 12.0  # px na página de 1080: menor que isto some no celular

SHORT = {
    "ACHOCOLATADO": "ACHOC.", "ALMOFADA": "ALMOF.", "AMACIANTE": "AMAC.", "BEBIDA": "BEB.", "BISCOITO": "BISC.", "CHOCOLATE": "CHOC.",
    "CONCENTRADO": "CONC.", "CONDICIONADOR": "COND.", "CONGELADA": "CONG.", "CONGELADO": "CONG.", "DESCARTÁVEL": "DESC.", "DESCARTÁVEIS": "DESC.",
    "DESINFETANTE": "DESINF.", "DESODORANTE": "DESOD.", "DETERGENTE": "DETERG.", "EMBALAGEM": "EMB.", "ENERGÉTICO": "ENERG.",
    "FERMENTADA": "FERM.", "FERMENTADO": "FERM.", "GARRAFA": "GFA.", "HIDRATANTE": "HIDRAT.", "HIGIÊNICO": "HIG.", "INSTANTÂNEO": "INST.",
    "INTEGRAL": "INTEG.", "MACARRÃO": "MAC.", "MULTIUSO": "MULT.", "PACOTE": "PCT", "PARBOILIZADO": "PARB.", "PASTEURIZADO": "PAST.",
    "REFRIGERANTE": "REFRIG.", "RESFRIADA": "RESF.", "RESFRIADO": "RESF.", "RETORNÁVEL": "RET.", "SABONETE": "SAB.", "SANITÁRIA": "SANIT.",
    "SEMIDESNATADO": "SEMI", "SORTIDOS": "SORT.", "SORTIDO": "SORT.", "TEMPERADA": "TEMP.", "TEMPERADO": "TEMP.", "TORRADO": "TORR.",
    "TRADICIONAL": "TRAD.", "UNIDADES": "UN", "VÁCUO": "VÁC.",
}


def shorter(text: str) -> list[str]:
    """O nome inteiro e depois uma palavra abreviada a mais por vez, começando pela que mais economiza."""
    words = text.split()
    found = [text]
    order = sorted((i for i, word in enumerate(words) if word in SHORT), key=lambda i: len(SHORT[words[i]]) - len(words[i]))
    for index in order:
        words[index] = SHORT[words[index]]
        found.append(" ".join(words))
    return found


def fit_legible(text: str, fit: Callable[[str], tuple[list[str], float]]) -> tuple[list[str], float]:
    """``fit(nome)`` devolve (linhas, letra). Abrevia só quando a letra sai pequena, e só o necessário."""
    best = fit(text)
    for name in shorter(text)[1:]:
        if best[1] >= LEGIBLE:
            break
        lines, size = fit(name)
        if size > best[1] * 1.03:
            best = (lines, size)
    return best
