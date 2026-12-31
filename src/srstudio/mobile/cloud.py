from __future__ import annotations

import json
import logging
import platform
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

_CONNECTION = re.compile(
    r"https://([a-zA-Z0-9.-]+(?::[0-9]{1,5})?)(/functions/v1/sr-relay)?/([0-9a-f]{24})/([A-Za-z0-9_-]{43})"
)
MAX_RESPONSE = 32 * 1024 * 1024


class RelayOffline(ConnectionError, ValueError):
    """A fila não respondeu; diferente de ela responder que não."""


class OtherPc(ValueError):
    """A conexão está certa, mas quem recebe os pedidos do celular é outro PC da loja."""


class WrongStoreCode(ValueError):
    """O código colado neste PC não é o da loja (ou é o do celular)."""


def pc_name() -> str:
    """O nome deste computador, para a lista de PCs da loja."""
    return "".join(char for char in platform.node() if char.isprintable()).strip()[:60]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class RelayConnection:
    origin: str
    store: str
    token: str

    @classmethod
    def parse(cls, value: str) -> RelayConnection:
        match = _CONNECTION.fullmatch(value.strip())
        if not match:
            raise ValueError("Cole a conexão HTTPS do PC fornecida pela hospedagem.")
        origin = "https://" + match[1].lower()
        parsed = urlsplit(origin)
        if not parsed.hostname or parsed.port == 0:
            raise ValueError("Endereço HTTPS inválido.")
        return cls(origin + (match[2] or ""), match[3], match[4])

    def code(self, token: str | None = None) -> str:
        return f"{self.origin}/{self.store}/{token or self.token}"

    def call(self, method: str, path: str, data: dict, instance: str, *, explain: bool = False) -> dict:
        """``explain``: a recusa vem com as palavras do servidor (contas e acesso)."""
        request = Request(
            f"{self.origin}/v1/stores/{self.store}/v1/desktop/{path}",
            data=None if method == "GET" else json.dumps(data, ensure_ascii=False).encode(), method=method,
            headers={
                "Authorization": f"Bearer {self.token}", "X-SR-PC": instance,
                "Content-Type": "application/json",
            },
        )
        try:
            with build_opener(NoRedirect).open(request, timeout=12) as response:
                raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError("A resposta da fila é muito grande.")
            try:
                return json.loads(raw)
            except ValueError as exc:  # página de login do Wi-Fi ou aviso do provedor no lugar da resposta
                raise RelayOffline("A internet respondeu outra coisa no lugar da fila. Tentando novamente.") from exc
        except HTTPError as exc:
            with exc:
                if explain and 400 <= exc.code < 500 and exc.code != 404:
                    try:
                        answer = json.loads(exc.read(65536))
                        said, reason = str(answer.get("error") or ""), answer.get("reason")
                    except (OSError, ValueError, AttributeError):
                        said, reason = "", None
                    if reason == "store_code":
                        raise WrongStoreCode(said) from exc
                    raise ValueError(said or "O servidor da loja recusou os dados.") from exc
                if explain and exc.code == 404:  # o PC atualiza antes do servidor: diz isso, sem parecer defeito
                    raise ValueError("Esta função ainda não foi ligada no servidor da loja. Nada mudou.") from exc
                if exc.code == 401:
                    raise ValueError("A hospedagem recusou o código do PC.") from exc
                if exc.code == 409:
                    raise OtherPc("Esta conexão já está vinculada a outro PC.") from exc
                if exc.code in {400, 404, 413, 415}:
                    raise ValueError("A fila recusou os dados ou usa uma versão incompatível.") from exc
                raise RelayOffline("Fila HTTPS temporariamente indisponível.") from exc
        except (URLError, HTTPException, TimeoutError, ConnectionError) as exc:  # HTTPException: a resposta veio pela metade
            if isinstance(exc, RelayOffline):
                raise
            raise RelayOffline("Sem acesso à fila HTTPS. Tentando novamente.") from exc


