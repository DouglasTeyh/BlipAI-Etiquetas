from __future__ import annotations

"""Testes unitários para geração de comandos térmicos PPLB."""

from etiquetas_app.pplb import (
    build_print_batches,
    build_row_data_pplb,
    ean13_checksum,
    format_attributes,
    format_product_lines,
    format_thermal_sku,
    generate_internal_ean13,
    generate_test_label_stream,
    strip_accents,
)


def test_strip_accents():
    assert strip_accents("Conjunto Bebê Coração") == "Conjunto Bebe Coracao"


def test_format_product_lines_wraps_and_truncates():
    l1, l2 = format_product_lines('Body "Algodão" Manga Longa Estampado Azul Marinho')
    assert '"' not in l1 and '"' not in l2
    assert len(l1) <= 20
    assert len(l2) <= 20
    assert l2.endswith("..")


def test_format_attributes_ignores_default_values():
    assert format_attributes("UNICO", "M") == "M"
    assert format_attributes("DIVERSOS", "SEM MODELO") == ""
    long_attr = format_attributes("AZUL MARINHO ESCURO", "GG")
    assert len(long_attr) <= 18
    assert long_attr.endswith("..")


def test_format_thermal_sku_12_chars_and_fallback():
    assert format_thermal_sku("MEPASR74C") == "MEPASR74C"
    assert format_thermal_sku("OUT-SAC-MOA-ARM-PAI") == "OUT-SAC-MOA-"[:12].rstrip()
    assert format_thermal_sku("") == "SEM SKU"


def test_build_row_data_pplb_single_and_three_up():
    p1 = {"name": "Conjunto Bebê", "color": "Rosa", "size": "M", "price": 79.9, "sku": "MEPASR74C"}
    raw = build_row_data_pplb([p1], offset_x_mm=0.0, offset_y_mm=0.0)
    text = raw.decode("ascii")
    lines = text.split("\r\n")
    assert lines[:6] == ["n", "N", "q832", "Q136,24", "S2", "D14"]
    assert 'A49,20,0,1,1,1,N,"CONJUNTO BEBE"' in lines
    assert 'A49,52,0,1,1,1,N,"ROSA M"' in lines
    assert 'A49,68,0,3,1,1,N,"R$ 79,90"' in lines
    assert 'B49,94,0,1,1,2,28,B,"MEPASR74C"' in lines
    assert lines[-2] == "P1"
    assert text.endswith("\r\n")

    raw_3 = build_row_data_pplb([p1, p1, p1], offset_x_mm=1.0, offset_y_mm=-0.5)
    txt_3 = raw_3.decode("ascii")
    assert 'A57,16,0,1,1,1,N,"CONJUNTO BEBE"' in txt_3
    assert 'A333,16,0,1,1,1,N,"CONJUNTO BEBE"' in txt_3
    assert 'A609,16,0,1,1,1,N,"CONJUNTO BEBE"' in txt_3


def test_build_print_batches_respects_copies_and_batch_size():
    products = [
        {"name": "Item A", "color": "Azul", "size": "P", "price": 10.0, "sku": "SKU-A", "copies": 4},
        {"name": "Item B", "color": "Branco", "size": "G", "price": 20.0, "sku": "SKU-B", "copies": 2},
    ]
    streams, total = build_print_batches(products, batch_size=3)
    assert total == 6
    assert len(streams) == 2
    assert streams[0].count(b"\r\nB") == 3
    assert streams[1].count(b"\r\nB") == 3


def test_ean13_and_test_label_stream():
    assert ean13_checksum("789100031550") == "7"
    used = set()
    ean = generate_internal_ean13(used)
    assert len(ean) == 13 and ean in used
    test_stream = generate_test_label_stream()
    assert b"ETIQUETA DE TESTE" in test_stream
    assert b"TST-999-XYZ" in test_stream


def test_parse_copies_falls_back_to_stock_and_respects_explicit():
    from etiquetas_app.pplb import parse_copies

    assert parse_copies({"quantity": 6}) == 6
    assert parse_copies({"estoque": "12"}) == 12
    assert parse_copies({"quantidade": 4, "copies": 0}) == 4
    assert parse_copies({"estoque": 9, "copies": 2}) == 2
    assert parse_copies({}) == 1
