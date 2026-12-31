"""A validade escrita à mão nas planilhas, lida de um jeito só pelos cartazes e pelo Estúdio (Beta 1.23).

Entende um dia ("31/12/2026", "31/12/26", "28.12.2026", "DIA 31/12"), um período ("16 A 18/12/2026"), vários dias
("30, 31/12 E 01/01/2027") e o mês por extenso ("28 DE DEZEMBRO A 2 DE JANEIRO"). Devolve sempre o texto inteiro,
com o ano no último dia.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

_MONTHS = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO")
_NAMED = re.compile(r"(?<!\d)(\d{1,2})(\s*(?:O|º|°)?\s*(?:DE\s+)?)(" + "|".join(f"{name}|{name[:3]}" for name in _MONTHS)
                    + r")\b\.?((?:\s*(?:/|DE\s|\s)\s*\d{4}\b)?)")
_DAY = r"\d{1,2}(?:/\d{1,2}(?:/(?:\d{4}|\d{2})(?!\d))?)?"
_JOIN = r"\s*(?:,\s*E\s|,|ATE|A|E|&|\+|(?<=\d)\s*-\s*(?=\d))\s*"
_SPAN = re.compile(rf"(?<![\d/,.]){_DAY}(?:{_JOIN}{_DAY})*(?![\d/]|\s*(?:KG|G|GR|L|LT|ML|UN|CX|H|HS|HRS|HORAS?|%)\b)")
_PIECES = re.compile(rf"({_DAY})")
# Sem o ano escrito, "1/2" pode ser meia unidade: só vale perto de uma destas palavras, ou sozinho no texto.
_ABOUT_DATES = re.compile(r"\b(DATAS?|DIAS?|VALID\w*|ATE|SOMENTE|OFERTAS?|PROMOCAO|PROMOCOES|HOJE)\b")

# "SÁBADO 26/12", "QUINTA-FEIRA, 24/12 A DOMINGO 27/12": o dia da semana junto do número confirma que é data.
_WEEKDAY = re.compile(r"\b(?:(?:SEGUNDA|TERCA|QUARTA|QUINTA|SEXTA)(?:\s*-?\s*FEIRA)?|SABADO|DOMINGO)\s*[,(-]?\s*(?=\d{1,2}\s*(?:/|A\b|E\b|ATE\b|,|\)))")


@dataclass(frozen=True, slots=True)
class Period:
    text: str
    start: date
    end: date
    left: int  # onde começa no texto (o que vem antes é o nome da campanha)


def plain(text: object) -> str:
    """Maiúsculas e sem acento, com o mesmo número de letras do original."""
    made = []
    for char in str(text or ""):
        base = "".join(part for part in unicodedata.normalize("NFD", char) if unicodedata.category(part) != "Mn").upper()
        made.append(base if len(base) == 1 else char)
    return "".join(made)


def _spaced(match: re.Match) -> str:
    """"28 DE DEZEMBRO" vira "28/12" ocupando o mesmo espaço, para as posições continuarem valendo."""
    month = next(index for index, name in enumerate(_MONTHS, 1) if name.startswith(match[3][:3]))
    year = re.search(r"\d{4}", match[4])
    made = f"{match[1]}/{month:02d}" + (f"/{year[0]}" if year else "")
    return made + " " * (len(match[0]) - len(made))


def _slashed(value: str) -> str:
    value = re.sub(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2})?)?(?!\d)", r"\3/\2/\1", value)  # data do computador
    value = re.sub(r"(?<=\d)\s?/\s?(?=\d)", "/", value)
    value = re.sub(r"(?<![\d.])(\d{1,2})([.-])(\d{1,2})\2(\d{4}|\d{2})(?!\d)", r"\1/\3/\4", value)
    value = re.sub(r"(?<![\d.])(\d{1,2})\.(\d{1,2})(?=\s*(?:A|E|ATE)\s*\d)", r"\1/\2", value)
    # "28-12 A 02-01-2027": o traço é do dia com o mês; em "30-31/12" ele é "de 30 a 31".
    return re.sub(r"(?<!\d)(\d{1,2})-(0?[1-9]|1[0-2])(?=\s*(?:A|E|ATE)\s*\d)", r"\1/\2", value)


def find_period(text: object, *, today: date | None = None) -> Period | None:
    """O período escrito no texto, ou ``None`` se não houver um que exista de verdade."""
    return _find_period(str(text or ""), today or date.today())


@lru_cache(maxsize=2048)
def _find_period(raw: str, today: date) -> Period | None:
    """A mesma validade se repete em todos os produtos da planilha: lê uma vez só."""
    value, named = _NAMED.subn(_spaced, plain(raw).replace("_", " "))
    # Entre dois dias ("25/12 SÁBADO 26/12") ele vale como vírgula.
    value, weekdays = _WEEKDAY.subn(lambda match: ("," if match.string[:match.start()].rstrip()[-1:].isdigit() else " ").ljust(len(match[0])), value)
    value = _slashed(value)
    best: Period | None = None
    best_rank: tuple = ()
    for match in _SPAN.finditer(value):
        found = _read(value, match, today, sure=bool(named or weekdays))
        # Com o ano escrito vale mais; entre iguais, o que tem mais dias.
        rank = (match[0].count("/") >= 2, found.end - found.start) if found else ()
        if found is not None and (best is None or rank > best_rank):
            best, best_rank = found, rank
    return best


def _read(value: str, match: re.Match, today: date, *, sure: bool) -> Period | None:
    span = match[0]
    parts = _PIECES.split(span)
    days = [[int(number) for number in piece.split("/")] for piece in parts[1::2]]
    joins = [" ".join(join.split()) for join in parts[2:-1:2]]
    if len(days[-1]) < 2:
        return None
    if len(days[-1]) == 2 and not sure and sum(len(day) > 1 for day in days) < 2:
        around = value[:match.start()] + value[match.end():]
        if around.strip() and not _ABOUT_DATES.search(around):
            return None
    for day in days:
        if len(day) == 3 and day[2] < 100:
            day[2] += 2000
    full: list[date] = []
    try:
        if len(days[-1]) == 2:  # sem ano: a data mais próxima, sem voltar mais de dois meses
            last = date(today.year, days[-1][1], days[-1][0])
            year = today.year + (1 if (today - last).days > 60 else -1 if (last - today).days > 300 else 0)
            days[-1] = [*days[-1], year]
        following = date(days[-1][2], days[-1][1], days[-1][0])
        full.append(following)
        for index in range(len(days) - 2, -1, -1):
            day = days[index]
            month = day[1] if len(day) > 1 else following.month
            if len(day) == 1 and day[0] >= 20 and following.day <= 10:
                month = following.month - 1 or 12  # "28 A 02/01/2027" começa no mês anterior
            year = day[2] if len(day) > 2 else following.year - (month > following.month)
            following = date(year, month, day[0])
            full.append(following)
    except ValueError:
        return None
    full.reverse()
    if len(full) == 2 and full[0] == full[1]:  # "24/12/2026 A 24/12/2026" é um dia só
        full, days, joins = full[1:], [[full[1].day, full[1].month, full[1].year]], []
    if any(later <= earlier for earlier, later in zip(full, full[1:], strict=False)) or not 2000 <= full[-1].year <= 2100:
        return None
    text = ""
    for index, day in enumerate(days):
        shown = f"{day[0]:02d}" + (f"/{day[1]:02d}" if len(day) > 1 else "") + (f"/{day[2]}" if len(day) > 2 else "")
        if index:
            join = joins[index - 1]
            text += ", " if join == "," else " E " if join in {"E", ", E", "&", "+"} else " A "
        text += shown
    return Period(text, full[0], full[-1], match.start())


def read_period(text: object, *, today: date | None = None) -> str:
    found = find_period(text, today=today)
    return found.text if found else ""


def looks_like_date(text: object) -> bool:
    """Tem cara de data (para avisar quando ela não pôde ser lida)."""
    value = plain(text)
    return bool(re.search(r"\d{1,2}\s*[/.-]\s*\d{1,2}(?:\D|$)", value) or _NAMED.search(value))


__all__ = ["Period", "find_period", "looks_like_date", "plain", "read_period"]
