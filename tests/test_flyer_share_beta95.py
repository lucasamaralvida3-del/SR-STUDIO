"""Encartes do estúdio para o celular, com um servidor HTTPS de verdade no lugar do da loja."""
from __future__ import annotations

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from shutil import which
from ssl import PROTOCOL_TLS_SERVER, SSLContext

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402
from test_photo_direct_editing import _center, _errors, _item, _wait, editor  # noqa: E402, F401

from srstudio.mobile import flyer_share  # noqa: E402

INSTANCE = "00000000-0000-0000-0000-000000000003"


@pytest.fixture
def relay(tmp_path, monkeypatch):
    openssl = which("openssl")
    if not openssl:
        pytest.skip("OpenSSL necessário para o certificado HTTPS do teste")
    cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(cert), "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1")
    monkeypatch.setattr(flyer_share, "sleep", lambda _s: None)
    state = {"created": None, "files": {}, "ready": [], "fail": 0, "status": 200, "host": "", "headers": []}

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, status, data):
            raw = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self):
            return self.rfile.read(int(self.headers["Content-Length"]))

        def do_POST(self):
            data = json.loads(self._body())
            state["headers"].append((self.headers["Authorization"], self.headers["X-SR-PC"]))
            if state["status"] != 200:
                return self._answer(state["status"], {"error": "Faltam 1 página(s). Envie de novo."})
            if self.path.endswith("/desktop/flyers"):
                state["created"] = data
                host = state["host"] or f"localhost:{self.server.server_port}"
                return self._answer(200, {"id": data["id"], "uploads": [f"https://{host}/put/{i}" for i, _ in enumerate(data["pages"])]})
            state["ready"].append(data["id"])
            return self._answer(200, {"id": data["id"]})

        def do_PUT(self):
            raw = self._body()
            assert not self.headers["Authorization"]  # o código do PC não vai para o Storage
            if state["fail"]:
                state["fail"] -= 1
                return self._answer(503, {})
            state["files"][self.path] = raw
            return self._answer(200, {})

        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    context = SSLContext(PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = tmp_path / "cloud.json"
    settings.write_text(json.dumps({"connection": f"https://localhost:{server.server_port}/functions/v1/sr-relay/{'0' * 23}3/{'d' * 43}",
                                    "instance": INSTANCE, "android": "a" * 43, "enabled": True}), encoding="utf-8")
    state["settings"] = settings
    yield state
    server.shutdown()


def _files(tmp_path, count=2):
    files = []
    for number in range(1, count + 1):
        path = tmp_path / f"{number:02d} Quinta Filé {number}.jpg"
        Image.new("RGB", (40, 50), (number * 40, 0, 0)).save(path)
        files.append((path, 40, 50))
    return files


def test_pages_arrive_whole_and_only_then_are_published(tmp_path, relay) -> None:
    files, steps = _files(tmp_path), []
    flyer = flyer_share.send_files("Quinta Filé 17-12-2026", files, settings=relay["settings"], progress=lambda *s: steps.append(s))
    assert relay["created"]["title"] == "Quinta Filé 17-12-2026" and relay["ready"] == [flyer] and steps == [(1, 2), (2, 2)]
    assert [relay["files"][f"/put/{i}"] for i in range(2)] == [f[0].read_bytes() for f in files]
    assert relay["created"]["pages"][0] == {"name": "01 Quinta Filé 1.jpg", "type": "image/jpeg", "size": files[0][0].stat().st_size,
                                            "width": 40, "height": 50}
    assert set(relay["headers"]) == {("Bearer " + "d" * 43, INSTANCE)}


def test_a_short_network_failure_is_retried(tmp_path, relay) -> None:
    relay["fail"] = 2
    flyer_share.send_files("T", _files(tmp_path), settings=relay["settings"])
    assert len(relay["files"]) == 2 and relay["ready"]


def test_unfinished_upload_is_not_published(tmp_path, relay) -> None:
    relay["fail"] = 3
    with pytest.raises(ValueError, match="internet caiu"):
        flyer_share.send_files("T", _files(tmp_path), settings=relay["settings"])
    assert not relay["ready"]


def test_server_message_and_old_server_are_explained(tmp_path, relay) -> None:
    relay["status"] = 409
    with pytest.raises(ValueError, match="Envie de novo"):
        flyer_share.send_files("T", _files(tmp_path), settings=relay["settings"])
    relay["status"] = 404
    with pytest.raises(ValueError, match="ainda não tem"):
        flyer_share.send_files("T", _files(tmp_path), settings=relay["settings"])


def test_pages_never_go_to_another_server(tmp_path, relay) -> None:
    relay["host"] = "localhost.evil.com"
    with pytest.raises(ValueError, match="inválido"):
        flyer_share.send_files("T", _files(tmp_path), settings=relay["settings"])
    assert not relay["files"]


def test_without_connection_the_user_is_told_where_to_turn_it_on(tmp_path) -> None:
    from srstudio.graphics2.model import GraphicsDocument
    with pytest.raises(ValueError, match="Solicitações Android"):
        flyer_share.share_document(GraphicsDocument(), settings=tmp_path / "nada.json")


def test_a_real_flyer_goes_to_the_phone(relay) -> None:
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QGuiApplication
    from test_photo_clearance import _flyer
    _app = QGuiApplication.instance() or QGuiApplication([])
    said = []
    title, count = flyer_share.share_document(_flyer(11).document, settings=relay["settings"], progress=said.append)
    assert count == len(relay["files"]) >= 1 and relay["created"]["title"] == title
    assert relay["created"]["pages"][0]["width"] == 3375
    assert any("Preparando" in text for text in said) and any("Enviando" in text for text in said)


def test_share_button_by_mouse(editor) -> None:  # noqa: F811
    from PySide6.QtCore import QObject, Qt
    from PySide6.QtTest import QTest
    app, window, _bridge, problems, _engine = editor
    window.resize(1600, 950)
    window.setProperty("exportFormat", "jpg")
    _wait(app, 150)
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(_item(window, "exportButton")))
    _wait(app, 350)
    button = _item(window, "shareAppButton")
    assert button.isVisible() and "Compartilhar com o app" in button.property("label")
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, _center(button))
    _wait(app, 250)
    assert not window.findChild(QObject, "exportDialog").property("visible")
    shared = getattr(_bridge, "shared", [])
    assert shared == [True] or window.property("pendingExport") == "app"  # direto, ou conferindo antes
    window.setProperty("pendingExport", "")
    window.setProperty("showCheck", False)
    assert not _errors(problems)