class CloudSync:
    def __init__(self, path: Path, store, catalog) -> None:
        self.path = path
        self.store = store
        self.catalog = catalog
        self.state = "Sincronização pausada."
        try:
            self.settings = self._load()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.settings = {}
            self.state = "Configuração da fila indisponível. Configure novamente o PC."
        self._confirmed = ""
        self.extra = False  # outro PC da loja é o principal: aqui valem as contas e os encartes, não os pedidos
        self.jobs = None  # quem faz os pedidos de encarte e foto do celular (mobile.jobs.JobWorker)
        self._failures: dict[str, str] = {}
        self._tell_again = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    @property
    def failures(self) -> tuple[tuple[str, str], ...]:
        with self._lock:
            return tuple(self._failures.items())

    @property
    def pairing(self) -> str:
        with self._lock:
            if not self._confirmed or self._confirmed != self.settings.get("android"):
                return ""
            code = self.settings.get("connection", "")
            return RelayConnection.parse(code).code(self._confirmed)

    def _load(self) -> dict:
        if not self.path.is_file():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Configuração HTTPS inválida.")
        if data.get("connection"):
            RelayConnection.parse(data["connection"])
            if not re.fullmatch(r"[0-9a-f-]{36}", data["instance"]) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", data["android"]):
                raise ValueError("Configuração HTTPS inválida.")
        return data

    def _save(self, settings: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                json.dump(settings, file)
            except BaseException:
                file.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)
        self.settings = settings

    def configure(self, code: str) -> None:
        connection = RelayConnection.parse(code)
        if self._thread and self._thread.is_alive():
            raise ValueError("Pause a sincronização e aguarde a conexão terminar.")
        with self._lock:
            if self.settings.get("connection") == connection.code():
                return
            if self.settings.get("connection"):
                previous = RelayConnection.parse(self.settings["connection"])
                same_store = (previous.origin, previous.store) == (connection.origin, connection.store)
            else:
                same_store = False
            self._confirmed = ""
            self._save({
                "connection": connection.code(),
                "instance": self.settings["instance"] if same_store else str(uuid4()),
                "android": self.settings["android"] if same_store else secrets.token_urlsafe(32),
                "enabled": False,
            })

    def relink(self, code: str) -> None:
        """Liga este PC à loja, mesmo que um código errado já esteja tentando conectar."""
        RelayConnection.parse(code)
        self.stop(persist=False)
        if self._thread is not None:
            self._thread.join(14)
        self.configure(code)
        self.start()

    def renew(self) -> None:
        with self._lock:
            if not self.running:
                raise ValueError("Ative a sincronização antes de trocar o código.")
            if self.extra:
                raise ValueError("Só o PC principal da loja troca o código dos celulares.")
            self._save({**self.settings, "android": secrets.token_urlsafe(32), "renew": True})
            self._confirmed = ""
        self._wake.set()

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            if self._thread and self._thread.is_alive():
                raise ValueError("A conexão anterior ainda está encerrando.")
            if not self.settings.get("connection"):
                raise ValueError("Configure a conexão HTTPS do PC.")
            self._save({**self.settings, "enabled": True})
            self.state = "Conectando à fila HTTPS…"
            self._stop.clear()
            self._wake.clear()
            self._thread = threading.Thread(target=self._run, name="sr-cloud-orders", daemon=True)
            self._thread.start()

    def stop(self, *, persist=True) -> None:
        self._stop.set()
        self._wake.set()
        self.state = "Sincronização pausada."
        if persist:
            with self._lock:
                self._save({**self.settings, "enabled": False})

    def refresh(self) -> None:
        if self.running:
            self._wake.set()

    @staticmethod
    def _send_notes(connection: RelayConnection, instance: str) -> None:
        """Leva o registro deste PC para a loja. Servidor antigo não conhece; aí as anotações esperam aqui."""
        from srstudio.access import send_notes
        try:
            while send_notes(lambda rows: connection.call("POST", "log", {"events": rows}, instance)) == 100:
                pass
        except (OSError, ValueError):
            pass

    def _tell_outcomes(self, connection: RelayConnection, instance: str, told: dict[str, tuple[str, str]]) -> None:
        """Conta ao celular o que foi aprovado, recusado ou impresso. Servidor antigo não conhece: tenta de novo mais tarde."""
        if time.monotonic() < self._tell_again:
            return
        news = [(key, value) for key, value in self.store.outcomes().items() if told.get(key, ("pending", "")) != value]
        for start in range(0, len(news), 100):
            part = news[start:start + 100]
            try:
                connection.call("POST", "orders", {"orders": [{"id": key, "status": status, "note": note} for key, (status, note) in part]}, instance)
            except ValueError as exc:
                if isinstance(exc, RelayOffline):
                    raise
                self._tell_again = time.monotonic() + 1800
                return
            told.update(part)

    def _run(self) -> None:
        upload_digest = None
        told: dict[str, tuple[str, str]] = {}
        last_code = ""
        while not self._stop.is_set():
            self._wake.clear()
            with self._lock:
                settings = dict(self.settings)
            try:
                connection = RelayConnection.parse(settings["connection"])
                instance = settings["instance"]
                code = settings["android"]
                if code != last_code:
                    paired = connection.call("PUT", "pairing", {"android": code, **({"renew": True} if settings.get("renew") else {})}, instance)
                    last_code = code
                    kept = isinstance(paired, dict) and paired.get("kept") is True  # virou o principal: os celulares seguem com o código de antes
                    with self._lock:
                        if self.settings.get("android") == code:
                            self._confirmed = "" if kept else code
                            if self.settings.get("renew"):
                                self._save({key: value for key, value in self.settings.items() if key != "renew"})
                self.extra = False
                catalog = self.catalog.export_relay()
                payload = {}
                if catalog or upload_digest is not None:
                    digest = sha256(json.dumps(catalog, ensure_ascii=False, sort_keys=True).encode()).digest()
                    if digest != upload_digest:
                        payload["catalog"] = catalog
                result = connection.call("POST", "sync", payload, instance)
                if self._stop.is_set():
                    return
                if "catalog" in payload:
                    upload_digest = digest
                received = []
                failures = {}
                for order in result["requests"]:
                    request_id = str(order.get("id", "")) if isinstance(order, dict) else ""
                    try:
                        received.append(self.store.receive_synced(order))
                    except (KeyError, TypeError, ValueError) as exc:
                        # Keep the order at the relay for repair; never acknowledge a rejected payload.
                        label = request_id if len(request_id) == 36 else "Protocolo inválido"
                        failures[label] = str(exc)[:180] if isinstance(exc, ValueError) else "Dados incompatíveis."
                with self._lock:
                    self._failures = failures
                if received:
                    connection.call("POST", "ack", {"ids": received}, instance)
                self._tell_outcomes(connection, instance, told)
                self._send_notes(connection, instance)
                if self.jobs is not None:
                    self.jobs.poll(connection, instance)
                self.state = (f"Conectado. {len(failures)} pedido(s) exigem revisão na fila HTTPS."
                              if failures else "Conectado à fila HTTPS.")
            except OtherPc:
                self.extra, last_code, upload_digest = True, "", None
                with self._lock:
                    self._confirmed, self._failures = "", {}
                self._send_notes(connection, instance)
                self.state = "Conectado à loja. Os pedidos do celular chegam no PC principal."
            except Exception as exc:  # noqa: BLE001 - se esta linha parar, nenhum pedido chega mais e a tela não avisa
                if not isinstance(exc, (OSError, ValueError, sqlite3.Error, KeyError, TypeError)):
                    logging.getLogger(__name__).exception("Sincronização com o celular")
                self.state = str(exc) if isinstance(exc, ValueError) else "Não foi possível sincronizar. Tentando novamente."
            if self._stop.is_set():
                self.state = "Sincronização pausada."
                return
            self._wake.wait(60 if self.extra else 20)
