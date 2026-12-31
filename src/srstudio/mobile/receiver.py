from __future__ import annotations

import ipaddress
import json
import secrets
import socket
import sqlite3
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from srstudio.mobile.catalog import PosterCatalog
from srstudio.mobile.requests import CatalogSelection, InvalidRequest, PosterRequest, RequestStore
from srstudio.posters import PosterKind

PORT = 8765
REQUEST_PATH = "/v1/poster-requests"
CAPABILITIES_PATH = "/v1/capabilities"
CAPABILITIES = {
    "protocol": 1,
    "features": ["manual_requests", "catalog_selection", "idempotent_retry"],
    "request_statuses": ["pending", "approved", "rejected", "printing", "sent"],
}
CATALOG_PATHS = {
    "/v1/poster-catalog/promotions": PosterKind.PROMOTION,
    "/v1/poster-catalog/wholesale": PosterKind.WHOLESALE,
}
MAX_REQUEST = 512 * 1024
PRIVATE_NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def local_addresses() -> tuple[str, ...]:
    addresses = set(socket.gethostbyname_ex(socket.gethostname())[2])
    return tuple(sorted(address for address in addresses if is_private_address(address)))


def is_private_address(address: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return any(ip in network for network in PRIVATE_NETWORKS)


class RequestServer(ThreadingHTTPServer):
    """Uma linha por celular: um aparelho com sinal ruim não deixa os outros esperando."""

    def __init__(self, address: tuple[str, int], store: RequestStore, code: str, catalog: PosterCatalog | None = None) -> None:
        self.store = store
        self.code = code
        self.catalog = catalog if catalog is not None else PosterCatalog()
        super().__init__(address, RequestHandler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(2)
        return client, address


class RequestHandler(BaseHTTPRequestHandler):
    server: RequestServer

    def _authorized(self) -> bool:
        authorization = self.headers.get("Authorization", "").encode("utf-8")
        if secrets.compare_digest(authorization, f"Bearer {self.server.code}".encode("ascii")):
            return True
        self._discard_body()
        self._reply(HTTPStatus.UNAUTHORIZED, error="Código de conexão inválido ou expirado.")
        return False

    def _discard_body(self) -> None:
        """Lê o que o celular mandou antes de recusar. Sem isso o Windows corta a conexão e o motivo não chega."""
        length = self.headers.get("Content-Length", "")
        if length.isascii() and length.isdecimal() and len(length) <= 6 and int(length) <= MAX_REQUEST:
            try:
                self.rfile.read(int(length))
            except OSError:  # inclui o tempo esgotado
                pass

    def do_GET(self) -> None:
        if self.path == CAPABILITIES_PATH:
            if self._authorized():
                self._reply(HTTPStatus.OK, **CAPABILITIES)
            return
        kind = CATALOG_PATHS.get(self.path)
        if kind is None:
            self._reply(HTTPStatus.NOT_FOUND, error="Endereço de catálogo inválido.")
        elif self._authorized():
            self._reply(HTTPStatus.OK, **self.server.catalog.public(kind))

    def do_POST(self) -> None:
        if self.path != REQUEST_PATH:
            self._discard_body()
            self._reply(HTTPStatus.NOT_FOUND, error="Endereço de solicitação inválido.")
            return
        if not self._authorized():
            return
        if self.headers.get_content_type() != "application/json":
            self._discard_body()
            self._reply(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, error="Formato da solicitação inválido.")
            return
        lengths = self.headers.get_all("Content-Length", [])
        length = lengths[0] if len(lengths) == 1 else ""
        if self.headers.get("Transfer-Encoding") or not length.isascii() or not length.isdecimal() or len(length) > 6:
            self._reply(HTTPStatus.BAD_REQUEST, error="Tamanho da solicitação inválido.")
            return
        size = int(length)
        if not 0 < size <= MAX_REQUEST:
            self._reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, error="Solicitação muito grande.")
            return
        try:
            raw = self.rfile.read(size)
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and "items" in data:
                request = CatalogSelection.parse(data)
            else:
                request = PosterRequest.parse(data)
        except (ValueError, RecursionError, TimeoutError) as exc:
            error = str(exc) if isinstance(exc, InvalidRequest) else "Dados da solicitação inválidos."
            self._reply(HTTPStatus.BAD_REQUEST, error=error)
            return
        try:
            if isinstance(request, CatalogSelection):
                status, created = self.server.store.submit_catalog(request, self.server.catalog)
            else:
                status, created = self.server.store.submit(request)
        except InvalidRequest as exc:
            self._reply(HTTPStatus.CONFLICT, error=str(exc))
            return
        except sqlite3.Error:
            self._reply(HTTPStatus.SERVICE_UNAVAILABLE, error="Fila temporariamente indisponível. Tente novamente.")
            return
        self._reply(HTTPStatus.CREATED if created else HTTPStatus.OK, id=request.id, status=status)

    def _reply(self, http_status: HTTPStatus, **data) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(http_status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (OSError, TimeoutError):
            pass

    def log_message(self, *args) -> None:
        pass


class RequestReceiver:
    def __init__(self, store: RequestStore) -> None:
        self.store = store
        self.catalog = PosterCatalog()
        self.server: RequestServer | None = None
        self._stopped = threading.Event()
        self._stopped.set()

    def start(self, address: str) -> str:
        if self.server is not None:
            raise ValueError("O recebimento já está ativo.")
        if not self._stopped.is_set():
            raise ValueError("O recebimento está encerrando. Aguarde e tente novamente.")
        if not is_private_address(address):
            raise ValueError("Informe um IPv4 privado do PC conectado à rede da loja.")
        server = RequestServer((address, PORT), self.store, secrets.token_urlsafe(18), self.catalog)
        self.server = server
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
        return self.connection

    @property
    def connection(self) -> str:
        if self.server is None:
            return ""
        address, port = self.server.server_address
        return f"{address}:{port}/{self.server.code}"

    def stop(self) -> None:
        if self.server is not None:
            server, self.server = self.server, None
            self._stopped.clear()

            def close() -> None:
                try:
                    server.shutdown()
                    server.server_close()
                finally:
                    self._stopped.set()

            threading.Thread(target=close, daemon=True).start()
