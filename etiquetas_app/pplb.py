from __future__ import annotations

"""Geração de streams térmicos PPLB (33 x 17 mm, 3 colunas) e formatação de etiquetas."""

import random
import re
import unicodedata


_IGNORED_ATTRIBUTES = ("UNICO", "DIVERSOS", "SEM MODELO")
_COLUMN_DEFINITIONS = ((12, 37, 37), (288, 37, 37), (564, 37, 37))


def strip_accents(value) -> str:
    """Remove acentos mantendo apenas caracteres base ASCII/Unicode."""
    return "".join(
        char for char in unicodedata.normalize("NFD", str(value or ""))
        if unicodedata.category(char) != "Mn"
    )


def ean13_checksum(code_12: str) -> str:
    """Calcula o dígito verificador EAN-13 para 12 dígitos."""
    total = sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(code_12))
    return str((10 - total % 10) % 10)


def generate_internal_ean13(used_codes: set) -> str:
    """Gera um código EAN-13 interno único prefixado em '20'."""
    while True:
        code_12 = f"20{random.randint(0, 9999999999):010d}"
        code = code_12 + ean13_checksum(code_12)
        if code not in used_codes:
            used_codes.add(code)
            return code


def format_price(valor) -> str:
    """Formata valor numérico para exibição em Real brasileiro (ex.: R$ 19,90)."""
    try:
        return f"R$ {float(valor):.2f}".replace(".", ",")
    except (TypeError, ValueError):
        raw = str(valor or "").strip()
        return f"R$ {raw}" if raw else "--"


def format_price_pplb(price) -> str:
    """Formata preço exatamente como esperado na etiqueta PPLB."""
    raw = str(price if price is not None else "").strip()
    price_number = raw.replace("R$", "").replace(",", ".").strip()
    try:
        return f"R$ {float(price_number):.2f}".replace(".", ",")
    except ValueError:
        return f"R$ {raw}"


def format_product_lines(name: str, limit: int = 20) -> tuple[str, str]:
    """Quebra o nome do produto em até 2 linhas de `limit` caracteres para PPLB."""
    base = re.sub(r'["\r\n]', "", strip_accents(name)).upper().strip()
    words = [word[:limit] for word in base.split()]
    line_one, line_two = "", ""
    for word in words:
        if not line_one:
            line_one = word
        elif len(line_one) + 1 + len(word) <= limit and not line_two:
            line_one += " " + word
        elif not line_two:
            line_two = word
        elif len(line_two) + 1 + len(word) <= limit:
            line_two += " " + word
        else:
            line_two = line_two[:limit - 2].rstrip() + ".."
            break
    return line_one, line_two


def format_attributes(color: str, size: str, limit: int = 18) -> str:
    """Combina cor e tamanho válidos em linha compacta até `limit` caracteres."""
    attr_parts = [
        strip_accents(value).upper().strip()
        for value in (color, size)
        if str(value or "").strip()
        and strip_accents(value).upper().strip() not in _IGNORED_ATTRIBUTES
    ]
    attributes = " ".join(attr_parts)
    if len(attributes) <= limit:
        return attributes
    return attributes[:limit - 2].rstrip() + ".."


def format_thermal_sku(sku: str) -> str:
    """Normaliza o SKU para o código de barras térmico CODE 128 (máx. 12 chars)."""
    sku_text = strip_accents(sku).upper().replace('"', "") or "SEM SKU"
    return sku_text[:12].rstrip()


def build_row_data_pplb(labels_in_row, offset_x_mm=0.0, offset_y_mm=0.0, used_codes=None) -> bytes:
    """Gera uma fileira de até três etiquetas no layout original 33 x 17 mm (PPLB)."""
    _ = used_codes  # Mantido na assinatura para compatibilidade
    offset_x = int(float(offset_x_mm) * 8.0)
    offset_y = int(float(offset_y_mm) * 8.0)
    commands = ["n", "N", "q832", "Q136,24", "S2", "D14"]

    for column_index, product in enumerate(labels_in_row[:3]):
        column_x, text_offset, barcode_offset = _COLUMN_DEFINITIONS[column_index]
        name = product.get("name", "")
        color = product.get("color", "")
        size = product.get("size", "")
        price = str(product.get("price", "")).strip()
        sku = str(product.get("sku", "")).strip()

        line_one, line_two = format_product_lines(name)
        attributes = format_attributes(color, size)
        price_text = format_price_pplb(price)

        text_x = column_x + text_offset + offset_x
        barcode_x = column_x + barcode_offset + offset_x
        y_line_one = 20 + offset_y
        y_line_two = 36 + offset_y
        y_attributes = 52 + offset_y
        y_price = 68 + offset_y
        y_barcode = 94 + offset_y

        commands.append(f'A{text_x},{y_line_one},0,1,1,1,N,"{line_one.replace(chr(34), "")}"')
        if line_two:
            commands.append(f'A{text_x},{y_line_two},0,1,1,1,N,"{line_two.replace(chr(34), "")}"')
        if attributes:
            commands.append(f'A{text_x},{y_attributes},0,1,1,1,N,"{attributes.replace(chr(34), "")}"')
        commands.append(f'A{text_x},{y_price},0,3,1,1,N,"{price_text.replace(chr(34), "")}"')

        sku_text = format_thermal_sku(sku)
        commands.append(f'B{barcode_x},{y_barcode},0,1,1,2,28,B,"{sku_text}"')

    commands.append("P1")
    return ("\r\n".join(commands) + "\r\n").encode("ascii", errors="replace")


def parse_copies(product: dict) -> int:
    """Extrai a quantidade inteira mínima de 1 cópia para um produto (usa estoque se copies ausente)."""
    raw = product.get("copies")
    if raw in (None, "", 0, "0"):
        for key in ("quantity", "quantidade", "estoque", "Estoque", "saldo", "stock", "qtd"):
            val = product.get(key)
            if val not in (None, "", 0, "0"):
                raw = val
                break
    try:
        return max(1, int(float(raw or 1)))
    except (TypeError, ValueError):
        return 1


def build_print_batches(
    products: list[dict],
    offset_x_mm: float = 0.0,
    offset_y_mm: float = 0.0,
    batch_size: int = 15,
    used_codes: set | None = None,
) -> tuple[list[bytes], int]:
    """Expande cópias, divide em lotes e gera streams PPLB prontos para envio RAW."""
    size = max(1, int(batch_size or 15))
    jobs: list[dict] = []
    for product in products:
        jobs.extend([product] * parse_copies(product))

    streams: list[bytes] = []
    for start in range(0, len(jobs), size):
        batch = jobs[start:start + size]
        stream = bytearray()
        for row_start in range(0, len(batch), 3):
            stream.extend(
                build_row_data_pplb(
                    batch[row_start:row_start + 3],
                    offset_x_mm=offset_x_mm,
                    offset_y_mm=offset_y_mm,
                    used_codes=used_codes,
                )
            )
        streams.append(bytes(stream))
    return streams, len(jobs)


def generate_test_label_stream(offset_x_mm: float = 0.0, offset_y_mm: float = 0.0) -> bytes:
    """Gera uma etiqueta PPLB de teste para calibração de offsets."""
    sample = {
        "name": "ETIQUETA DE TESTE",
        "color": "BRANCO",
        "size": "P",
        "price": 19.90,
        "sku": "TST-999-XYZ",
        "barcode": "",
    }
    return build_row_data_pplb([sample], offset_x_mm=offset_x_mm, offset_y_mm=offset_y_mm)
