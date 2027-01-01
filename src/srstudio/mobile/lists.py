"""As listas de promoção no celular (Beta 2.0): bipar, fotografar o caderno, pôr preço, aprovar e conferir a gôndola.

Usa a fila de pedidos que já existe, sem mudar o servidor: o celular manda uma planilha pequena (ou a foto) e o PC responde em uma frase. O caminho
de volta é o quadro (``board``), que vai junto das opções de encarte. **O custo nunca entra no quadro nem na resposta.**

``run`` roda fora da janela e só escreve na caixa de entrada; quem mexe nas listas é a janela, em ``take``. Assim a pessoa pode estar com a mesma
lista aberta no Montador.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any
from uuid import uuid4

from srstudio.core.money import reais
from srstudio.core.promo_dates import find_period
from srstudio.importers.photo_list import ReaderError, ReaderKey, read_photo
from srstudio.posters import last_beers
from srstudio.posters.promo_list import CAMPAIGNS, PART_NAMES, SCAN, Line, ListShelf, PromoList, amount, block_of, check, part_tag, parts_of, problems, read_tag
from srstudio.products.ciss import CissError, NeedLogin, bare
from srstudio.products.promo_data import PromoData

VERSION = 1
SHEET, PHOTO = "sr:", "SR:CADERNO"
LARGEST = 40 * 1024  # o servidor aceita até 64 KB com as opções de encarte
MOST_ROWS = 200
_ID = re.compile(r"[0-9a-f]{12}")


def _money(value: object) -> str:
    return reais(Decimal(str(value)))


def _campaign(key: str) -> dict[str, Any]:
    """A promoção e as partes dela. ``tag`` é o que cabe no pedido da foto do caderno."""
    parts = [{"id": part, "name": label, "tag": part_tag(key, part)} for part, label in parts_of(key) if part != SCAN]  # as da Scanntech são escolhidas no PC
    return {"id": key, "name": CAMPAIGNS[key].label, "tag": part_tag(key, ""), **({"parts": parts} if parts else {})}


def _some(names: list[str], limit: int = 4) -> str:
    return "; ".join(names[:limit]) + (f"; e mais {len(names) - limit}" if len(names) > limit else "")


def _clean(value: object, length: int) -> str:
    return " ".join("".join(char if char.isprintable() else " " for char in str(value if value is not None else "")).split())[:length]


def _rows(file: Path, columns: int = 4) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(file, read_only=True, data_only=True)
        rows = [[_clean(cell, 120) for cell in row[:columns]] for row in book.worksheets[0].iter_rows(values_only=True, max_row=MOST_ROWS)]
        book.close()
    except Exception as exc:  # noqa: BLE001 - arquivo estragado no caminho
        raise ValueError("O pedido chegou estragado. Mande de novo.") from exc
    return [[*row, *[""] * columns][:columns] for row in rows if row and row[0]]


def warnings_of(line: Line) -> list[str]:
    """O que está errado no preço, sem dizer quanto custa."""
    found = []
    for issue in check(line):
        if issue.tone == "danger" or issue.tone == "warning":
            found.append("abaixo do custo" if issue.text.startswith("Abaixo do custo") else "margem baixa" if issue.text.startswith("Margem baixa") else issue.text.rstrip(".").lower())
    return found


class PhoneLists:
    def __init__(self, data_dir: str | Path, data: PromoData, costs, sheets=None) -> None:
        self.data_dir, self.data, self.costs = Path(data_dir), data, costs
        self.shelf = ListShelf(self.data_dir / "listas")
        self.inbox = self.data_dir / "listas" / "celular"
        self.key = ReaderKey(self.data_dir / "leitor.json")
        self.sheets = sheets  # as planilhas guardadas, de onde também podem vir as cervejas da última promoção
        self.ended: tuple[str, ...] = ()  # cartazes para tirar da loja; a janela atualiza
        self._waiting = ""  # o pedido que não deu para gravar, já anotado no registro
        self._mark: Any = None
        self._board: dict[str, Any] = {}

    # ---- O que o celular pediu ------------------------------------------------------
    @staticmethod
    def _what(job: dict[str, Any]) -> str:
        params = job.get("params") if isinstance(job.get("params"), dict) else {}
        if job.get("kind") == "photo":
            return "caderno" if str(params.get("code") or "").startswith(PHOTO) else ""
        campaign = str(params.get("campaign_id") or "")
        return campaign.removeprefix(SHEET) if campaign.startswith(SHEET) else ""

    def handles(self, job: dict[str, Any]) -> bool:
        return bool(self._what(job))

    def run(self, job: dict[str, Any], file: Path) -> dict[str, Any]:
        work = {"lista": self._list, "caderno": self._notebook, "gondola": self._shelf, "precos": self._prices, "aprovar": self._approve}.get(self._what(job))
        if work is None:
            return {"ok": False, "message": "Atualize o SR Studio do PC para usar esta parte."}
        try:
            return {"ok": True, "message": work(job, file)}
        except NeedLogin:
            return {"ok": False, "message": "O PC precisa entrar no CISS. No SR Studio, abra Verduras e clique em Atualizar do CISS. Depois mande de novo."}
        except (CissError, ReaderError, ValueError) as error:
            return {"ok": False, "message": str(error)}

    def _put(self, job: dict[str, Any], **data: Any) -> None:
        """Na caixa de entrada, com o número do pedido: repetir o mesmo pedido não soma duas vezes."""
        self.inbox.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^0-9a-f-]", "", str(job.get("id") or "")) or uuid4().hex
        path = self.inbox / f"{name}.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"who": _clean(job.get("display_name"), 60), "at": datetime.now().isoformat(timespec="microseconds"), **data}, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    @staticmethod
    def _group(job: dict[str, Any]) -> str:
        params = job["params"]
        text = str(params.get("note") or "") if job.get("kind") != "photo" else str(params.get("code") or "").removeprefix(PHOTO).strip(":")
        return found[0] if (found := _ID.search(text)) else sha256(str(job.get("id")).encode()).hexdigest()[:12]

    def _add(self, job: dict[str, Any], rows: list[list[str]], *, campaign: str = "", period: str = "") -> str:
        """Cada linha: produto e, a partir da Beta 15 do celular, a parte da planilha e os preços que já vieram (as cervejas da última)."""
        given = {row[0]: [*row[1:], "", "", "", ""][:4] for row in reversed(rows) if row and row[0]}
        texts = list(dict.fromkeys(row[0] for row in rows if row and row[0]))
        if not texts:
            raise ValueError("Não achei nenhum produto neste pedido.")
        ready = self.data.link.ready()
        lines = [line for line, _found in self.data.find(texts)] if ready else [Line(text) for text in texts]
        for text, line in zip(texts, lines, strict=True):
            part, promo, club, limit = given[text]
            line.block = part if part in ("main", *PART_NAMES) else ""
            line.promo, line.club, line.limit = _price(promo), _price(club), limit[:30]
        found = find_period(period) if period else None
        if ready:  # antes do início da lista: no segundo dia dela, a "última" era ela mesma
            self.data.lasts(lines, found.start.isoformat() if found else "")
        self._put(job, list=self._group(job), campaign=campaign if campaign in CAMPAIGNS else "", start=found.start.isoformat() if found else "", end=found.end.isoformat() if found else "",
                  add=[asdict(line) for line in lines])
        waiting = [line.text for line in lines if not line.ready]
        said = f"{len(texts)} {'produto' if len(texts) == 1 else 'produtos'} no Montador."
        if not ready:
            return f"{said} O PC precisa entrar no CISS para achar cada um."
        return said + (f" Para escolher no PC: {_some(waiting)}." if waiting else " Todos achados no CISS.")

    def _list(self, job: dict[str, Any], file: Path) -> str:
        return self._add(job, _rows(file, 5), campaign=str(job["params"].get("city") or ""), period=str(job["params"].get("date") or ""))

    def _notebook(self, job: dict[str, Any], file: Path) -> str:
        reading = read_photo(file, self.key.value)
        campaign, part = read_tag(str(job["params"].get("code") or "").removeprefix(PHOTO).strip(":").partition(":")[2])
        said = self._add(job, [[text, part] for text in reading.items], campaign=campaign, period=reading.title)
        return said + (f" Confira a leitura de: {_some(reading.doubts, 3)}." if reading.doubts else "")

    def _shelf(self, job: dict[str, Any], file: Path) -> str:
        """Os preços vistos na gôndola contra o CISS. O que estiver errado entra em Loja toda, para imprimir."""
        seen = {bare(row[0]): amount(row[1]) for row in _rows(file) if bare(row[0])}
        if not seen:
            raise ValueError("Bipe pelo menos um produto.")
        link, today = self.data.link, date.today()
        found = {code: link.offer(code) for code in seen}
        items = link.prices(hit.code for hit, _deal in found.values() if hit) if any(hit for hit, _deal in found.values()) else {}
        self.costs.refresh(items.values(), "avulso")
        wrong, right, asked, unknown, labels = [], 0, [], 0, []
        for code, price in seen.items():
            hit, deal = found[code]
            item = items.get(hit.code) if hit else None
            if item is None:
                unknown += 1
                continue
            now = deal.price if deal is not None and deal.start <= today <= deal.end else item.retail
            if price is None:
                asked.append(f"{item.name}: {_money(now)}")
            elif price == now:
                right += 1
            else:
                wrong.append(f"{item.name}: {_money(price)}, certo {_money(now)}")
                if now == item.retail:
                    labels.append(hit.code)
        if labels:
            self._put(job, labels=labels)
        parts = [f"{len(wrong)} {'diferente' if len(wrong) == 1 else 'diferentes'}. {_some(wrong, 5)}"] if wrong else []
        parts += [f"{right} {'certo' if right == 1 else 'certos'}"] if right else []
        parts += [_some(asked, 6)] if asked else []
        parts += [f"{unknown} não achei no CISS"] if unknown else []
        return ". ".join(parts) + "." + (" Os errados estão em Loja toda, prontos para imprimir." if labels else "")

    def _open(self, job: dict[str, Any]) -> PromoList:
        wanted = self._group(job)
        made = next((made for made in self.shelf.all() if made.id == wanted), None)
        if made is None:
            raise ValueError("Esta lista não está mais no PC.")
        return made

    def _prices(self, job: dict[str, Any], file: Path) -> str:
        made = self._open(job)
        lines, given, wrong = {line.id: line for line in made.lines}, {}, []
        for key, promo, club, limit in _rows(file):
            if (line := lines.get(key)) is None:
                continue
            values = {"promo": _price(promo), "club": _price(club), "limit": _clean(limit, 30)}
            given[key] = values
            line.promo, line.club, line.limit = values["promo"], values["club"], values["limit"]
            if (values["promo"] or values["club"]) and (found := warnings_of(line)):
                wrong.append(f"{line.name}: {found[0]}")
        if not given:
            raise ValueError("Não recebi nenhum preço desta lista.")
        self._put(job, list=made.id, prices=given)
        left = sum(line.ready and line.lowest is None for line in made.lines)
        amount_given = sum(bool(values["promo"] or values["club"]) for values in given.values())
        return (f"{amount_given} {'preço colocado' if amount_given == 1 else 'preços colocados'}." + (f" Faltam {left}." if left else "")
                + (f" Confira: {_some(wrong)}." if wrong else " Tudo certo."))

    def _approve(self, job: dict[str, Any], _file: Path) -> str:
        if job.get("approved") is not True:
            raise ValueError("Seu acesso não inclui aprovar. Fale com quem cuida das contas da loja.")
        made = self._open(job)
        missing = [line.name or line.text for line in made.lines if not line.ready or line.lowest is None]
        if missing:
            raise ValueError(f"Falta preço ou produto em: {_some(missing)}.")
        if stop := problems(made):
            raise ValueError(stop[0])
        if str(job["params"].get("date") or "") != made.mark:
            raise ValueError("A lista mudou depois que você abriu. Confira de novo e aprove.")
        self._put(job, list=made.id, approved=True, mark=made.mark)
        return f"{made.label} aprovada: {len(made.lines)} produtos."

    # ---- A janela recebe ------------------------------------------------------------------
    def take(self, current: PromoList | None = None, pick=None) -> list[tuple[str, PromoList | None]]:
        """Aplica o que chegou. ``current`` é a lista aberta no Montador; ``pick`` recebe os códigos para Loja toda. Devolve (frase, lista)."""
        told = []
        files = sorted(self.inbox.glob("*.json"), key=lambda path: path.stat().st_mtime) if self.inbox.is_dir() else []
        for path in files:
            try:
                told.append(self._apply(json.loads(path.read_text(encoding="utf-8")), current, pick))
            except OSError:  # disco cheio ou arquivo preso: o celular já ouviu que chegou, então espera a próxima volta, na mesma ordem
                if self._waiting != path.name:
                    self._waiting = path.name
                    logging.getLogger(__name__).exception("Lista do celular esperando para gravar")
                break
            except (ValueError, TypeError, KeyError, AttributeError):
                logging.getLogger(__name__).exception("Lista do celular")
            path.unlink(missing_ok=True)
        return [item for item in told if item[0]]

    def _apply(self, data: dict[str, Any], current: PromoList | None, pick) -> tuple[str, PromoList | None]:
        who = str(data.get("who") or "O celular")
        if data.get("labels"):
            if pick is not None:
                pick([str(code) for code in data["labels"]])
            return f"{who} conferiu a gôndola: {len(data['labels'])} para trocar, em Verduras, Loja toda.", None
        wanted = str(data["list"])
        made = current if current is not None and current.id == wanted else next((item for item in self.shelf.all() if item.id == wanted), None)
        if made is None:
            if not data.get("add"):
                return "", None
            made = PromoList(data.get("campaign") or "fds", id=wanted)
        text, added = "", []
        if data.get("add"):
            made.start, made.end = made.start or str(data.get("start") or ""), made.end or str(data.get("end") or "")
            known, texts = {code for line in made.lines for code in line.codes}, {line.text for line in made.lines if not line.ready}
            added = [line for line in PromoList.from_json({"lines": data["add"]}).lines if not (line.codes and line.codes <= known) and (line.ready or line.text not in texts)]
            made.lines += added
            text = f"{who} mandou {len(added)} {'produto' if len(added) == 1 else 'produtos'} para a lista {made.label}."
        elif data.get("prices"):
            for line in made.lines:
                if values := data["prices"].get(line.id):
                    line.promo, line.club, line.limit = str(values["promo"]), str(values["club"]), str(values["limit"])
            text = f"{who} colocou os preços de {made.label}."
        elif data.get("approved"):
            if data.get("mark") != made.mark:
                return f"{who} aprovou {made.label}, mas a lista mudou aqui no PC depois. Peça para aprovar de novo.", made
            made.approved, made.approved_mark = f"{who}, {datetime.now():%d/%m às %H:%M}", made.mark
            text = f"{who} aprovou {made.label}."
        made.phone = f"{text[:-1]}, {datetime.now():%d/%m às %H:%M}." if text else made.phone
        try:
            self.shelf.save(made)
        except OSError:  # a lista aberta volta a ficar como estava, para a próxima tentativa contar certo
            del made.lines[len(made.lines) - len(added):]
            raise
        return text, made

    # ---- O que o celular vê ----------------------------------------------------------------
    def board(self) -> dict[str, Any]:
        """As listas abertas e o que trocar na loja. Só refaz a conta quando algum arquivo mudou."""
        folder = self.shelf.folder
        files = sorted((path.name, path.stat().st_mtime_ns) for path in [*(folder.glob("*.json") if folder.is_dir() else ()), self.data_dir / "verduras.json", self.data_dir / "precos-da-loja.json",
                                                                                    self.data_dir / "planilhas" / "planilhas.json"] if path.is_file())
        mark = (files, self.ended, self.costs.updated_at("208", "verduras", "ofertas", "loja", "avulso"), date.today())
        if mark != self._mark:
            self._board, self._mark = self._make_board(), mark
        return self._board

    def _make_board(self) -> dict[str, Any]:
        today, lists = date.today().isoformat(), []
        for made in self.shelf.all():
            ready = [line for line in made.lines if line.ready]
            if not ready or made.saved and made.end < today or made.end and made.end < today:
                continue
            state = "preco" if any(line.lowest is None for line in ready) else "salva" if made.saved else "aprovada" if made.approval else "aprovar"
            days = made.days
            lists.append({"id": made.id, "name": made.label, "days": f"{days[0]:%d/%m} a {days[1]:%d/%m}" if days and days[0] != days[1] else f"{days[0]:%d/%m}" if days else "", "state": state, "campaign": made.campaign,
                          "mark": made.mark, "approved": made.approval, "waiting": len(made.lines) - len(ready), "lines": self._lines(made, ready[:MOST_ROWS])})
            if len(lists) == 5:
                break
        board = {"montador": VERSION, "campaigns_list": [_campaign(key) for key in CAMPAIGNS if key != "outra"], "beers": self._beers(), "lists": lists, "ended": list(self.ended[:60]), "swap": self._swap()}
        while lists and len(json.dumps(board, ensure_ascii=False).encode()) > LARGEST:
            lists.pop()
        return board

    def _beers(self) -> dict[str, Any]:
        """As cervejas da última promoção, para o celular repetir. Só o preço que o cliente viu; o custo não entra."""
        found = last_beers.newest(self.shelf.all(), self.sheets)
        if found is None:
            return {}
        rows = [{"code": row.ean or row.codes[0], "name": row.name[:70], "promo": last_beers.price_text(row.promo), "club": last_beers.price_text(row.club), "limit": row.limit[:12]} for row in found.rows[:40]]
        return {"where": found.where, "rows": rows}

    def _lines(self, made: PromoList, lines: list[Line]) -> list[dict[str, str]]:
        names = dict(parts_of(made.campaign))
        keys = [key for key, _title in made.spec.titles]
        found = sorted(((block_of(made, line), line) for line in lines), key=lambda item: keys.index(item[0]))
        return [{**self._line(line), **({"part": names[key]} if names else {})} for key, line in found]

    @staticmethod
    def _line(line: Line) -> dict[str, str]:
        row = {"id": line.id, "name": line.name[:70], "unit": line.unit, "retail": _money(line.retail) if line.retail > 0 else "", "promo": line.promo, "club": line.club, "limit": line.limit,
               "last": _money(line.last_price) if line.last_price else "", "last_club": _money(line.last_club) if line.last_club else "",
               "note": "; ".join(warnings_of(line)) if line.lowest is not None else ""}
        return {key: value for key, value in row.items() if value}

    def _swap(self) -> list[dict[str, str]]:
        """O que mudou de preço e ainda está com a etiqueta velha."""
        from srstudio.products.greens import GreensBook
        from srstudio.products.shelf import ShelfBook, StoreShelf
        from srstudio.products.store_prices import StoreBook

        rows = [row for row in GreensBook(self.data_dir / "verduras.json").rows(ShelfBook(self.costs)) if row.changed]
        path = self.data_dir / "precos-da-loja.json"
        if path.is_file():
            rows += [row for row in StoreBook(path).rows(StoreShelf(self.costs)) if row.changed]
        return [{"name": row.name[:60], "price": _money(row.price), "before": _money(row.before) if row.before is not None else ""} for row in rows[:80]]


def _price(text: str) -> str:
    value = amount(text)
    if text.strip() and value is None:
        raise ValueError(f"Não entendi o preço {text}.")
    return reais(value) if value else ""


__all__ = ["PhoneLists", "warnings_of"]
