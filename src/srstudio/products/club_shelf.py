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
    text = re.sub(r"^v (?=\w)", "", _plain(name))  # no CISS, "V BANANA" é a verdura
    if not text:
        return GENERAL
    two = " ".join(text.split()[:2])
    start = two if two in _SHORT else text.split()[0]
    text = _SHORT.get(start, start) + text[len(start):]
    return next((shelf for shelf, pattern in _COMPILED if pattern.match(text)), "") or _SECTOR.get(category_of_name(text), GENERAL)


__all__ = ["GENERAL", "LOOSE", "shelf_of"]
