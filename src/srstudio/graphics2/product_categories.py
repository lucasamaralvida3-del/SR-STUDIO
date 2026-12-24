from __future__ import annotations

"""Separa os produtos da planilha por categoria, na ordem dos encartes grandes.

A cesta básica abre e continua com o resto da mercearia; depois vêm higiene,
limpeza e bebidas, e por último os setores de frescos e utilidades. Quando a
planilha traz a seção do produto, ela vale mais do que o nome.
"""

import re
import unicodedata
from functools import lru_cache
from typing import Any, Callable

CATEGORIES: dict[str, str] = {
    "cesta": "Cesta básica", "higiene": "Higiene", "limpeza": "Limpeza", "bebidas": "Bebidas",
    "frios": "Frios e laticínios", "acougue": "Açougue", "hortifruti": "Hortifruti", "padaria": "Padaria",
    "casa": "Casa e utilidades",
}
MIXED_LABEL = "Outras ofertas"
MIN_GROUP = 6  # menos que isso deixa a página vazia: junta com o setor mais parecido

# Nome curto para páginas com mais de um setor: "Açougue e frios".
_SHORT = {"cesta": "Mercearia", "higiene": "Higiene", "limpeza": "Limpeza", "bebidas": "Bebidas", "frios": "Frios",
          "acougue": "Açougue", "hortifruti": "Hortifruti", "padaria": "Padaria", "casa": "Casa"}
# Quanto dois setores combinam na mesma página (0 = nada a ver).
_AFFINITY = {frozenset(pair): value for value, pairs in {
    3: (("higiene", "limpeza"), ("frios", "acougue"), ("frios", "padaria")),
    2: (("casa", "limpeza"), ("acougue", "hortifruti"), ("frios", "hortifruti"), ("padaria", "cesta"), ("bebidas", "cesta")),
    1: (("casa", "higiene"), ("casa", "cesta"), ("frios", "cesta"), ("hortifruti", "cesta"), ("padaria", "hortifruti"),
        ("padaria", "acougue"), ("padaria", "bebidas"), ("bebidas", "frios"), ("bebidas", "acougue")),
}.items() for pair in pairs}

# Ordem da cesta: o que todo mundo procura primeiro abre o encarte.
_STAPLES = ("arroz", "feijao", "acucar", "oleo", "cafe", "leite", "macarrao", "farinha", "flocao", "fuba", "sal",
            "extrato", "molho de tomate", "creme de leite", "milho", "ervilha", "seleta", "sardinha", "atum",
            "margarina", "ovo", "achocolatado", "bolacha", "biscoito", "maionese", "vinagre", "azeite", "tempero",
            "caldo")

