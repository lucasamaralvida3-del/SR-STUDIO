"""Reviewed CISS descriptions: exact family/variant rules, not price-based guesses.

A family requires a known category and brand, an identical explicit package
measure, and a recognized variant. The caller also compares commercial terms.
Unknown qualifiers are never silently discarded.
"""
from __future__ import annotations
import re

MEASURE = re.compile(r"\d+(?:\.\d+)?(?:ML|L|KG|G|MG|UN)")

# Each row is (canonical family, label, exact recognized variants).
# Formulations/lines such as zero, men's, baby, Chocomix and light retain
# separate identities. No product codes, supplier prices or customer data.
RULES = (
    ("AMACIANTE YPE", "FRAGRÂNCIAS", "ACONCHEGO|AMOR|CARINHO|INTENSO|TERNURA|LAVANDA|ERVA DOCE|CAMOMILA|DELICADEZA|ENCANTO"),
    ("DETERGENTE YPE", "FRAGRÂNCIAS", "CAPIM LIMAO|CLEAR|CLEAR CARE|COCO|LIMAO|MACA|NEUTRO"),
    ("LAVA LOUCAS GEO", "FRAGRÂNCIAS", "CLEAR|COCO|NEUTRO|LIMAO|MACA"),
    ("SABONETE FLOR DE YPE", "FRAGRÂNCIAS", "AGUA DE COCO E ALECRIM|FLOR DE BAUNILHA E AMENDOAS|FLOR DE LARANJEIRA E DAMASCO|FLOR DE MACA E FRAMBOESA|FRESIA E PESSEGO|GARDENIA E ARGAN|ROSAS BRANCAS E AVELA"),
    ("SABONETE LUX", "FRAGRÂNCIAS", "BUQUE DE JASMIM|FLOR DE LOTUS|FLOR DE VERBENA|GARDENIA E OLEO DE AMENDOAS|LAVANDA|LIRIO AZUL|ORQUIDEA NEGRA|ROSAS FRANCESAS|ROSAS|JASMIM|CAMOMILA"),
    ("SABONETE PALMOLIVE", "FRAGRÂNCIAS", "ALOE OLIVA|ALOE E OLIVA|ARGILA E EUCALIPTO|CAMELIA E OLEO DE AMENDOAS|CARVAO|FRAMBOESA E TURMALINA|GELEIA REAL E PROTEINA|JASMIM E CACAU|KARITE|LEITE DE ROSAS|MELANCIA E TANGERINA|OLEO DE ARGAN|TANGERINA E ALECRIM|FRESCOR NUTRITIVO|MELANCIA E LICHIA|SENSACAO PURIFICANTE"),
    ("SABONETE ALBANY", "FRAGRÂNCIAS", "AMENDOA AVEIA|CAPIM LIMAO|EXTRATO DE AVEIA|FRUTAS VERMELHAS|JASMIM|LAVANDA DELICADA|LIRIO SELVAGEM|PROTEINA DO LEITE|ROSA AVELUDADA"),
    ("SABONETE PROTEX", "FRAGRÂNCIAS", "AVEIA|CARVAO|ERVA DOCE|FRESH|MACADAMIA|SUAVE|LAVANDA|CAMOMILA|ALOE VERA|BABOSA|ROSAS|JASMIM|COCO"),
    ("SABAO EM PO TIXAN YPE", "FRAGRÂNCIAS", "MACIEZ CX|PRIMAVERA CX"),
    ("REFRESCO EM PO TANG", "SABORES", "ABACAXI|AZUL ESPACIAL|GOIABA|GUARANA|LARANJA|LARANJA DOCINHA|LARANJA E MAMAO|LIMAO|MANGA|MARACUJA|MORANGO|TANGERINA|UVA|UVA INTENSA|JABUTICABA"),
    ("AGUA H2OH", "SABORES", "LIMONETO|LIMAO|CITRUS"),
    ("BEBIDA H2OH", "SABORES", "CITRUS SHRINK|CITRUS|LIMAO|LIMONETO"),
    ("BISCOITO RECHEADO PASSATEMPO", "SABORES", "CHOCOLATE|CHOCOLATE C MORANGO|CHOCOLATE COM MORANGO|MORANGO|LEITE"),
    ("DROPS HALLS SOFT", "SABORES", "CEREJA|EXTRA FORTE|MELANCIA|MENTA|MENTOL|MORANGO"),
    ("DROPS HALLS", "SABORES", "BLUEBERRY|MENTA PRATA"),
    ("CHICLETE TRIDENT", "SABORES", "CANELA|FRESHINTENSE|HERBAL FRESH|HOTELA MENTA|HORTELA MENTA|MELANCIA|MENTA|MORANGO|TUTTI FRUTTI|CEREJA ICE"),
    ("ISOTONICO GATORADE", "SABORES", "BERRY BLUE|FRUTAS CITRICAS|LARANJA|LIMAO|MARACUJA|MORANGO E MARACUJA|TANGERINA|UVA"),
    ("ISOTONICO POWERADE", "SABORES", "ATAQUE|CONTRA ATAQUE|FRUTAS TROPICAIS|LARANJA|LIMAO|MOUNTAIN BLAST|TANGERINA|UVA"),
    ("ICE LEEV", "SABORES", "ABACAXI C HORTELA|ABACAXI COM HORTELA|LIMAO|MACA VERDE|MARACUJA|MELANCIA|MORANGO"),
    ("ENERGETICO EXTRA POWER", "SABORES", "ORIGINAL|MANGO"),
    ("ENERGETICO RED BULL", "SABORES", "AMORA|CEREJA E FRUTAS VERMELHAS|CEREJA E FRUTA VERMELHAS|CERVEJA E FRUTA VERMELHAS|FRUTAS TROPICAIS|MELANCIA|MELAO MARACUJA|MELAO E MARACUJA|MORANGO E PESSEGO|ORIGINAL|POMELO|BLUEBERRY BAUNILHA|SUMMER NECTARINA|UVA|LARANJA|SABORES"),
    ("ENERGETICO RED BULL SUGAR FREE", "SABORES", "ORIGINAL|BLUEBERRY BAUNILHA|SUMMER MACA|SUMMER NECTARINA"),
    ("ENERGETICO MONSTER ULTRA", "SABORES", "ORIGINAL|FIESTA|PARADISE|PEACHY KEEN|VIOLET|WATERMELON|STRAWBERRY"),
    ("ENERGETICO MONSTER JUICE", "SABORES", "DRAGON ICE TEA PESSEGO|THE DOCTOR|KHAOTIC"),
    ("ENERGETICO MONSTER PUNCH", "SABORES", "PACIFIC|PIPELINE|RIO"),
    ("MACARRAO INST SANDELLA", "SABORES", "CARNE|FRANGO|TOMATE|CALAB PICANTE|CARNE C PIMENTA|CARNE TOMATE|COSTELA C PIMENTA|GALINHA|GALINHA CAIPIRA|GALINHA CAIPIRA C PIMENTA"),
    ("ROSQUINHA MABEL", "SABORES", "COCO|LEITE"),
    ("REFRIGERANTE GOLE KIDS", "SABORES", "LARANJA|COLA|GUARANA|MACA|UVA"),
    ("REFRIGERANTE GOLE", "SABORES", "ABACAXI|COLA|GUARANA|LARANJA|LIMAO|MACA|UVA"),
    ("REFRIGERANTE GOLE ZERO", "SABORES", "COLA|GUARANA"),
    ("REFRIGERANTE MINEIRO", "SABORES", "GUARANA|LARANJA|LIMAO|UVA"),
    ("REFRIGERANTE FANTA", "SABORES", "LARANJA|UVA|GUARANA|ORIGINAL"),
    ("REFRIGERANTE SUKITA", "SABORES", "LARANJA|UVA|ORIGINAL"),
    ("SUCO KAPO", "SABORES", "ABACAXI|CAJU|LARANJA|MACA|MARACUJA|MELANCIA|MORANGO|UVA"),
    ("SUCO DEL VALLE", "SABORES", "ABACAXI|CAJU|GOIABA|LARANJA|MANGA|MARACUJA|PESSEGO|UVA|ABACAXI E TANGERINA|LIMONADA CLASSIC|LIMONADA TROPICAL|PINK LIMONADE|MORANGO E PESSEGO"),
    ("SUCO DEL VALLE LIGHT", "SABORES", "PESSEGO|UVA"),
)

