"""Manda os encartes prontos para o aplicativo, pela mesma conexão HTTPS dos pedidos."""
from __future__ import annotations

import json
import tempfile
from collections.abc import Callable, Iterable
from http.client import HTTPException
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from uuid import uuid4

from srstudio.access import fit_text
from srstudio.mobile.cloud import NoRedirect, RelayConnection

MAX_PAGE = 15 * 1024 * 1024
MAX_PAGES = 60
NOT_READY = ("O celular ainda não está conectado a este PC. No SR Studio, abra Solicitações Android → Conexões "
             "e ative a sincronização HTTPS.")


def settings_path() -> Path:
    return Path.home() / ".srstudio5" / "android-requests" / "cloud.json"


def connection(path: Path | None = None) -> tuple[RelayConnection, str]:
    """A conexão que o SR Studio já usa para os pedidos. Só lê: quem configura é a tela de Solicitações."""
    try:
        data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
        return RelayConnection.parse(str(data["connection"])), str(data["instance"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(NOT_READY) from exc


def _call(relay: RelayConnection, instance: str, path: str, data: dict) -> dict:
    request = Request(f"{relay.origin}/v1/stores/{relay.store}/v1/desktop/{path}", method="POST",
                      data=json.dumps(data, ensure_ascii=False).encode(),
                      headers={"Authorization": f"Bearer {relay.token}", "X-SR-PC": instance, "Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=30) as response:
            raw = response.read(4 * 1024 * 1024)
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise ConnectionError("resposta que não é da loja") from exc
    except HTTPError as exc:
        with exc:
            if exc.code == 404:
                raise ValueError("O servidor da loja ainda não tem a área de encartes.") from exc
            try:
                message = str(json.loads(exc.read(65536)).get("error") or "")
            except (ValueError, AttributeError, OSError):
                message = ""
            raise ValueError(message or "O servidor da loja não aceitou os encartes. Tente de novo.") from exc
    except (URLError, TimeoutError, HTTPException, OSError) as exc:
        raise ValueError("Sem acesso à internet para enviar os encartes. Confira a conexão e tente de novo.") from exc


def _upload(relay: RelayConnection, url: str, file: Path, kind: str) -> None:
    # As páginas só vão para o mesmo servidor da loja, nunca para outro endereço.
    if not url.startswith("https://") or urlsplit(url).netloc.lower() != urlsplit(relay.origin).netloc.lower():
        raise ValueError("O servidor devolveu um endereço de envio inválido.")
    payload = file.read_bytes()
    for attempt in range(3):
        request = Request(url, data=payload, method="PUT", headers={"Content-Type": kind, "x-upsert": "true"})
        try:
            with build_opener(NoRedirect).open(request, timeout=90) as response:
                response.read(65536)
            return
        except HTTPError as exc:
            exc.close()
            if exc.code < 500 and exc.code != 429:
                raise ValueError(f"O servidor recusou a página {file.name}.") from exc
            failure: Exception = exc
        except (URLError, TimeoutError, HTTPException, OSError) as exc:
            failure = exc
        if attempt < 2:
            sleep(1.5 * (attempt + 1))
    raise ValueError(f"A internet caiu ao enviar {file.name}. Tente de novo.") from failure


def send_files(title: str, files: list[tuple[Path, int, int]], *, settings: Path | None = None,
               progress: Callable[[int, int], None] | None = None, author: str = "", author_name: str = "", approved: bool = True) -> str:
    """Envia arquivos já exportados. O celular só vê o encarte quando a última página chega inteira."""
    relay, instance = connection(settings)
    if not 0 < len(files) <= MAX_PAGES:
        raise ValueError(f"Compartilhe de 1 a {MAX_PAGES} páginas por vez.")
    pages = []
    for file, width, height in files:
        size = file.stat().st_size
        if size > MAX_PAGE:
            raise ValueError(f"A página {file.name} ficou grande demais para o celular.")
        pages.append({"name": fit_text(file.name, 90), "type": "image/png" if file.suffix.lower() == ".png" else "image/jpeg",
                      "size": size, "width": width, "height": height})
    flyer = str(uuid4())
    # Sem aprovação, só quem fez e quem aprova veem até alguém decidir.
    who = {"author": fit_text(author, 40), "author_name": fit_text(author_name, 80), "status": "approved" if approved else "pending"} if author or not approved else {}
    answer = _call(relay, instance, "flyers", {"id": flyer, "title": fit_text(title, 120) or "Encarte", "pages": pages, **who})
    uploads = answer.get("uploads")
    if not isinstance(uploads, list) or len(uploads) != len(files):
        raise ValueError("O servidor da loja respondeu de forma inesperada.")
    for number, ((file, _w, _h), page, url) in enumerate(zip(files, pages, uploads, strict=True), 1):
        if progress is not None:
            progress(number, len(files))
        _upload(relay, str(url), file, page["type"])
    _call(relay, instance, "flyers/ready", {"id": flyer})
    return flyer


def share_document(document, *, indices: Iterable[int] | None = None, settings: Path | None = None, progress: Callable[[str], None] | None = None,
                   title: str = "", author: str = "", author_name: str = "", approved: bool = True, with_id: bool = False) -> tuple:
    """Exporta em JPG de alta qualidade e manda para o app. Devolve o título, quantas páginas foram e, se pedido, o número do encarte."""
    from srstudio.graphics2.export_center import export_images
    connection(settings)  # avisa antes de gerar as imagens, que demoram
    say = progress or (lambda _text: None)
    with tempfile.TemporaryDirectory(prefix="sr-encartes-") as folder:
        out, reports = export_images(document, Path(folder), image_format="jpg", quality_name="alta", indices=indices,
                                     progress=lambda done, total, _name: say(f"Preparando {done} de {total} para o celular"))
        flyer = send_files(title or out.name, [(Path(r.output), r.width, r.height) for r in reports], settings=settings,
                           progress=lambda done, total: say(f"Enviando {done} de {total} para o celular"), author=author, author_name=author_name, approved=approved)
        return (title or out.name, len(reports), flyer) if with_id else (title or out.name, len(reports))
