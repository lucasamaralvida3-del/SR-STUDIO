from __future__ import annotations

from datetime import date
import json
from shutil import which
from ssl import PROTOCOL_TLS_SERVER, SSLContext
import subprocess
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4
from wsgiref.simple_server import make_server

import pytest

from srstudio.core.models import Product, StudioProject
from srstudio.mobile.catalog import PosterCatalog
from srstudio.mobile.cloud import CloudSync, RelayConnection
from srstudio.mobile.requests import InvalidRequest, RequestStore
from srstudio.posters import PosterKind


def data_catalog() -> PosterCatalog:
    promo = Product(original_name="SABÃO", campaign="SEGUNDA DA LIMPEZA",
                    validity="14 A 15/12/2026", price="10", image_path="/data/private.png")
    catalog = PosterCatalog()
    catalog.refresh(StudioProject(products=[promo], settings={
        "poster_queues": {"promotion": [promo.id]},
    }), today=date(2026, 12, 14))
    return catalog


def test_https_catalog_snapshot_preserves_public_selection_without_local_paths():
    rows = data_catalog().export_relay()
    assert rows[0]["product"]["image_path"] == ""
    assert "image_path" not in rows[0]["public"]
    catalog = PosterCatalog.from_relay(rows)
    group, = catalog.public(PosterKind.PROMOTION, date(2026, 12, 15))["campaigns"]
    assert group["items"] == [rows[0]["public"]]
    assert catalog.public(PosterKind.PROMOTION, date(2026, 12, 16)) == {"campaigns": []}


def test_receive_same_cloud_order_twice_preserves_approval_and_time(tmp_path):
    order = {"id": str(uuid4()), "created_at": "2026-12-14T16:00:00+00:00", "form": {
        "kind": "promotion", "name": "SEGUNDA DA LIMPEZA", "requester": "Mariana",
        "items": [{"product": data_catalog().export_relay()[0]["product"], "copies": 3}],
    }}
    store = RequestStore(tmp_path / "pedidos.sqlite3")
    assert store.receive_synced(order) == order["id"]
    assert store.approve(order["id"])
    assert store.receive_synced(order) == order["id"]
    row, = store.list()
    assert row["status"] == "approved"
    assert json.loads(row["form"])["items"][0]["copies"] == 3
    order["form"]["items"][0]["copies"] = 2
    with pytest.raises(InvalidRequest, match="protocolo"):
        store.receive_synced(order)


def test_cloud_worker_keeps_desktop_credentials_separate_and_saves_before_ack(tmp_path, monkeypatch):
    openssl = which("openssl")
    if not openssl:
        pytest.skip("OpenSSL necessário para o certificado HTTPS do teste")
    certificate = tmp_path / "test.pem"
    key = tmp_path / "test.key"
    subprocess.run([
        openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
        "-out", str(certificate), "-days", "1", "-subj", "/CN=localhost",
        "-addext", "subjectAltName=DNS:localhost",
    ], check=True, capture_output=True)
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1")
    store = RequestStore(tmp_path / "pc" / "orders.sqlite3")
    request_id = str(uuid4())
    acknowledgements = []
    android_tokens = []

    def relay(environ, start):
        body = json.loads(environ["wsgi.input"].read(int(environ["CONTENT_LENGTH"])))
        operation = environ["PATH_INFO"].rsplit("/", 1)[1]
        assert environ["HTTP_AUTHORIZATION"] == "Bearer " + "d" * 43
        assert environ["HTTP_X_SR_PC"]
        payload = {}
        if operation == "pairing":
            android_tokens.append(body["android"])
            assert android_tokens[-1] != "d" * 43
        if operation == "sync":
            assert body["catalog"]
            payload = {"requests": [{
                "id": request_id, "created_at": "2026-12-14T16:00:00+00:00",
                "form": {"kind": "promotion", "name": "SABÃO", "requester": "Mariana", "unit": "UN", "price": "10"},
            }]}
        if operation == "ack":
            assert store.list()[0]["id"] == request_id
            acknowledgements.extend(body["ids"])
        start("200 OK", [("Content-Type", "application/json")])
        return [json.dumps(payload).encode()]

    ctx = SSLContext(PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certificate, key)
    with make_server("127.0.0.1", 0, relay) as server:
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever)
        thread.start()
        config = tmp_path / "pc" / "cloud.json"
        sync = CloudSync(config, store, data_catalog())
        try:
            url = f"https://localhost:{server.server_port}/functions/v1/sr-relay/{'0' * 24}/{'d' * 43}"
            sync.configure(url)
            sync.start()
            deadline = monotonic() + 30
            while sync.state != "Conectado à fila HTTPS." and monotonic() < deadline:
                sleep(.05)
            assert sync.state == "Conectado à fila HTTPS."
            assert RelayConnection.parse(sync.pairing).token == android_tokens[0]
            assert acknowledgements == [request_id]
        finally:
            sync.stop(persist=False)
            sync._thread.join(timeout=5)
            server.shutdown()
            thread.join(timeout=5)
        assert json.loads(config.read_text())["enabled"] is True


def test_cloud_sync_reports_bad_order_and_acknowledges_valid_order(tmp_path, monkeypatch):
    import srstudio.mobile.cloud as module

    good_id = str(uuid4())
    bad_id = str(uuid4())
    valid = {"id": good_id, "created_at": "2026-12-14T16:00:00+00:00", "form": {
        "kind": "promotion", "name": "SABÃO", "requester": "Mariana", "unit": "UN", "price": "10",
    }}
    invalid = {**valid, "id": bad_id, "form": {"kind": "promotion", "name": "Lista", "requester": "Mariana",
                "items": [{"product": {"unexpected": "field"}, "copies": 1}]}}
    acknowledged = []
    store = RequestStore(tmp_path / "pedidos.sqlite3")
    sync = CloudSync(tmp_path / "cloud.json", store, data_catalog())
    sync.settings = {"connection": "unused", "instance": str(uuid4()), "android": "x" * 43}

    class Connection:
        def call(self, _method, path, data, _instance):
            if path == "sync":
                return {"requests": [invalid, valid]}
            if path == "ack":
                acknowledged.extend(data["ids"])
                sync._stop.set()
            return {}

    monkeypatch.setattr(module.RelayConnection, "parse", lambda _value: Connection())
    sync._run()
    assert acknowledged == [good_id]
    assert [row["id"] for row in store.list()] == [good_id]
    assert sync.failures[0][0] == bad_id
    assert "Produtos" in sync.failures[0][1]