def signature(tokens):
    """Return (handled, signature). An unknown variant in a known family stays alone."""
    t = list(tokens)
    if t[:1] == ["REFRIG"]:
        t[0] = "REFRIGERANTE"
    if t[:2] == ["RED", "BULL"]:
        t.insert(0, "ENERGETICO")
    if t[:4] == ["BOLACHA", "PASSA", "TEMPO", "RECH"]:
        t[:4] = ["BISCOITO", "RECHEADO", "PASSATEMPO"]
    if t[:3] == ["SUCO", "DELL", "VALE"]:
        t[:3] = ["SUCO", "DEL", "VALLE"]
    if t[:2] == ["CHICLETE", "TRIDENT"]:
        t = [part for tok in t for part in (("FRUTTI", "5UN") if tok == "FRUTTI5UN" else ("5UN",) if tok in {"5X1"} else (tok,))]
        # _tokens splits 5X1 as one token. No 8G/5UN equivalence assumed.
    if t[:3] == ["ENERGETICO", "RED", "BULL"]:
        t = ["SUGAR FREE" if tok in {"SF", "SUGARFREE"} else tok for tok in t]
        t = " ".join(t).split()
    # Line identifiers are often placed after the measure.
    special = (
        (("ENERGETICO","RED","BULL"), ("SUGAR","FREE"), ("SUGAR","FREE")),
        (("ENERGETICO","MONSTER"), ("ULTRA",), ("ULTRA",)),
        (("ENERGETICO","MONSTER"), ("JUICE",), ("JUICE",)),
        (("ENERGETICO","MONSTER"), ("PUNCH",), ("PUNCH",)),
        (("REFRIGERANTE","GOLE"), ("ZERO",), ("ZERO",)),
        (("SUCO","DEL","VALLE"), ("LIGTH",), ("LIGHT",)),
        (("SUCO","DEL","VALLE"), ("LIGHT",), ("LIGHT",)),
    )
    for prefix, marker, canonical in special:
        if tuple(t[:len(prefix)]) != prefix:
            continue
        for i in range(len(prefix), len(t)):
            if tuple(t[i:i+len(marker)]) == marker:
                t = t[:len(prefix)] + list(canonical) + t[len(prefix):i] + t[i+len(marker):]
                break
        else:
            continue
        break
    for family, label, variants in sorted(RULES, key=lambda r: -len(r[0].split())):
        prefix = family.split()
        if t[:len(prefix)] != prefix:
            continue
        tail = t[len(prefix):]
        measures = [tok for tok in tail if MEASURE.fullmatch(tok)]
        if len(measures) != 1:
            return True, None
        measure = measures[0]
        rest = [tok for tok in tail if tok != measure]
        packaging = ()
        # Only normalize known, equivalent abbreviations; retain real packaging distinctions.
        if family.startswith("ENERGETICO"):
            rest = [tok for tok in rest if tok not in {"LT", "LATA"}]
        elif family.startswith("REFRIGERANTE"):
            # SLEEK and LT refer to cans; PET remains distinct.
            if measure in {"220ML", "310ML"} and family == "REFRIGERANTE FANTA":
                rest = [tok for tok in rest if tok not in {"LT", "LATA", "SLEEK"}]
                packaging = ("LT",)
            elif measure == "2L" or measure == "200ML":
                rest = [tok for tok in rest if tok != "PET"]
            else:
                packaging = tuple(tok for tok in rest if tok in {"LT", "LATA", "PET", "SLEEK"})
                rest = [tok for tok in rest if tok not in {"LT", "LATA", "PET", "SLEEK"}]
        elif family.startswith("SUCO"):
            if family == "SUCO KAPO":
                rest = [tok for tok in rest if tok != "TP"]
            elif measure == "290ML" and family == "SUCO DEL VALLE":
                rest = [tok for tok in rest if tok != "LT"]
                packaging = ("LT",)
            elif measure == "1L" and family == "SUCO DEL VALLE LIGHT":
                rest = [tok for tok in rest if tok != "TP"]
            else:
                packaging = tuple(tok for tok in rest if tok in {"TP", "LT", "PET"})
                rest = [tok for tok in rest if tok not in {"TP", "LT", "PET"}]
        if not rest and family in {"ENERGETICO EXTRA POWER", "ENERGETICO MONSTER ULTRA",
                                    "ENERGETICO RED BULL SUGAR FREE", "REFRIGERANTE FANTA", "REFRIGERANTE SUKITA"}:
            rest = ["ORIGINAL"]
        if " ".join(rest) not in variants.split("|"):
            return True, None
        return True, ((label, tuple(prefix) + packaging + (measure,)), tuple(rest))
    return False, None
