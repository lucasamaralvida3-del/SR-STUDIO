"""Em que categoria do aplicativo o produto aparece, pelo nome (Beta 2.13).

Parte da separação por setor do Estúdio e vai um passo além onde o Clube separa mais: cerveja de refrigerante, congelado de frios, ração de pet.
"""
from __future__ import annotations

import re

from srstudio.graphics2.product_categories import _plain, category_of_name

GENERAL = "Promoções"
LOOSE = frozenset(("Promoções", "Pra Você", "Especial", "Cashback"))  # não dizem o que o produto é

_FIRST: tuple[tuple[str, str], ...] = tuple((shelf, rf"^(?:{pattern})\b") for shelf, pattern in (
    ("Ração", r"racao|rac|quatree|pedigree|whiskas|golden (gatos?|caes|cao)|dog chow|cat chow|friskies|special (dog|cat)"),
    ("Pet Shop", r"petisco (pet|cao|caes|gatos?)|areia (sanitaria|gatos?|higienica)|tapete higienico|bifinho|coleira|sache (cao|caes|gatos?)|shampoo (pet|cao|caes)|antipulgas|bebedouro pet|comedouro"),
    ("Baby / Infantil", r"fraldas? (?!geriatrica)|mucilon|mamadeira|chupeta|papinha|formula infantil|leite nan|nan|aptamil|nestogeno|ninho fases|lencos? umedecidos?|toalha umedecida|pomada (assadura|bepantol)"),
    ("Bebidas Alcoólicas", r"cerveja|cerveha|cerv|chopp|vinho|whisky|whiskey|vodka|pinga|aguardente|cachaca|campari|aperol|conhaque|rum|gin|champanhe|champagne|espumante|sidra|licor|tequila|vermouth|catuaba|jurupinga"
                           r"|skol|brahma|heineken|budweiser|amstel|itaipava|corona|stella( artois)?|spaten|eisenbahn|michelob|imperio|petra|crystal|bohemia|original \d+|antarctica (?!guarana)|smirnoff|ice (?!cream)|beats|askov|51"
                           r"|velho barreiro|dreher|red label|black label|jack daniels|beb(ida)? (vodka|sidra|campari|aguardente|alcoolica|mista|ice|whisky|gin)"),
    ("Bebidas", r"refrigerante|refri|coca|pepsi|guarana|fanta|sprite|kuat|sukita|schweppes|h2oh|red bull|monster|tnt|baly|del valle|gatorade|powerade|agua (?!sanitaria|oxigenada|de passar|micelar)|suco|nectar|energetico|cha (gelado|mate|matte)|mate leao"),
    ("Churrasco", r"carvao|acendedor|sal grosso|pao de alho|espeto|espetinho|farofa|chimichurri|briquete|grelha|churrasqueira"),
    ("Ilha de Congelados", r"sorvete|picole|acai|nuggets?|empanado|steak|hamburguer|lasanha|pizza|batata (palito|mccain|noisette|smile|congelada|bem|pre frita)|pao de queijo congelado|polpa|big chicken|chicken|aneis"
                           r"|waffle|escondidinho|sanduiche congelado|hot pocket"),
    ("Material Escolar", r"caderno|lapis|caneta|borracha escolar|apontador|cola (branca|bastao)|mochila|estojo|giz|tinta guache|papel (sulfite|a4|chamex)|agenda|marca texto|tesoura escolar"),
    ("Eletro Eletrônicos", r"lampada|pilhas?|liquidificador|ventilador|mixer|processador|batedeira|sanduicheira|air ?fryer|fritadeira eletrica|cafeteira|ferro (de )?passar|chaleira eletrica|carregador|cabo usb|fone|extensao eletrica"),
    ("Roupas / Calçados", r"calcas?|calcados?|chinelo|sandalia|tenis|botas?|botina|meias?|kit meias?|camisas?|camisetas?|bermuda|cueca(?! virada)|calcinha|sutia|havaianas"),
    ("Utensílios Domésticos", r"copos?|canecas?|pratos?|panelas?|assadeira|cuscuzeiro|talheres|kit talheres|garrafa(o)? term\w*|caixa termica|jarra|tacas?|travessa|pote plastico|potes?|frigideira|faca|colher|bacia|escorredor|abridor|cumbuca"),
    ("Sobremesa", r"gelatina|pudim (?!sr)|flan|goiabada|doce|sobremesa|chantilly|granulado|cobertura (?!lasanha)|bombo(m|ns)|caixa (de )?bombo(m|ns)|chocolate|barra (de )?chocolate|pacoca|pacoquinha|marshmallow"),
    ("Mercearia", r"ovos?|tempero|molho|sardinha|atum"),
))
_SECTOR = {"cesta": "Mercearia", "higiene": "Higiene", "limpeza": "Limpeza", "bebidas": "Bebidas", "frios": "Frios", "acougue": "Açougue", "hortifruti": "Hortifruti", "padaria": "Padaria", "casa": "Utilidades"}
_SHORT = {"sab": "sabonete", "des": "desodorante", "desod": "desodorante", "det": "detergente", "sh": "shampoo", "shamp": "shampoo", "cond": "condicionador", "desinf": "desinfetante", "amac": "amaciante",
          "refrig": "refrigerante", "ling": "linguica", "iog": "iogurte", "qjo": "queijo", "mort": "mortadela", "pres": "presunto", "fgo": "frango", "energ": "energetico", "sorv": "sorvete", "hamb": "hamburguer",
          "bisc": "biscoito", "achoc": "achocolatado", "choc": "chocolate", "mac": "macarrao", "sab po": "sabao em po", "cr dental": "creme dental", "pap hig": "papel higienico", "ap barbear": "aparelho",
          "agua oxigenada": "acetona", "cr leite": "creme de leite", "beb lactea": "bebida lactea"}
