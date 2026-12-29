"""Faz no PC o que foi pedido pelo celular: encarte da planilha e foto de produto.

Um pedido por vez, em outro processo, para o SR Studio continuar respondendo. Só trabalha com a sincronização HTTPS
ligada; com o PC desligado, os pedidos esperam na loja.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import threading
from collections import deque
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from srstudio.access import fit_text
from srstudio.mobile.cloud import NoRedirect, RelayConnection, RelayOffline

LARGEST = 15 * 1024 * 1024
TIMEOUT = 15 * 60


def fetch(relay: RelayConnection, url: str, size: int, target: Path) -> None:
    """Baixa o arquivo do pedido, só do servidor da loja e só se vier inteiro."""
    if not url.startswith("https://") or urlsplit(url).netloc.lower() != urlsplit(relay.origin).netloc.lower():
        raise ValueError("O servidor mandou um endereço de arquivo inválido.")
    if not 0 < size <= LARGEST:
        raise ValueError("O arquivo do pedido é grande demais.")
    try:
        with build_opener(NoRedirect).open(Request(url), timeout=60) as response:
            data = response.read(size + 1)
    except (HTTPError, URLError, HTTPException, TimeoutError, OSError) as exc:
        raise RelayOffline("Não consegui baixar o arquivo do pedido.") from exc
    if len(data) != size:
        raise RelayOffline("O arquivo do pedido veio incompleto.")
    target.write_bytes(data)


def run_host(request: dict[str, Any], folder: Path, *, command: list[str] | None = None, timeout: float = TIMEOUT) -> dict[str, Any]:
    """Chama o estúdio sem janela e lê a resposta."""
    if command is None:
        from srstudio.graphics2.studio_bridge import _host_command
        command = _host_command()
    if not command:
        raise ValueError("O estúdio de encartes não está instalado neste PC.")
    source, target = folder / "pedido.json", folder / "resposta.json"
    source.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
    options: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": os.environ.copy()}
    if os.name == "nt":
        # Prioridade baixa: quem está usando o PC não sente o encarte sendo montado.
        options["creationflags"] = int(getattr(subprocess, "CREATE_NO_WINDOW", 0)) | int(getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    try:
        subprocess.run([*command, "--mobile-job", str(source), str(target)], timeout=timeout, check=False, **options)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("O PC demorou demais neste pedido.") from exc
    except OSError as exc:
        raise ValueError("O PC não conseguiu abrir o estúdio de encartes.") from exc
    try:
        answer = json.loads(target.read_text(encoding="utf-8"))
        return answer if isinstance(answer, dict) else {"ok": False, "message": "O estúdio respondeu de forma inesperada."}
    except (OSError, ValueError):
        return {"ok": False, "message": "O estúdio fechou antes de terminar."}


class JobWorker:
    """Pergunta por pedidos junto com a sincronização dos cartazes."""

    def __init__(self, *, host: Callable[[dict[str, Any], Path], dict[str, Any]] = run_host, options: Callable[[], dict[str, Any]] | None = None, local=None) -> None:
        self.host, self.options = host, options
        self.local = local  # as listas do Montador (mobile.lists), feitas aqui mesmo, sem abrir o estúdio
        self._told: dict[str, Any] = {}
        self.state = ""
        self.finished: deque[tuple[dict[str, Any], dict[str, Any]]] = deque(maxlen=20)  # a janela lê daqui; outra linha não pode mexer no Tk
        self._busy = threading.Lock()
        self._introduced = False
        self._supported = True

    @property
    def busy(self) -> bool:
        return self._busy.locked()

    def poll(self, relay: RelayConnection, instance: str) -> None:
        """Chamado a cada sincronização. Não espera o pedido terminar."""
        if not self._supported or not self._busy.acquire(blocking=False):
            if self._supported:  # ocupado: só avisa que o PC continua ligado
                self._alive(relay, instance)
            return
        try:
            # Na primeira vez depois de abrir: o que este PC sabe montar, e o pedido que ficou pela metade volta para a fila.
            data: dict[str, Any] = {} if self._introduced else {"fresh": True}
            board = self._board()
            if (not self._introduced or board != self._told) and (self.options is not None or board):
                data["options"] = {**(self.options() if self.options is not None else {}), **board}
            answer = relay.call("POST", "jobs", data, instance, explain=True)
            self._introduced, self._told = True, board
            job = answer.get("job")
        except ValueError as exc:
            if "incompatível" in str(exc):  # servidor sem esta parte
                self._supported = False
            self._busy.release()
            return
        except Exception:
            self._busy.release()
            raise
        if not isinstance(job, dict):
            self._busy.release()
            return
        threading.Thread(target=self._work, args=(relay, instance, job), name="sr-mobile-job", daemon=True).start()

    def _board(self) -> dict[str, Any]:
        try:
            return self.local.board() if self.local is not None else {}
        except Exception:  # noqa: BLE001 - uma lista estragada não pode parar os pedidos do celular
            logging.getLogger(__name__).exception("Listas para o celular")
            return self._told

    @staticmethod
    def _alive(relay: RelayConnection, instance: str) -> None:
        try:
            relay.call("POST", "jobs/alive", {}, instance)
        except ValueError:
            pass

    def _work(self, relay: RelayConnection, instance: str, job: dict[str, Any]) -> None:
        try:
            self.state = f"Fazendo o pedido de {job.get('display_name') or 'alguém'}: {job.get('title') or ''}"
            answer: dict[str, Any] = {"ok": False, "message": "O PC não conseguiu terminar."}
            try:
                with tempfile.TemporaryDirectory(prefix="sr-pedido-") as name:
                    folder, file = Path(name), dict(job.get("file") or {})
                    target = folder / Path(str(file.get("file") or "arquivo")).name
                    fetch(relay, str(job.get("url") or ""), int(file.get("size") or 0), target)
                    answer = self.local.run(job, target) if self.local is not None and self.local.handles(job) else self.host({"job": job, "file": str(target)}, folder)
            except RelayOffline:
                return  # fica "trabalhando"; a loja devolve para a fila sozinha
            except (ValueError, OSError) as exc:
                answer = {"ok": False, "message": str(exc) if isinstance(exc, ValueError) else "O PC ficou sem espaço ou sem acesso à pasta."}
            except Exception:  # noqa: BLE001 - quem pediu pelo celular precisa de resposta, e não ficar esperando
                logging.getLogger(__name__).exception("Pedido do celular")
            self._answer(relay, instance, job, answer)
            self.finished.append((job, answer))
        finally:
            self.state = ""
            self._busy.release()

    @staticmethod
    def _answer(relay: RelayConnection, instance: str, job: dict[str, Any], answer: dict[str, Any]) -> None:
        data = {"id": str(job["id"]), "status": "done" if answer.get("ok") else "failed", "message": fit_text(" ".join(str(answer.get("message") or "").split()), 300)}
        if answer.get("flyer_id"):
            data["flyer_id"] = str(answer["flyer_id"])
        for wait in (0, 5, 20):
            threading.Event().wait(wait)
            try:
                relay.call("POST", "jobs/update", data, instance, explain=True)
                return
            except RelayOffline:
                continue
            except ValueError:
                return


__all__ = ["JobWorker", "fetch", "run_host"]
