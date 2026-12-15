from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Thread
from uuid import uuid4

import pytest
from pypdf import PdfReader

from srstudio.mobile import receiver
from srstudio.mobile.printing import prepare_pdf
from srstudio.mobile.receiver import REQUEST_PATH, RequestServer
from srstudio.mobile.requests import InvalidRequest, PosterRequest, RequestStore
from srstudio.posters import PosterKind


def order(**metadata):
    return {
        "id": str(uuid4()), "kind": "promotion", "unit": "UN", "name": "Café torrado 500 g",
        "requester": "Mariana", "price": "22,90", "secondary_price": "19.90", "limit": "2",
        **metadata,
    }


def test_network_accepts_only_requests_and_retry_keeps_one_pending_record(tmp_path):
    store = RequestStore(tmp_path / "requests.sqlite3")
    server = RequestServer(("127.0.0.1", 0), store, "codigo-teste")
    thread = Thread(target=server.serve_forever)
    thread.start()
    payload = order()

    def send(data, *, code="codigo-teste", path=REQUEST_PATH):
        client = HTTPConnection(*server.server_address, timeout=5)
        try:
            client.request("POST", path, json.dumps(data), {
                "Authorization": f"Bearer {code}", "Content-Type": "application/json",
            })
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    try:
        assert send(payload, code="errado")[0] == 401
        assert send(payload, path=f"{REQUEST_PATH}/approve")[0] == 404
        assert send({**payload, "price": "NaN"})[0] == 400
        assert not store.list()
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(send, [payload] * 4))
        assert sorted(status for status, _ in responses) == [200, 200, 200, 201]
        assert all(body == {"id": payload["id"], "status": "pending"} for _, body in responses)
        assert len(store.list()) == 1
        assert send({**payload, "price": "15"})[0] == 409
        assert not store.reserve_print(payload["id"])
        assert store.approve(payload["id"])
        assert send(payload) == (200, {"id": payload["id"], "status": "approved"})
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_approval_and_printing_survive_restart_and_prevent_a_second_send(tmp_path):
    path = tmp_path / "requests.sqlite3"
    store = RequestStore(path)
    request = PosterRequest.parse(order())
    rejected = PosterRequest.parse(order())
    store.submit(request)
    store.submit(rejected)
    assert store.reject(rejected.id)
    assert not store.reserve_print(rejected.id)
    assert not store.approve(rejected.id)
    assert store.approve(request.id)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(store.reserve_print, [request.id] * 4)) == 1
    reopened = RequestStore(path)
    assert {row["id"]: row["status"] for row in reopened.list()}[request.id] == "printing"
    assert not reopened.reserve_print(request.id)
    reopened.finish_print(request.id, sent=False, note="Falha no Windows")
    assert reopened.reserve_print(request.id)
    reopened.finish_print(request.id, sent=True)
    assert not reopened.reserve_print(request.id)
    assert reopened.submit(request) == ("sent", False)


def test_restart_reuses_the_local_port_and_changes_the_connection(tmp_path, monkeypatch):
    instance = receiver.RequestReceiver(RequestStore(tmp_path / "requests.sqlite3"))
    monkeypatch.setattr(receiver, "PORT", 0)
    monkeypatch.setattr(receiver, "is_private_address", lambda address: address == "127.0.0.1")
    try:
        first = instance.start("127.0.0.1")
        host, port = instance.server.server_address
        client = HTTPConnection(host, port, timeout=5)
        try:
            client.request("POST", REQUEST_PATH)
            assert client.getresponse().status == 401
        finally:
            client.close()
        instance.stop()
        assert instance._stopped.wait(5)
        monkeypatch.setattr(receiver, "PORT", port)
        second = instance.start("127.0.0.1")
        assert first.split("/")[0] == second.split("/")[0]
        assert first != second
    finally:
        instance.stop()
        assert instance._stopped.wait(5)


@pytest.mark.parametrize("value", ["0", "1.000,00", "1,999", "1e3", "Infinity", 17])
def test_invalid_price_is_rejected(value):
    with pytest.raises(InvalidRequest):
        PosterRequest.parse(order(price=value))


@pytest.mark.parametrize("kind, extras", [
    ("promotion", {}),
    ("club", {"price": "19,90"}),
    ("wholesale", {"secondary_price": "19,90", "quantity": "4"}),
])
def test_mobile_values_use_the_existing_poster_renderer(tmp_path, monkeypatch, kind, extras):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    request = PosterRequest.parse(order(kind=kind, **extras))
    product = request.product()
    assert product.source == "android"
    if kind == "wholesale":
        assert request.kind == PosterKind.WHOLESALE
        assert product.quantity == "4"
    else:
        assert product.cpf_limit == "2"
    if kind == "club":
        assert product.metadata["promotion_type"] == 3
    target = tmp_path / "pdf" / "cartaz.pdf"
    prepare_pdf(request, target)
    assert len(PdfReader(target).pages) == 1


def test_capabilities_are_authenticated_and_preserve_v1_routes(tmp_path):
    store = RequestStore(tmp_path / "requests.sqlite3")
    server = RequestServer(("127.0.0.1", 0), store, "codigo-teste")
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        def get(code):
            client = HTTPConnection(*server.server_address, timeout=5)
            try:
                client.request("GET", "/v1/capabilities", headers={"Authorization": f"Bearer {code}"})
                response = client.getresponse()
                return response.status, json.loads(response.read())
            finally:
                client.close()

        assert get("outro")[0] == 401
        status, payload = get("codigo-teste")
        assert status == 200
        assert payload["protocol"] == 1
        assert "catalog_selection" in payload["features"]
        assert payload["request_statuses"][-1] == "sent"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_malformed_relay_item_is_rejected_before_persisting(tmp_path):
    store = RequestStore(tmp_path / "requests.sqlite3")
    payload = {"id": str(uuid4()), "created_at": "2026-12-14T16:00:00+00:00",
               "form": {"kind": "promotion", "name": "Lista", "requester": "Mariana",
                        "items": [{"copies": 2, "product": {"unexpected": "field"}}]}}
    with pytest.raises(InvalidRequest, match="Produtos"):
        store.receive_synced(payload)
    assert store.list() == []