_COMPILED = tuple((shelf, re.compile(pattern)) for shelf, pattern in _FIRST)


def shelf_of(name: str) -> str:
    """A categoria do aplicativo para este nome. Sem nome, a geral."""
    text = re.sub(r"^[vap] (?=[a-z]{3})", "", _plain(name))  # no CISS, "V BANANA" é a verdura e "A ASA FRANGO" é do açougue
    if not text:
        return GENERAL
    two = " ".join(text.split()[:2])
    start = two if two in _SHORT else text.split()[0]
    text = _SHORT.get(start, start) + text[len(start):]
    return next((shelf for shelf, pattern in _COMPILED if pattern.match(text)), "") or _SECTOR.get(category_of_name(text), GENERAL)


# Pedido de 31/12/2026: nestes setores o nome no Clube termina em KG ou UN, para o cliente saber de que é o preço.
SOLD_BY = frozenset(("Açougue", "Hortifruti", "Padaria"))
_UNIT = {"KG": "KG", "QUILO": "KG", "KILO": "KG", "UN": "UN", "UND": "UN", "UNID": "UN", "UNIDADE": "UN", "CADA": "UN"}


def needs_unit(name: str, by_weight: bool, carousel: str = "") -> bool:
    """Carne, verdura, padaria e tudo o que é vendido por quilo."""
    return by_weight or carousel in SOLD_BY or shelf_of(name) in SOLD_BY


def said_units(name: str) -> set[str]:
    """As unidades de venda escritas no nome. Em "PACOTE 1 KG" e "C/ 10 UN" o número diz o tamanho, não como é vendido."""
    words = str(name or "").upper().split()
    found = {_UNIT[word] for index, word in enumerate(words) if word in _UNIT and not (index and re.search(r"\d$", words[index - 1]))}
    return found or ({"UN"} if words and _UNIT.get(words[-1]) == "UN" else set())  # "C/ 10 UN" já termina em UN


def with_unit(name: str, by_weight: bool, carousel: str = "", most: int = 60) -> str:
    """O nome com KG ou UN no fim, quando o setor pede. A unidade errada sai."""
    name = " ".join(str(name or "").upper().split())
    if not name or not needs_unit(name, by_weight, carousel):
        return name
    unit = "KG" if by_weight else "UN"
    if said_units(name) == {unit}:
        return name
    words = name.split()
    kept = [word for index, word in enumerate(words) if word not in _UNIT or index and re.search(r"\d$", words[index - 1])]
    return f"{' '.join(kept)[:most - 3].strip()} {unit}".strip()


__all__ = ["GENERAL", "LOOSE", "SOLD_BY", "needs_unit", "said_units", "shelf_of", "with_unit"]