# (categoria, expressão). A primeira que combinar decide: o específico vem antes.
_RULES: tuple[tuple[str, str], ...] = (
    # nomes que enganam pela primeira palavra
    ("casa", r"racao|quatree|base bolo|kit talheres|talheres|toalha (banhao|de piso)|pazinha|garrafao termolar|petisco (pet|cao|gato)|areia (sanitaria|gato)|copo|caneca|garrafa termica|garrafa termolar|garrafao termic\w*"
             r"|caixa termica|carvao|gelo|acendedor|lampada|pilha|filtro de papel|papel (aluminio|filme|manteiga)|aluminio"
             r"|assadeira|panela|cuscuzeiro|liquidificador|ventilador|mixer|processador|organizador|cabide|calca|calcados"
             r"|chinelo|sandalia|tenis|bota|botina|meias?|kit meias?|manta|tapete|toalha (de )?(mesa|banho|rosto)|toalha"
             r" (altenburg|avulsa)|jogo|prato|porta|balde|necessaire|kit necessaire|cumbuca|espeto (bambu|inox)|gas"),
    ("limpeza", r"sabao|amaciante|base amaciante|detergente|desinfetante|agua sanitaria|alvejante|limpador|limpa"
                r"|limp|lava ?(roupas?|loucas?)|multiuso|veja|cera|lustra|esponja|la de aco|bombril|pano|rodo|vassoura|vass"
                r"|mop|luva|saco (de |para |p )?lixo|soda (caustica|sol)|soda|alcool|inseticida|odorizador|odor|purificador"
                r"|aromatizante|difusor|pedra (sanitaria|politriz)|pedra|percarbonato|percabonato|tira manchas?|tuff|saponaceo"
                r"|silicone|gel (limpador|newcar)|papel toalha|toalha (de )?papel|saco alvejado|pasta brilho|oleo para fazer sabao|pa de lixo|escova (de )?(roupa|sanitaria)"
                r"|agua de passar"),
    ("higiene", r"papel hig\w*|creme dental|colgate|gel dental|pasta dental|escova dental|escova dentil|escova|fio dental|enxaguante"
                r"|sabonete|shampoo|xampu|condicionador|creme (capilar|de pentear|para pentear|pentear|finalizador|corporal|hidratante|skala|elseve)"
                r"|mousse (de )?limpeza facial|tenys pe|desodorante|absorvente|abs|protetor (diario|solar)|protetor|anasol|fralda|lenco|lencos|toalha umedecida"
                r"|hastes?|cotonete|algodao|hidratante|body|talco|aparelho|barbear|prestobarba|grisway|banheira"
                r"|kit (protetor|tresemme|elseve|pantene|shampoo|sh|seda|dove|skala|higiene|desodorante)|gel seduction|gel|prudence|preservativo|tintura"
                r"|coloracao|acetona|esmalte|mascara capilar|kolene|oleo (corporal|capilar)"),
    ("frios", r"big chicken|chicken|pizza(?! (caseira|sr))|sanduiche congelado|waffle|dadinho batata|pao de queijo congelado|batata palito"),
    ("padaria", r"mini salgados|cuscuz recheado|mingau no pote|pao de (queijo|batata|mel)|pao frances|pao (caseiro|doce|sirio|ovo|de forma|hamburguer|hot)|pao|paes|paozinho"
                r"|bolo(?! .*mistura)|bolinho|rosca|sequilhos|sonho|donuts|torta|quiche|churros|broa|chippa|salgado|coxinha de|enroladinho"
                r"|pastelzinho|lanche|sanduiche|hamburguer artesanal|pizza|milk shake|milk|cappuccino expres\w*|expresso|cafe expresso"
                r"|omelete|pudim|mousse|rabanada|brownie|bomba|bombocado|queijadinha|casadinho|beliscao|cueca virada|amor perfeito"
                r"|biscoito (de )?(queijo|nhoque|carolina|fino|caseiro|da vovo|vovo)|brusqueta|cocada|dadinho|pamonha|tapioca de"
                r"|panetone|chocotone|biscoito nhoque|bolacha (de )?(nata|araruta)|sobremesa|waffle|pao de alho|rosquinha de pinga"),
    ("bebidas", r"cerveja|cerveha|chopp|refrigerante|refresco|refri|coca|coca cola|suco|nectar|agua (mineral|com gas|de coco|tonica|c gas|s gas)"
                r"|agua|pinga|energetico|isotonico|gatorade|vinho|whisky|vodka|aguardente|cachaca|campari|aperol|conhaque|rum|gin"
                r"|champanhe|espumante|sidra|beb|bebida (vodka|sidra|campari|aguardente|alcoolica|mista|energetica|ice|whisky)"
                r"|kit coca|dual pack|dual|garrafao|cha (gelado|matte)|licor|tequila"),
    ("frios", r"mussarela|queijo|presunto|apresuntado|mortadela|salame|salaminho|salamitos|peito de peru|polenghi|requeijao"
              r"|manteiga|iogurte|bebida lactea|beb lactea|danone|petit|leite fermentado|yakult|creme de ricota|ricota|nata"
              r"|massa (para |p )?(pastel|lasanha)(?! cristal)|lasanha|pizza congelada|batata (palito|palha|bem|mccain|noisette|smile|congelada)"
              r"|hamburguer|empanado|steak|nuggets|aneis|acai|sorvete|picole|rondelli|pao de queijo congelado|miudos de batata|chicken"),
    ("acougue", r"incope|inc pescados|acem|alcatra|almondega|asa|bacon|barriga|bife|bifao|bisteca|bucho|carne|contra ?file|coracao|costela|costelinha"
                r"|coxa|coxao|coxinha|cupim|dobradinha|espeto|figado|file|filezinho|frango|galeto|jerked|lagarto|linguica|lingueca"
                r"|linguca|lombo|maca (do|de) peito|maminha|meio da asa|miudos|mocoto|moela|musculo|orelha|paleta|panceta|patinho|pe de"
                r"|pe|peito|pernil|pescoco|picanha|ponta|posta|pururuca|rabada|rabo|salsicha|sambiquira|sobrecoxa|suan|tulipa"
                r"|peixe|peixinho|camarao|tilapia|bacalhau|surubim|piramutaba|cascudo|anéis de lula|lula|ingrediente\w* para paella"
                r"|engredientes"),
    ("hortifruti", r"abacate|abacaxi|abobora|abobrinha|acelga|alface|alho (?!em po|frito)|alho|ameixa|banana|batata (doce|inglesa|lavada|salsa)"
                   r"|batata|berinjela|beterraba|brocolis|caqui|cara|cebola|cenoura|chuchu|coco (verde|seco)|couve|goiaba|guariroba|inhame"
                   r"|jilo|kiwi|laranja|limao|maca|mamao|mandioca|manga|maracuja|maxixe|melancia|melao|mexerica|milho (verde )?(espiga|bandeja)"
                   r"|milho verde (espiga|bandeja|bdj)|morango|nectarina|pepino|pequi|pera|pessego(?! calda| em calda| gb)|pimentao|pinha|pitaya"
                   r"|quiabo|repolho|rucula|saco de laranja|tomate|tomatinho|uva(?! passas?)|vagem"),
)
# O que sobra destes nomes é mercearia mesmo quando a palavra inicial é de outro setor.
_PANTRY = re.compile(
    r"^(?!oleo para fazer sabao|mingau no pote)(leite (condensado|em po|uht|integral|desnatado|semi\w*)|leite(?! (fermentado|de rosas))|creme de (leite|avela|amendoim)|milho (verde )?(sh|lata|sache|quero|minas"
    r"|fugini|predilecta|bonare|p(ara)? pipoca|de pipoca)|milho para|uva passas?|pessego (calda|em calda|caldas|gb)|batata palha"
    r"|pessego caldas?|palmito|azeitona|molho|extrato|tomate pelado|massa (para|p) tapioca|massa (para )?lasanha cristal"
    r"|mistura|sal|acucar|coco ralado|leite de coco|farinha|cafe(?! expres)|cappuccino (nescafe|3|tres)|capuccino|cappuccino sache"
    r"|rosquinha|pacoquinha|banha|carne (de )?soja|sardinha|atum|caldo|tempero|ovo de codorna|ovos?\b|pao de mel industrial"
    r"|torrada|biscoito(?! (de )?(queijo|nhoque|carolina|fino|caseiro|da vovo|vovo))|bolacha(?! (de )?(nata|araruta))|pimenta"
    r"|doce|goiabada|alho (em po|frito)|bombo(m|ns)|caixa (de )?bombo(m|ns)|caixinha|chocolate|macarrao|oleo (de )?(soja|milho|girassol|misto|composto|abc)"
    r"|oleo|margarina|cereal|granola|mucilon|mingau|gelatina|polvilho|tapioca(?! de)|canjica|flocao|fuba|feijao|arroz)\b")

