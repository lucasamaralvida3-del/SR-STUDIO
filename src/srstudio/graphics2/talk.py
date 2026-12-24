"""Pedidos escritos ou falados: "destaca a picanha, tira o fígado e muda o fundo para churrasco".

Roda no próprio computador, sem internet. Entende pedidos diretos sobre o encarte e
usa os mesmos comandos dos botões, então cada coisa feita aqui se desfaz igual.
Na dúvida entre dois produtos, pergunta; nunca escolhe sozinho.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from srstudio.images.association import strip_accents

from .layout_swap import _filled

EXAMPLES = ("destaca a picanha", "muda o fundo para churrasco", "tira o fígado", "picanha a 49,90", "leva o bacon para a página 2",
            "troca a costela pela maminha", "aumenta a foto do frango", "desfazer")

_NOISE = {"o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "no", "na", "em", "para", "pra", "pro", "por", "produto", "oferta", "item",
          "essa", "esse", "aquele", "aquela", "ai", "la", "por favor", "favor", "encarte", "kg", "com", "e"}
_VERBS = (r"destac\w+|coloc\w+|p[oõ]e|poe|ponha|bota\w*|adicion\w+|inclu\w+|acrescent\w+|tir\w+|remov\w+|exclu\w+|apag\w+|delet\w+|mud\w+|troc\w+|substitu\w+"
          r"|lev\w+|mov\w+|pass\w+|mand\w+|aument\w+|diminu\w+|reduz\w+|desfa\w+|volt\w+|refa\w+|export\w+|salv\w+|ger\w+|confer\w+|duplic\w+|vai|va|abr\w+|mostr\w+|use|usa|deix\w+|suger\w+|atualiz\w+")
_SPLIT = re.compile(rf"\s*(?:[;\n]+|\.\s+|,\s*(?:e\s+)?(?=(?:{_VERBS})\b)|,\s+(?!\d)(?:e\s+)?|\be\s+(?:depois\s+)?(?=(?:{_VERBS})\b)|\bdepois\s+(?=(?:{_VERBS})\b))\s*")
_PRICE = re.compile(r"(?:r\$\s*)?(\d{1,3}(?:\.\d{3})+(?!\d)|\d{1,5})(?:[.,](\d{1,2})(?!\d))?(?:\s*reais)?(?:\s*e\s*(\d{1,2})(?:\s*centavos)?)?")
_PAGE = re.compile(r"\b(?:para |pra |na |da |a )?(?:a |o )?p[aá]gina\s*(\d{1,2}|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez)\b")
_NUMBERS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10}


def plain(text: object) -> str:
    return " ".join(strip_accents(str(text or "")).lower().replace("“", '"').replace("”", '"').split())


@dataclass(slots=True)
class Step:
    """``commands`` são os do estúdio; ``action`` é algo que a janela abre (exportar, conferir)."""

    request: str
    commands: list[dict[str, Any]] = field(default_factory=list)
    action: str = ""
    error: str = ""
    choices: list[dict[str, str]] = field(default_factory=list)


class _Ask(Exception):
    def __init__(self, message: str, choices: list[dict[str, str]] = ()) -> None:
        super().__init__(message)
        self.choices = list(choices)


# --------------------------------------------------------------------------
# Produtos e campanhas pelo nome
# --------------------------------------------------------------------------
def _words(text: str) -> list[str]:
    text = plain(text)
    for unit, spoken in (("ml", "ml|mls"), ("l", "litros?|lts?|l"), ("kg", "quilos?|kgs?|kg"), ("g", "gramas?|grs?|g")):  # "2 litros" é o "2L" da planilha
        text = re.sub(rf"(\d)\s*(?:{spoken})\b", rf"\1{unit}", text)
    return [word for word in re.findall(r"[a-z0-9]+", text) if word not in _NOISE]


def _close(word: str, other: str) -> float:
    if word == other:
        return 1.0
    if len(word) >= 3 and (other.startswith(word) or word.startswith(other) and len(other) >= 4):
        return .93
    if len(word) >= 4 and len(other) >= 4:
        ratio = SequenceMatcher(None, word, other, autojunk=False).ratio()
        return ratio if ratio >= .8 else 0.0
    return 0.0


def _score(wanted: list[str], name: str) -> float:
    """1 = todas as palavras pedidas estão no nome. Plural e letra trocada contam quase inteiro."""
    words = _words(name)
    if not wanted or not words:
        return 0.0
    hits = [max((_close(word, other) for other in words), default=0.0) for word in wanted]
    if min(hits) == 0:
        return 0.0
    return sum(hits) / len(hits) - .0005 * max(0, len(words) - len(wanted)) + (.02 if words[0] == wanted[0] else 0.0)


def _name(product: dict[str, Any]) -> str:
    return " ".join(str(product.get("display_name") or product.get("name") or product.get("original_name") or "Produto").split())


def _id(product: dict[str, Any]) -> str:
    return str(product.get("id") or product.get("product_id") or "")


class _Flyer:
    def __init__(self, session, picked: dict[str, str]) -> None:
        self.session = session
        self.picked = picked
        self.placed = [(page, slot, dict(slot.metadata.get("product_snapshot") or {})) for page in session.document.pages for slot in _filled(page)]

    def _choose(self, text: str, options: list[tuple[str, str]], missing: str) -> str:
        """``options``: (id, nome). Devolve o id ou pergunta."""
        wanted = _words(text)
        if not wanted:
            raise _Ask("Diga o nome do produto.")
        key = " ".join(wanted)
        ids = {item for item, _name_ in options}
        if self.picked.get(key) in ids:
            return self.picked[key]
        scored = sorted(((_score(wanted, name), item, name) for item, name in options), key=lambda row: -row[0])
        best = [row for row in scored if row[0] > 0 and row[0] >= scored[0][0] - .012]
        if not best:
            raise _Ask(missing.format(text.strip()))
        unique = list({row[1]: row for row in best}.values())
        exact = [row for row in unique if _words(row[2]) == wanted]
        if len(exact) == 1 or len(unique) == 1:
            return (exact or unique)[0][1]
        close = [row for row in scored if row[0] >= scored[0][0] - .03]
        close = list({row[1]: row for row in close}.values())[:6]
        raise _Ask(f"Qual {text.strip()}?", [{"key": key, "id": row[1], "label": row[2]} for row in close])

    def on_flyer(self, text: str):
        """(página, espaço, produto). A página aberta tem preferência quando o item se repete."""
        here = self.session.document.active_page_id
        rows = sorted(self.placed, key=lambda row: row[0].id != here)
        found = self._choose(text, [(slot.product_id, _name(product)) for _page, slot, product in rows], "Não achei “{}” neste encarte.")
        return next(row for row in rows if row[1].product_id == found)

    def off_flyer(self, text: str) -> dict[str, Any]:
        used = {slot.product_id for _page, slot, _product in self.placed}
        rows = [p for p in self.session.document.metadata.get("products") or [] if isinstance(p, dict) and _id(p) not in used]
        found = self._choose(text, [(_id(p), _name(p)) for p in rows], "Não achei “{}” na planilha, fora do encarte.")
        return next(p for p in rows if _id(p) == found)


def find_campaign(text: str) -> str:
    """Fundo pelo nome: "churrasco", "terça verde", "natal"."""
    from .layout_memory import learned_campaigns
    from .reference_flyers import CAMPAIGN_STYLE
    skip = {"fundo", "campanha", "tema", "arte", "modelo", "oferta", "ofertas", "encarte", "todas", "paginas", "pagina", "todo", "toda"}
    wanted = [word for word in _words(text) if word not in skip]
    if not wanted:
        raise _Ask("Diga qual fundo: por exemplo, churrasco, limpeza ou natal.")
    labels = {**{key: value["label"] for key, value in CAMPAIGN_STYLE.items()}, **{key: value["label"] for key, value in learned_campaigns().items()}}
    scored = sorted(((_score(wanted, label) + (.05 if key in CAMPAIGN_STYLE else 0), key) for key, label in labels.items()), key=lambda row: -row[0])
    found = [row for row in scored if row[0] > .7]
    if not found:
        raise _Ask(f"Não tenho fundo com o nome “{text.strip()}”. Veja os que existem em Fundos.")
    return found[0][1]


# --------------------------------------------------------------------------
# Entender o pedido
# --------------------------------------------------------------------------
def _page_in(text: str) -> tuple[int, str]:
    found = _PAGE.search(text)
    if not found:
        return 0, text
    return int(_NUMBERS.get(found[1], found[1])), (text[:found.start()] + " " + text[found.end():]).strip()


def _price_in(text: str) -> str:
    found = _PRICE.search(text)
    if not found:
        return ""
    cents = found[2] or found[3] or "00"
    return f"{int(found[1].replace('.', ''))}.{cents.ljust(2, '0')}"


_AMOUNT = r"(\d{1,4}(?:[.,]\d{1,2})?(?:\s+e\s+\d{2})?(?:\s*reais(?:\s+e\s+\d{1,2})?(?:\s*centavos)?)?)"


def _loose_price(text: str):
    """"bacon 25 reais", "a picanha vai para 49,90", "costela a 20", "preço do bacon 25". Só número solto ("carvão 3") não vale: pode ser o nome."""
    if re.match(r"(destac|tir|remov|exclu|apag|delet|lev|mov|pass|mand|adicion|inclu|acrescent|aument|diminu|reduz|limit)\w*\b", text):
        return None
    verb = r"(?:mud\w+|troc\w+|coloc\w+|bota\w*|poe|deix\w+|atualiz\w+)?\s*"
    return (re.match(rf"{verb}(?:o )?preco (?:d[aeo]s? )?(.+?)\s+{_AMOUNT}$", text)
            or re.match(rf"{verb}(.+?)\s+(?:a|por|para|pra)\s+{_AMOUNT}$", text)
            or re.match(rf"{verb}(.+?)\s+(\d{{1,4}}(?:[.,]\d{{1,2}})?\s*reais(?:\s+e\s+\d{{1,2}})?(?:\s*centavos)?)$", text))


def _one_each(session, request: str, picked: dict[str, str] | None) -> list[str]:
    """"tira o fígado e a maminha" são dois pedidos, a não ser que exista um produto com o nome inteiro ("café com leite e chocolate")."""
    found = re.match(r"((?:tir|remov|exclu|apag|delet|coloc|adicion|inclu|acrescent)\w*|poe|ponha|bota\w*)\s+(.+)", request)
    parts = [part.strip() for part in re.split(r"\s+e\s+", found[2])] if found else []
    if len(parts) < 2 or not all(parts) or "pagina" in request:
        return [request]
    whole = understand(session, request, picked)
    return [f"{found[1]} {part}" for part in parts] if whole.error and not whole.choices else [request]


def split_requests(text: str) -> list[str]:
    return [part.strip(" ,.;") for part in _SPLIT.split(plain(text)) if part and part.strip(" ,.;")]


def understand(session, request: str, picked: dict[str, str] | None = None) -> Step:
    """Um pedido só. Não muda nada: devolve os comandos que o fazem."""
    step = Step(request)
    try:
        _understand(step, request, _Flyer(session, picked or {}), session.document)
    except _Ask as question:
        step.error, step.choices, step.commands = str(question), question.choices, []
    return step


def _understand(step: Step, text: str, flyer: _Flyer, document) -> None:
    def page_id(number: int) -> str:
        if not 1 <= number <= len(document.pages):
            raise _Ask(f"O encarte não tem página {number}.")
        return document.pages[number - 1].id

    def do(name: str, **values: Any) -> None:
        step.commands.append({"name": name, **values})

    text = re.sub(r"^(por favor|agora|entao|ai|ei|oi|quero que|quero|preciso que|pode|voce pode)\s+", "", text).strip()
    if re.fullmatch(r"(desfa\w*|volt(a|ar|e)( atras)?|cancel\w*)( (isso|tudo|o ultimo|a ultima))?", text):
        return do("undo")
    if re.fullmatch(r"refa\w*( isso)?", text):
        return do("redo")
    if re.match(r"(confer\w+|revis\w+)\b", text):
        step.action = "check"
        return None
    if re.match(r"(export\w+|salv\w+|ger\w+|baix\w+|compartilh\w+|mand\w+ (para|pro|pra) o (app|celular))", text):
        step.action = next((f"export:{kind}" for kind, word in (("video", "video|animad|reels"), ("tv", r"\btv\b|televis"), ("pdf", "pdf|imprim"), ("png", "png"),
                                                             ("app", "app|celular|compartilh")) if re.search(word, text)), "export:jpg")
        return None
    if re.search(r"maior(es)? descontos?", text):
        return do("suggest_page_leads")
    if re.search(r"preco\w* (da|de acordo com a|pela) planilha|corrig\w+ .*planilha|arrum\w+ .*planilha", text):
        return do("fix_from_sheet")

    number, rest = _page_in(text)
    # Páginas
    if re.match(r"(apag\w+|exclu\w+|delet\w+|tir\w+|remov\w+|limp\w+)\s+(todas\s+as\s+paginas|as\s+paginas\s+todas|o\s+encarte\s+(todo|inteiro)|tudo)$", text):
        return do("delete_all_pages")
    if number and re.match(r"(vai|va|ir|abr\w+|mostr\w+)\b", text):
        return do("select_page", page_id=page_id(number))
    if re.match(r"duplic\w+", text) and "pagina" in text:
        if number:
            do("select_page", page_id=page_id(number))
        return do("duplicate_page")
    if number and re.match(r"(apag\w+|exclu\w+|delet\w+|tir\w+|remov\w+)\s*(a|o)?$", rest):
        do("select_page", page_id=page_id(number))
        return do("delete_page", page_id=page_id(number))

    # Cidade e validade
    if re.search(r"\bcidade\b|\bvalid[ao] (so |somente )?(para|em) (santa|nova)|nova ponte|santa juliana", text):
        city = "nova-ponte" if "nova ponte" in text else "santa-juliana" if "santa juliana" in text or "sanju" in text else ""
        if not city:
            raise _Ask("Qual cidade: Santa Juliana ou Nova Ponte?")
        return do("set_reference_city", city=city)
    if re.search(r"\b(data|validade|valido ate|vale ate|valida)\b", text):
        from srstudio.core.promo_dates import read_period
        if value := read_period(text):
            return do("set_flyer_date", value=value)
        found = re.search(r"\b(\d{1,2})[/ -](?:de )?(\d{1,2})(?:[/ -](\d{2,4}))?\b", text)
        if not found:
            raise _Ask("Diga a data com dia e mês, por exemplo: data 17/12.")
        from datetime import date
        year = int(found[3] or date.today().year)
        return do("set_flyer_date", value=f"{int(found[1]):02d}/{int(found[2]):02d}/{year + 2000 if year < 100 else year}")

    # Fundo
    if re.search(r"\b(fundo|campanha|tema)\b", text):
        target = re.split(r"\b(?:fundo|campanha|tema)\b(?:\s+(?:de|da|do|das|dos|para|pra|pro|por|a|o|com))*", text, maxsplit=1)[1]
        target = re.sub(r"^\s*(?:todas?|inteiro)?\s*(?:as paginas)?\s*(?:para|pra|pro|por)?\s*(?:o|a)?\s*(?:de|da|do)?\s*", "", target)
        everywhere = bool(re.search(r"\b(todas|tudo|todo|inteiro)\b", text)) or not number
        _number, target = _page_in(target)
        return do("change_campaign", campaign_id=find_campaign(target), page_ids=[] if everywhere else [page_id(number)])

    # Foto
    found = re.match(r"(aument\w+|diminu\w+|reduz\w+|deix\w+)\b(.*?)\bfoto\b(.*)", text)
    if found:
        page, slot, _product = flyer.on_flyer(re.sub(r"\b(maior|menor|mais|grande|pequena|pouco|bem|um pouco)\b", " ", found[2] + " " + found[3]))
        bigger = found[1].startswith("aument") or "maior" in text
        factor = 1.3 if re.search(r"\b(bem|muito|bastante)\b", text) else 1.15
        return do("scale_offer_photo", page_id=page.id, slot_id=slot.id, factor=factor if bigger else 1 / factor)

    # Trocar um pelo outro
    found = re.match(r"(?:troc\w+|substitu\w+|mud\w+)\s+(.+?)\s+(?:por|pel[oa]|com)\s+(.+)", text)
    if found and not re.search(r"\bpreco\b", text):
        page, slot, product = flyer.on_flyer(found[1])
        try:
            _page, other, _other = flyer.on_flyer(found[2])
        except _Ask as missing:
            if missing.choices:
                raise
            return do("replace_offer", page_id=page.id, slot_id=slot.id, product_id=_id(flyer.off_flyer(found[2])))
        return do("swap_offers", slot_id=slot.id, other_slot_id=other.id)

    # Preço
    found = (re.match(r"(?:mud\w+|troc\w+|coloc\w+|bota\w*|poe|deix\w+|atualiz\w+)?\s*(?:o )?preco (?:d[aeo]s? )?(.+?)\s+(?:para|pra|por|a|em|e|=)\s*((?:r\$\s*)?\d.*)$", text)
             or re.match(r"(?:mud\w+|coloc\w+|bota\w*|poe|deix\w+)?\s*(.+?)\s+(?:a|por|para|custa|custando|=)\s*(r\$\s*\d.*|\d{1,4}[.,]\d{1,2}.*|\d{1,4}\s*reais.*)$", text)
             or _loose_price(text))
    if found:
        value = _price_in(found[2])
        page, slot, product = flyer.on_flyer(re.sub(r"(?:\s+(?:vai|fica|ficou|sai|esta|ta|agora|so))+$", "", found[1]))
        return do("set_offer_price", page_id=page.id, slot_id=slot.id, price=value)

    # Destaque
    if re.match(r"destac\w+", text) or "destaque" in text or re.search(r"\b(maior|grande)\b", text):
        target = re.sub(r"\b(destac\w+|destaque|coloc\w+|poe|ponha|bota\w*|deix\w+|mud\w+|troc\w+|bem|mais|maior|grande|em|como|no|de|da|pagina)\b", " ", rest)
        _page, slot, _product = flyer.on_flyer(target)
        return do("set_page_lead", slot_id=slot.id)

    # Mudar de página, tirar e colocar
    if number and re.match(r"(lev\w+|mov\w+|pass\w+|mand\w+|mud\w+|coloc\w+|poe|bota\w*|adicion\w+|inclu\w+|acrescent\w+)\b", text):
        target = re.sub(r"^\w+\s+", "", rest)
        try:
            _page, slot, _product = flyer.on_flyer(target)
            return do("send_to_page", page_id=page_id(number), slot_id=slot.id)
        except _Ask as missing:
            if missing.choices:
                raise
        return do("send_to_page", page_id=page_id(number), product_id=_id(flyer.off_flyer(target)))
    if re.match(r"(tir\w+|remov\w+|exclu\w+|apag\w+|delet\w+)\b", text):
        _page, slot, _product = flyer.on_flyer(re.sub(r"^\w+\s+", "", rest))
        return do("remove_from_page", slot_id=slot.id)
    if re.match(r"(coloc\w+|poe|ponha|bota\w*|adicion\w+|inclu\w+|acrescent\w+)\b", text):
        target = re.sub(r"^\w+\s+", "", re.sub(r"\s+(de volta|de novo)$", "", rest))
        return do("send_to_page", page_id=document.active_page_id, product_id=_id(flyer.off_flyer(target)))
    if re.search(r"\blayout\b", text):
        return do("next_page_layout")
    raise _Ask("Não entendi. Tente, por exemplo: “destaca a picanha” ou “tira o fígado”.")


# --------------------------------------------------------------------------
# Comandos que só existem aqui
# --------------------------------------------------------------------------
OWN_COMMANDS = {"set_offer_price", "scale_offer_photo", "replace_offer", "swap_offers", "next_page_layout", "change_campaign", "set_flyer_date"}


def checked_date(value: object) -> str:
    """O que a pessoa escreveu, se for uma data que existe (ou uma frase sem número, como "SOMENTE HOJE")."""
    from srstudio.core.promo_dates import find_period
    text = " ".join(str(value or "").split())
    if not text:
        raise ValueError("Escreva a data, por exemplo 31/12/2026 ou 30 E 31/12/2026.")
    if any(char.isdigit() for char in text) and find_period(text) is None:
        raise ValueError(f"“{text}” não é uma data que existe. Escreva como 31/12/2026, 16 A 18/12/2026 ou 30 E 31/12/2026.")
    return text


def run_own(session, command: dict[str, Any]) -> str:
    """Executa e devolve a frase do que foi feito."""
    from . import flyer_check as check
    from . import reference_flyers as ref
    from .layout_swap import _restore, _with_hand, layout_options, swap_page_layout
    document, name = session.document, command["name"]
    if name == "change_campaign":
        from .campaign_change import change_campaign
        found = change_campaign(session, str(command["campaign_id"]), page_ids=list(command.get("page_ids") or []) or None)
        more = f" Precisou de mais {found['extra_pages']} página(s) para caber tudo." if found["extra_pages"] else ""
        return f"Fundo trocado para {found['label']}.{more}"
    if name == "set_flyer_date":
        command = {**command, "value": checked_date(command.get("value"))}
        from .date_label import show_label
        with session.transaction("Mudar a validade"):
            for page in document.pages:
                if page.metadata.get("reference_flyer"):
                    page.metadata["campaign_date_mode"] = "manual"
                    page.metadata["campaign_manual_date"] = str(command["value"])
                    ref.set_reference_date(page, str(command["value"]))
                    show_label(document, page)
        return f"Validade mudada para {command['value']} em todas as páginas."
    if name == "next_page_layout":
        rows = layout_options(session.page)
        ids = [row["id"] for row in rows["layouts"]]
        if len(ids) < 2:
            raise ValueError("Esta página só tem um layout para esta quantidade de produtos.")
        chosen = ids[(ids.index(rows["current"]) + 1) % len(ids)] if rows["current"] in ids else ids[0]
        swap_page_layout(session, chosen)
        return "Layout trocado. Peça de novo para ver outro."

    def offer(slot_id: str):
        page = next((item for item in document.pages if slot_id in item.slots), None)
        if page is None:
            raise ValueError("Essa oferta não está mais no encarte.")
        slot = page.slots[slot_id]
        if not slot.product_id and name != "replace_offer":
            raise ValueError("Esse lugar está vazio: escolha uma oferta com produto.")
        if slot.locked or not ref.is_reference_slot(slot):
            raise ValueError(f"{_name(slot.metadata.get('product_snapshot') or {})} está bloqueado ou não é uma oferta do estúdio.")
        return page, slot

    page, slot = offer(str(command["slot_id"]))
    label = _name(slot.metadata.get("product_snapshot") or {})
    if name == "set_offer_price":
        product = ref.slot_product(slot)
        price = str(command["price"])
        main, _promo = ref.reference_prices(product, str(slot.metadata.get("price_mode") or "auto"))
        # Com clube e promoção iguais, os dois mudam; se forem diferentes, muda o que está impresso grande.
        keys = [key for key in ("club_price", "app_price", "promotion_price", "price") if product.get(key) not in (None, "") and product[key] == main]
        for key in keys or ["price"]:
            product[key] = price
        with session.transaction("Mudar o preço"):
            for item in document.metadata.get("products") or []:
                if isinstance(item, dict) and _id(item) == slot.product_id:
                    for key in keys or ["price"]:
                        item[key] = price
            check._reprice(session, page, slot, product)
        return f"{label} agora está a {price.replace('.', ',')}."
    if name == "scale_offer_photo":
        node = page.node(str(slot.node_by_role.get("image") or ""))
        if node is None or not node.visible:
            raise ValueError(f"{label} está sem foto.")
        factor = float(command["factor"])
        with session.transaction("Tamanho da foto"):
            t = node.transform
            width, height = t.width * factor, t.height * factor
            t.x, t.y, t.width, t.height = t.x - (width - t.width) / 2, t.y - (height - t.height) / 2, width, height
            node.style["zoom"] = 1.0
        return f"Foto de {label} {'maior' if factor > 1 else 'menor'}."
    if name == "replace_offer":
        product = next((p for p in document.metadata.get("products") or [] if isinstance(p, dict) and _id(p) == str(command["product_id"])), None)
        if product is None:
            raise ValueError("Esse produto não está mais na planilha.")
        active = document.active_page_id
        with session.transaction("Trocar produto"):
            document.active_page_id = page.id
            _restore(session, slot, {"product": copy.deepcopy(product), "photo": None, "price_mode": slot.metadata.get("price_mode"), "locked": False})
            document.active_page_id = active
        return f"{label} saiu e entrou {_name(product)}."
    other_page, other = offer(str(command["other_slot_id"]))
    other_label = _name(other.metadata.get("product_snapshot") or {})
    active = document.active_page_id
    with session.transaction("Trocar ofertas de lugar"):
        mine, theirs = _with_hand(page, slot), _with_hand(other_page, other)
        document.active_page_id = page.id
        _restore(session, slot, theirs)
        document.active_page_id = other_page.id
        _restore(session, other, mine)
        document.active_page_id = active
    return f"{label} e {other_label} trocaram de lugar."


def talk(router, text: str, picked: dict[str, str] | None = None) -> dict[str, Any]:
    """Faz cada pedido na ordem. O que não deu certo não impede o próximo."""
    parts = split_requests(text)
    if not parts:
        raise ValueError("Escreva o que você quer mudar no encarte.")
    lines, choices, action, changed = [], [], "", 0
    for part in [one for whole in parts[:12] for one in _one_each(router.session, whole, picked)][:20]:
        step = understand(router.session, part, picked)
        if step.error:
            lines.append({"ok": False, "request": part, "text": step.error})
            if step.choices and not choices:
                choices = [{**choice, "request": part} for choice in step.choices]
            continue
        if step.action:
            action = step.action
            lines.append({"ok": True, "request": part, "text": "Abrindo a conferência." if action == "check" else "Abrindo a exportação."})
            continue
        for command in step.commands:
            result = router.dispatch(command)
            if not result.ok or command is step.commands[-1]:
                message = re.sub(r"^\w*(Error|Exception): ", "", result.message or ("Pronto." if result.ok else "Não consegui fazer isso."))
                lines.append({"ok": result.ok, "request": part, "text": message})
            changed += bool(result.changed)
            if not result.ok:
                break
    return {"lines": lines, "choices": choices, "action": action, "changed": changed}
