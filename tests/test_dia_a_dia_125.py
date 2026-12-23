"""Beta 1.25: o celular vê o que virou cada pedido, cópia de segurança e o Estúdio mais rápido."""
from __future__ import annotations

from uuid import uuid4

import pytest

import srstudio.mobile.cloud as cloud
from srstudio.mobile.cloud import CloudSync, RelayOffline
from srstudio.mobile.requests import RequestStore


def order(request_id: str, name: str = "SABÃO") -> dict:
    from datetime import datetime
    return {"id": request_id, "created_at": datetime.now().astimezone().isoformat(),
            "form": {"kind": "promotion", "name": name, "requester": "Mariana", "unit": "UN", "price": "10"}}


# ---- Situação do pedido no celular ------------------------------------------------
@pytest.fixture
def shop(tmp_path, monkeypatch):
    store = RequestStore(tmp_path / "pedidos.sqlite3")
    sync = CloudSync(tmp_path / "cloud.json", store, None)
    calls, answers = [], {"error": None}

    class Connection:
        def call(self, method, path, data, _instance, *, explain=False):
            calls.append((method, path, data))
            if answers["error"]:
                raise answers["error"]
            return {}
    return store, sync, Connection(), calls, answers


def test_phone_is_told_only_what_changed(shop) -> None:
    store, sync, connection, calls, _answers = shop
    first, second = (store.receive_synced(order(str(uuid4()))) for _ in range(2))
    told: dict = {}
    sync._tell_outcomes(connection, "pc", told)
    assert calls == []  # os dois só esperam: o servidor já sabe
    store.approve(first)
    store.reject(second, "  Preço   errado ")
    sync._tell_outcomes(connection, "pc", told)
    (method, path, data), = calls
    assert (method, path) == ("POST", "orders")
    assert {row["id"]: (row["status"], row["note"]) for row in data["orders"]} == {first: ("approved", ""), second: ("rejected", "Preço errado")}
    sync._tell_outcomes(connection, "pc", told)
    assert len(calls) == 1
    store.reserve_print(first)
    store.finish_print(first, sent=False, note="Falha ao abrir C:/Users/loja/arquivo.pdf")
    assert store.outcomes()[first] == ("approved", "")  # recado interno do PC não vai para o celular
    store.reserve_print(first)
    store.finish_print(first, sent=True)
    sync._tell_outcomes(connection, "pc", told)
    assert calls[-1][2]["orders"] == [{"id": first, "status": "sent", "note": ""}]


def test_cleared_request_tells_the_phone_why(shop) -> None:
    store, sync, connection, calls, _answers = shop
    request_id = store.receive_synced(order(str(uuid4())))
    store.clear(everything=True)
    sync._tell_outcomes(connection, "pc", {})
    assert calls[0][2]["orders"] == [{"id": request_id, "status": "rejected", "note": "Retirado da fila no computador."}]


def test_old_server_does_not_stop_the_queue(shop) -> None:
    store, sync, connection, calls, answers = shop
    store.approve(store.receive_synced(order(str(uuid4()))))
    answers["error"] = ValueError("A fila recusou os dados ou usa uma versão incompatível.")
    told: dict = {}
    sync._tell_outcomes(connection, "pc", told)
    sync._tell_outcomes(connection, "pc", told)
    assert len(calls) == 1 and not told  # espera meia hora em vez de insistir a cada volta
    sync._tell_again, answers["error"] = 0.0, None
    sync._tell_outcomes(connection, "pc", told)
    assert len(told) == 1
    store.reject(store.receive_synced(order(str(uuid4()))))
    answers["error"] = RelayOffline("sem internet")
    with pytest.raises(cloud.RelayOffline):
        sync._tell_outcomes(connection, "pc", told)


def test_many_changes_go_in_parts(shop) -> None:
    store, sync, connection, calls, _answers = shop
    for _ in range(130):
        store.approve(store.receive_synced(order(str(uuid4()))))
    sync._tell_outcomes(connection, "pc", {})
    assert [len(data["orders"]) for _method, _path, data in calls] == [100, 30]