_SECTIONS = (
    ("higiene", r"higiene|perfumaria|beleza|cosmetic"), ("limpeza", r"limpeza|lavanderia"),
    ("bebidas", r"bebida|cerveja|adega|vinho"), ("acougue", r"acougue|carne|aves|peixaria|pescado|suino|bovino"),
    ("hortifruti", r"horti|fruta|verdura|legume|flv"), ("padaria", r"padaria|confeitaria|panificacao|rotisseria|lanchonete"),
    ("frios", r"frio|laticinio|lacteo|congelado|resfriado|fatiado"),
    ("casa", r"bazar|utilidade|pet|casa|vestuario|eletro"), ("cesta", r"mercearia|cesta|alimento|commodit|matinal|enlatado|doce"),
)


def _plain(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


_COMPILED = tuple((category, re.compile(rf"^(?:{pattern})\b")) for category, pattern in _RULES)


@lru_cache(maxsize=8192)
def category_of_name(name: str) -> str:
    text = _plain(name)
    if _PANTRY.match(text):
        return "cesta"
    return next((category for category, pattern in _COMPILED if pattern.match(text)), "cesta")


def category_of(product: dict[str, Any]) -> str:
    section = _plain(" ".join(str(product.get(key) or "") for key in (
        "category", "department", "department_name", "section", "segment")))
    found = [category for category, pattern in _SECTIONS if section and re.search(rf"\b(?:{pattern})", section)]
    if len(found) == 1:  # "HIGIENE E LIMPEZA" não decide sozinho: aí vale o nome
        return found[0]
    return category_of_name(str(product.get("name") or product.get("original_name") or product.get("display_name") or ""))


def _staple_rank(product: dict[str, Any]) -> int:
    text = _plain(product.get("name") or product.get("original_name") or product.get("display_name"))
    if re.match(r"leite (condensado|de coco)|farinha lactea", text):
        return len(_STAPLES) - 10
    matches = [(len(word), index) for index, word in enumerate(_STAPLES) if re.match(rf"{word}s?\b", text)]
    return max(matches)[1] if matches else len(_STAPLES)


def split_by_category(products: list[dict[str, Any]], ids: list[str]) -> list[dict[str, Any]]:
    """[{"category", "label", "ids", "of"}] na ordem dos encartes.

    Setor com poucos produtos se junta ao mais parecido, para nenhuma página sair vazia.
    """
    by_id = {str(p.get("id") or p.get("product_id") or ""): p for p in products}
    groups: dict[str, list[str]] = {key: [] for key in CATEGORIES}
    for code in ids:
        groups[category_of(by_id.get(code) or {})].append(code)
    groups["cesta"].sort(key=lambda code: _staple_rank(by_id.get(code) or {}))
    order = list(CATEGORIES)
    found = [{key: codes} for key, codes in groups.items() if codes]

    def size(group: dict[str, list[str]]) -> int:
        return sum(map(len, group.values()))

    def affinity(one: dict[str, list[str]], other: dict[str, list[str]]) -> int:
        return max(_AFFINITY.get(frozenset((a, b)), 0) for a in one for b in other)

    while len(found) > 1 and size(small := min(found, key=size)) < MIN_GROUP:
        others = [group for group in found if group is not small]
        # O mais parecido; no empate, o menor, para não empurrar tudo para um setor só.
        partner = max(others, key=lambda group: (affinity(small, group), -size(group)))
        partner.update(small)
        found = others
    found.sort(key=lambda group: order.index(max(group, key=lambda key: len(group[key]))))
    result = []
    for group in found:
        # O maior setor abre; os menores completam o fim, juntos na mesma página.
        keys = sorted(group, key=lambda key: (-len(group[key]), order.index(key)))
        result.append({"category": keys[0] if len(keys) == 1 else "misto", "label": mixed_label(keys),
                       "ids": [code for key in keys for code in group[key]],
                       "of": {code: key for key in keys for code in group[key]}})
    return result


def mixed_label(keys: list[str]) -> str:
    """"Açougue e frios"; com muitos setores juntos, "Outras ofertas"."""
    if len(keys) == 1:
        return CATEGORIES[keys[0]]
    if len(keys) > 3:
        return MIXED_LABEL
    names = [_SHORT[key] if index == 0 else _SHORT[key].lower() for index, key in enumerate(keys)]
    return ", ".join(names[:-1]) + f" e {names[-1]}"


def label_pages(pages: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    """Nome da página: "Cesta básica", "Cesta básica · continuação", "... · continuação 2"."""
    for index, page in enumerate(pages):
        suffix = "" if index == 0 else " · continuação" + (f" {index}" if index > 1 else "")
        page["label"] = f"{label}{suffix}"
    return pages


def page_name(index: int, planned: dict[str, Any]) -> str:
    label = str(planned.get("label") or "")
    return f"{index} · {label}" if label else f"Encarte {index}"


def plan_by_category(groups: list[dict[str, Any]], featured: set[str], planner: Callable) -> list[dict[str, Any]]:
    """Aplica o planejador do modelo dentro de cada grupo e dá a cada página o nome do que ela tem."""
    pages: list[dict[str, Any]] = []
    for group in groups:
        ordinary = [code for code in group["ids"] if code not in featured]
        starred = [code for code in group["ids"] if code in featured]
        planned, of = planner(ordinary, starred), group.get("of") or {}
        named: dict[str, list[dict[str, Any]]] = {}
        for page in planned:
            keys = list(dict.fromkeys(of[code] for code in page["product_ids"] if code in of))
            named.setdefault(mixed_label(keys) if keys else group["label"], []).append(page)
        for label, same in named.items():
            label_pages(same, label)
        pages += planned
    return pages


COVER_PRODUCTS = 8
COVER_ORIGINAL = {"side": 8, "edge": 8, "peek": 8, "low": 8, "corner": 3}  # quantas ofertas tem a capa com personagem no PPTX original


def original_pages(ordinary: list[str], featured: list[str] = (), *, cover: str = "", more: bool = False) -> list[dict[str, Any]]:
    """Mesma divisão do modelo original, em formato de plano.

    ``cover``: a primeira página divide o espaço com o personagem e tem sempre a quantidade da capa original
    (``COVER_ORIGINAL``), mesmo que o encarte ganhe uma página: antes ela mudava conforme o total de produtos e
    de individuais. Só um encarte pequeno, que cabe inteiro em uma página, junta tudo na capa. ``more`` avisa que
    há outras páginas além destas (os outros setores).
    """
    from .auto_promotion import _layout, _page_sizes
    pages = [{"mode": "individual", "count": 1, "product_ids": [code], "featured": True} for code in featured]
    offset = 0
    sizes = _page_sizes(len(ordinary))
    first = COVER_ORIGINAL.get(cover, 0)
    left = len(ordinary) - first
    if first and left > 0:
        # Ao lado do personagem cabem 9 ou 10 sem aperto; no canto, passar de 3 só quando não há outra página.
        together = left < 3 if cover in ("side", "edge", "peek", "low") else len(ordinary) <= COVER_PRODUCTS and not featured and not more
        if not together:
            sizes = [first, *_page_sizes(left)]
    for size in sizes:
        pages.append({"mode": _layout(size), "count": size, "product_ids": ordinary[offset:offset + size],
                      "featured": False})
        offset += size
    return pages
