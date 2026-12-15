from __future__ import annotations

"""Testes unitários para o cliente HTTP ApiClient."""

import io
import json
import urllib.error

import pytest

from etiquetas_app.api import ApiClient, ApiError


class _FakeResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_fetch_queue_pagination_and_headers(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout=0):
        calls.append((request.full_url, dict(request.header_items()), timeout))
        if "pagina=1" in request.full_url:
            assert "esperar=1" in request.full_url
            return _FakeResponse({
                "data": [{"fila_id": "1|A|10.00", "sku": "A", "name": "Prod A", "quantity": 3}],
                "tem_mais": True,
            })
        assert "pagina=2" in request.full_url
        assert "esperar=1" not in request.full_url
        return _FakeResponse({
            "data": [{"fila_id": "2|B|20.00", "sku": "B", "name": "Prod B"}],
            "tem_mais": False,
        })

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = ApiClient("https://api.example.com/", "secret-token")
    items = client.fetch_queue(esperar=True)

    assert len(calls) == 2
    assert calls[0][1]["Authorization"] == "Bearer secret-token"
    assert len(items) == 2
    assert items[0]["copies"] == 3
    assert items[1]["copies"] == 1


def test_confirm_items_deduplicates_and_raises_on_http_error(monkeypatch):
    captured = {}

    def fake_ok(request, timeout=0):
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse({"ok": True})

    monkeypatch.setattr("urllib.request.urlopen", fake_ok)
    client = ApiClient("https://api.example.com", "tok")
    client.confirm_items([
        {"fila_id": "10|SKU1|50.00", "name": "Item 1"},
        {"fila_id": "10|SKU1|50.00", "name": "Item 1 duplicado"},
        {"fila_id": "", "name": "Sem fila_id"},
    ])
    assert captured["url"] == "https://api.example.com/api/etiquetas/produtos/confirmar"
    assert captured["method"] == "POST"
    assert captured["body"] == {"itens": [{"fila_id": "10|SKU1|50.00", "name": "Item 1"}]}

    def fake_fail(request, timeout=0):
        raise urllib.error.HTTPError(
            request.full_url, 500, "Server Error", {}, io.BytesIO(b"boom")
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_fail)
    with pytest.raises(ApiError, match="HTTP 500: boom"):
        client.confirm_items([{"fila_id": "10|SKU1|50.00", "name": "Item 1"}])


def test_search_products_normalizes_attributes(monkeypatch):
    def fake_search(request, timeout=0):
        assert "/api/etiquetas/produtos/busca" in request.full_url
        assert "termo=baleia" in request.full_url
        return _FakeResponse({
            "data": [{
                "id": 16750265539,
                "sku": "MEBALS6U9",
                "name": "CONJUNTO REGATINHA E SHORT FEMININO NINO’S BALEIA - SALMAO - TAMANHO G",
                "brand": "",
                "model": "",
                "color": "",
                "size": "",
                "price": 34.9,
            }]
        })

    monkeypatch.setattr("urllib.request.urlopen", fake_search)
    client = ApiClient("https://api.example.com", "tok")
    res = client.search_products("baleia")
    assert len(res) == 1
    assert res[0]["brand"] == "Nino's"
    assert res[0]["color"] == "Salmao"
    assert res[0]["size"] == "G"
