from __future__ import annotations

"""Testes unitários para extração de marca, modelo, cor e tamanho."""

from etiquetas_app.product_parser import normalize_product


def test_normalize_extracts_from_real_webhook_names():
    p1 = normalize_product({
        "sku": "MEPASR74C",
        "name": "CONJUNTO BODY E SHORT FEMININO NINI & BAMBINI PASSARINHO - ROSA BEGE - TAMANHO GG",
        "brand": "",
        "model": "",
        "color": "",
        "size": "",
        "price": 148.9,
    })
    assert p1["brand"] == "Nini & Bambini"
    assert p1["color"] == "Rosa Bege"
    assert p1["size"] == "GG"

    p2 = normalize_product({
        "sku": "ENCONUG02",
        "name": "CONJUNTO 05212 BEGE TRUFADO M",
        "brand": "",
        "model": "",
        "color": "",
        "size": "",
        "price": 94.9,
    })
    assert p2["model"] == "05212"
    assert p2["color"] == "Bege Trufado"
    assert p2["size"] == "M"

    p3 = normalize_product({
        "sku": "MEBALS6U9",
        "name": "CONJUNTO REGATINHA E SHORT FEMININO NINO’S BALEIA E PEIXINHOS - SALMAO - TAMANHO G",
        "price": 34.9,
    })
    assert p3["brand"] == "Nino's"
    assert p3["color"] == "Salmao"
    assert p3["size"] == "G"

    p4 = normalize_product({
        "sku": "MECAPRFQL",
        "name": "CONJUNTO BLUSA E SHORT FEMININO JACA-LELÉ CAPIVARA - ROSA CREME - TAMANHO M",
        "price": 99.9,
    })
    assert p4["brand"] == "Jaca-Lelé"
    assert p4["color"] == "Rosa Creme"
    assert p4["size"] == "M"


def test_normalize_preserves_explicit_values_and_maps_pt_keys():
    p = normalize_product({
        "SKU": "ABC-123",
        "nome_produto": "CONJUNTO 05212 BEGE M",
        "Marca": "Marca Custom",
        "Modelo": "MOD-X",
        "Cor": "Azul Marinho",
        "Tamanho": "G",
        "valor_venda": 59.9,
    })
    assert p["sku"] == "ABC-123"
    assert p["brand"] == "Marca Custom"
    assert p["model"] == "MOD-X"
    assert p["color"] == "Azul Marinho"
    assert p["size"] == "G"
    assert p["price"] == 59.9


def test_normalize_extracts_stock_and_image_url():
    p1 = normalize_product({
        "sku": "IMG-1",
        "name": "BODY BEBE",
        "estoque": 7,
        "urlDaImagem": "https://cdn.example.com/foto1.jpg",
    })
    assert p1["quantity"] == 7
    assert p1["image_url"] == "https://cdn.example.com/foto1.jpg"

    p2 = normalize_product({
        "sku": "IMG-2",
        "name": "MACACAO BEBE",
        "saldo": 4,
        "imagem_url": "https://cdn.example.com/foto2.jpg",
    })
    assert p2["quantity"] == 4
    assert p2["image_url"] == "https://cdn.example.com/foto2.jpg"
