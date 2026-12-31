"""O vídeo do painel nas TVs do meio, com data para sair (Beta 2.0).

As pontas mostram a tabela do açougue e não são tocadas. O site das TVs não guarda validade: quem tira o vídeo vencido é o SR Studio, e só os
que ele mesmo mandou. Tirado, o vídeo fica 30 dias na lixeira do site. Usa o acesso do dia das Ferramentas SR (``CissLink``).
"""
from __future__ import annotations

import io
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from srstudio.products.ciss import CissError, CissLink, NeedLogin, clean_address

PORT = 8120
MIDDLE = "meio"
_ALLOWED = {"list": ("GET", "/tv/lista"), "send": ("POST", "/tv/fixas"), "remove": ("POST", "/tv/fixas/tirar")}
_MOST = 8 * 1024 * 1024
MOST_VIDEO = 400 * 1024 * 1024
ODD = "O site das TVs respondeu de um jeito diferente."


@dataclass(slots=True)
class Sent:
    id: str
    name: str
    until: str  # último dia na TV
    sent: str
    user: str = ""


class _Stay(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class _Body(io.RawIOBase):
    """O envio sem carregar o vídeo inteiro na memória, avisando quanto já foi."""

    def __init__(self, head: bytes, path: Path, tail: bytes, tell: Callable[[int], None] | None) -> None:
        self.parts = [io.BytesIO(head), path.open("rb"), io.BytesIO(tail)]
        self.total = len(head) + path.stat().st_size + len(tail)
        self.done, self.tell_done = 0, tell

    def read(self, size: int = -1) -> bytes:
        while self.parts:
            if chunk := self.parts[0].read(size if size and size > 0 else 65536):
                self.done += len(chunk)
                if self.tell_done:
                    self.tell_done(self.done * 100 // self.total)
                return chunk
            self.parts.pop(0).close()
        return b""

    def close(self) -> None:
        for part in self.parts:
            part.close()
        super().close()


def site_name(title: str, until: date) -> str:
    """Um nome que se entende no site e que não se repete: é por ele que o programa reconhece o vídeo dele na hora de tirar."""
    plain = "".join(char for char in unicodedata.normalize("NFD", title) if unicodedata.category(char) != "Mn")
    plain = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")[:48] or "Ofertas"
    return f"{plain}-ate-{until:%d-%m}-{uuid4().hex[:6]}.mp4"


class TvSite:
    def __init__(self, link: CissLink, path: str | Path) -> None:
        self.link, self.path = link, Path(path)
        self.sent: list[Sent] = []
        self.reload()

    def reload(self) -> None:
        """O Estúdio é outro programa e grava no mesmo arquivo."""
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            self.sent = [Sent(**{key: str(row.get(key) or "") for key in Sent.__dataclass_fields__}) for row in rows if row.get("id") and date.fromisoformat(row["until"])]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self.sent = []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(item) for item in self.sent], ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(self.path)

    # ---- O que o site mostra ---------------------------------------------------
    def _list(self) -> dict:
        data = self._ask("list")
        if not isinstance(data.get("fixas"), list):
            raise CissError(ODD)
        return data

    @staticmethod
    def _rows(data: dict) -> list[dict]:
        return [row for row in data.get("fixas") or [] if isinstance(row, dict)]

    @staticmethod
    def _is(row: dict, item: Sent) -> bool:
        stem = Path(item.name).stem
        return str(row.get("id")) == item.id and stem in f"{row.get('nome')} {row.get('id')} {row.get('url')}"

    def stopped(self) -> str:
        """Frase quando o computador das TVs parou de buscar; vazia quando está tudo certo."""
        state = self._list().get("pc_tvs")
        if not isinstance(state, dict) or not state.get("parado"):
            return ""
        last = str(state.get("ultimo") or "").strip()
        return f"O computador das TVs{' (' + str(state['pc']) + ')' if state.get('pc') else ''} parou de buscar novidades{': a última vez foi ' + last if last else ''}."

    # ---- Mandar ------------------------------------------------------------------
    def send(self, video: str | Path, title: str, until: date, tell: Callable[[int], None] | None = None, today: date | None = None) -> Sent:
        video = Path(video)
        if until < (today or date.today()):
            raise ValueError("Esta data já passou. Escolha até que dia o vídeo fica nas TVs.")
        if video.suffix.lower() != ".mp4" or not video.is_file():
            raise ValueError("Gere o vídeo do painel em MP4 primeiro.")
        if video.stat().st_size > MOST_VIDEO:
            raise ValueError("O vídeo passou de 400 MB. Gere de novo sem a opção 4K.")
        name = site_name(title, until)
        try:
            answer = self._ask("send", video=video, name=name, tell=tell)
        except NeedLogin:
            raise
        except CissError:  # a resposta pode se perder com o vídeo já lá: sem anotar, ele nunca sairia das TVs
            answer = self._arrived(name)
            if answer is None:
                raise
        if answer.get("erros"):
            raise CissError(f"O site das TVs não aceitou o vídeo: {str(answer['erros'])[:200]}")
        rows = [row for row in self._rows(answer if answer.get("fixas") else self._list()) if Path(name).stem in f"{row.get('nome')} {row.get('id')} {row.get('url')}"]
        if len(rows) != 1 or not rows[0].get("id"):
            raise CissError("O vídeo foi enviado, mas não o achei na lista das TVs. Confira no site das TVs.")
        item = Sent(str(rows[0]["id"]), name, until.isoformat(), datetime.now().isoformat(timespec="seconds"), self.link.user)
        self.reload()
        self.sent.append(item)
        self._save()
        where = rows[0].get("onde")
        if where != [MIDDLE] and where != MIDDLE:  # nunca nas pontas, que são do açougue
            self.remove(item)
            raise CissError("O site ia mostrar o vídeo também nas pontas, por cima da tabela do açougue. Tirei o vídeo; nada mudou nas TVs.")
        return item

    def _arrived(self, name: str) -> dict | None:
        try:
            data = self._list()
        except CissError:
            return None
        return data if any(Path(name).stem in f"{row.get('nome')} {row.get('id')} {row.get('url')}" for row in self._rows(data)) else None

    # ---- Tirar ---------------------------------------------------------------------
    def expired(self, today: date | None = None) -> list[Sent]:
        limit = (today or date.today()).isoformat()
        return [item for item in self.sent if item.until < limit]

    def remove(self, item: Sent) -> None:
        """Tira só este vídeo, e só se o que está no site for mesmo ele. O site guarda por 30 dias na lixeira."""
        rows = self._rows(self._list())
        row = next((row for row in rows if self._is(row, item)), None)
        if row is not None:
            for body in ({"arquivo": item.id}, None):  # o site lê o pedido em JSON ou como formulário
                try:
                    self._ask("remove", body=body, form=None if body else {"arquivo": item.id})
                except NeedLogin:
                    raise
                except CissError:
                    pass
                if not any(self._is(row, item) for row in self._rows(self._list())):
                    break
            else:
                raise CissError(f"Não consegui tirar o vídeo {item.name} das TVs. Tire pelo site das TVs.")
        self.reload()
        self.sent = [other for other in self.sent if other.id != item.id]
        self._save()

    def tidy(self, today: date | None = None) -> list[Sent]:
        """Tira os vídeos que passaram da data. Devolve quais saíram; se um não sair, tira os outros antes de avisar."""
        self.reload()
        gone, stuck = [], None
        for item in self.expired(today):
            try:
                self.remove(item)
            except NeedLogin:
                raise
            except CissError as error:
                stuck = stuck or error
            else:
                gone.append(item)
        if stuck is not None:
            raise stuck
        return gone

    # ---- Rede ------------------------------------------------------------------------
    def _ask(self, what: str, *, body: dict | None = None, form: dict | None = None, video: Path | None = None, name: str = "", tell=None) -> dict:
        if not self.link.cookie:
            raise NeedLogin("Entre nas Ferramentas SR para mandar às TVs.")
        method, path = _ALLOWED[what]
        headers = {"Accept": "application/json", "User-Agent": "SR Studio", "Cookie": self.link.cookie}
        data: bytes | _Body | None = None
        if video is not None:
            mark = uuid4().hex
            data = _Body(f'--{mark}\r\nContent-Disposition: form-data; name="arquivos"; filename="{name}"\r\nContent-Type: video/mp4\r\n\r\n'.encode(), video, f"\r\n--{mark}--\r\n".encode(), tell)
            headers |= {"Content-Type": f"multipart/form-data; boundary={mark}", "Content-Length": str(data.total)}
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        elif form is not None:
            data, headers["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
        url = f"http://{clean_address(self.link.address)}:{PORT}{path}"
        try:
            with build_opener(ProxyHandler({}), _Stay()).open(Request(url, data=data, headers=headers, method=method), timeout=300 if video else 25) as answer:
                raw = answer.read(_MOST)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            if code == 401 or code in (301, 302, 303, 307, 308):
                raise NeedLogin("O acesso às Ferramentas SR venceu. Entre de novo.") from None
            if code == 403:
                raise CissError("Seu usuário não pode mexer nas TVs. Fale com quem cuida das Ferramentas SR.") from None
            raise CissError(f"O site das TVs não respondeu como esperado ({code}).") from None
        except (URLError, OSError) as exc:
            raise CissError("Não consegui falar com o site das TVs. Confira se este computador está na rede da loja.") from exc
        finally:
            if isinstance(data, _Body):
                data.close()
        try:
            found = json.loads(raw.decode("utf-8")) if raw.strip() else {}
        except ValueError as exc:
            raise CissError(ODD) from exc
        return found if isinstance(found, dict) else {}


def default_until(text: str, today: date | None = None) -> date:
    """O último dia da validade do encarte; sem ela, amanhã."""
    from srstudio.posters.validity import validity_end

    today = today or date.today()
    found = validity_end(text)
    return found if found is not None and found >= today else today + timedelta(days=1)


__all__ = ["Sent", "TvSite", "default_until", "site_name"]
