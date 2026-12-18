from __future__ import annotations

"""Normalização e extração automática de Marca, Modelo, Cor e Tamanho de produtos."""

import re

from etiquetas_app.pplb import strip_accents

_KNOWN_BRANDS: tuple[tuple[str, str], ...] = (
    ("NINI & BAMBINI", "Nini & Bambini"),
    ("NINI E BAMBINI", "Nini & Bambini"),
    ("MYDOUU BABY", "Mydouu Baby"),
    ("FISHER-PRICE", "Fisher-Price"),
    ("SAFETY 1ST", "Safety 1st"),
    ("CASA DO BEBE", "Casa do Bebê"),
    ("TRICK NICK", "Trick Nick"),
    ("JACA-LELE", "Jaca-Lelé"),
    ("JACA LELE", "Jaca-Lelé"),
    ("MOLEKINHA", "Molekinha"),
    ("MOLEKINHO", "Molekinho"),
    ("BURIGOTTO", "Burigotto"),
    ("GALZERANO", "Galzerano"),
    ("CARTER'S", "Carter's"),
    ("CARTERS", "Carter's"),
    ("BRANDILI", "Brandili"),
    ("PIMPOLHO", "Pimpolho"),
    ("GRENDENE", "Grendene"),
    ("UP BABY", "Up Baby"),
    ("TIP TOP", "Tip Top"),
    ("INFANTI", "Infanti"),
    ("ALENICE", "Alenice"),
    ("ROVItEX".upper(), "Rovitex"),
    ("PAMPILI", "Pampili"),
    ("CHICCO", "Chicco"),
    ("MALWEE", "Malwee"),
    ("MARLAN", "Marlan"),
    ("ORTOPE", "Ortopé"),
    ("NINO'S", "Nino's"),
    ("NINOS", "Nino's"),
    ("BUGBEE", "Bugbee"),
    ("CLINGO", "Clingo"),
    ("KUKIE", "Kukiê"),
    ("MILON", "Milon"),
    ("ELIAN", "Elian"),
    ("AVENT", "Avent"),
    ("KYLY", "Kyly"),
    ("PIPA", "Pipa"),
    ("BUBA", "Buba"),
    ("KLIN", "Klin"),
    ("BIBI", "Bibi"),
    ("NUK", "Nuk"),
)

_COLOR_TOKENS = {
    "ROSA", "AZUL", "BEGE", "BRANCO", "BRANCA", "PRETO", "PRETA",
    "VERDE", "VERMELHO", "VERMELHA", "AMARELO", "AMARELA", "SALMAO",
    "CREME", "MARINHO", "MARROM", "CINZA", "LILAS", "ROXO", "ROXA",
    "LARANJA", "OFF", "WHITE", "NATURAL", "MOSTARDA", "CORAL",
    "TERRACOTA", "AREIA", "CHUMBO", "DOURADO", "DOURADA", "PRATA",
    "JEANS", "VINHO", "BORDO", "PINK", "NUDE", "CARAMELO", "CAQUI",
    "TIFFANY", "MENTA", "PESSEGO", "ESTAMPADO", "ESTAMPADA",
    "COLORIDO", "MULTICOLOR", "TRUFADO", "MESCLA", "CLARO", "ESCURO",
    "PALHA", "PEROLA", "CRU", "LIMA", "TURQUESA", "LAVANDA", "PETROLEO",
}

_SIZE_EXPLICIT_RE = re.compile(
    r"\b(?:TAMANHO|TAM)\s*[:\-]?\s*(RN|PP|P|M|G|GG|XG|EG|EXG|UNICO|U|\d{1,2}(?:-\d{1,2}M)?)\b"
)
_SIZE_TRAILING_RE = re.compile(
    r"(?:^|[\s\-/])(RN|PP|P|M|G|GG|XG|EG|EXG|UNICO|0-3M|3-6M|6-9M|9-12M|12-18M)$"
)
_MODEL_REF_RE = re.compile(r"\b(?:REF|MOD)\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{1,15})\b")
_MODEL_NUM_RE = re.compile(r"\b(0\d{3,5}|\d{4,6})\b")


def _clean_text(val) -> str:
    return str(val or "").strip()


def _first_non_empty(raw: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        val = _clean_text(raw.get(key))
        if val:
            return val
    return ""


def _norm_upper(text: str) -> str:
    cleaned = strip_accents(text).upper()
    cleaned = cleaned.replace("’", "'").replace("‘", "'").replace("`", "'")
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_size_from_name(name: str) -> str:
    norm = _norm_upper(name)
    if not norm:
        return ""
    m = _SIZE_EXPLICIT_RE.search(norm)
    if m:
        return m.group(1)
    m = _SIZE_TRAILING_RE.search(norm)
    if m:
        return m.group(1)
    return ""


def extract_color_from_name(name: str) -> str:
    norm = _norm_upper(name)
    if not norm:
        return ""

    # Tenta segmentos separados por " - " (ex.: "... - ROSA BEGE - TAMANHO GG")
    parts = [p.strip() for p in re.split(r"\s+-\s+", norm) if p.strip()]
    for seg in reversed(parts):
        if _SIZE_EXPLICIT_RE.fullmatch(seg) or seg in ("RN", "PP", "P", "M", "G", "GG", "XG", "EG", "UNICO", "U"):
            continue
        words = [w for w in re.split(r"[\s/]+", seg) if w]
        if words and all(w in _COLOR_TOKENS for w in words):
            return " ".join(words).title()

    # Fallback: busca sequência contígua de tokens de cor no nome
    tokens = [re.sub(r"[^A-Z0-9]", "", w) for w in norm.split()]
    best: list[str] = []
    cur: list[str] = []
    for tok in tokens:
        if tok in _COLOR_TOKENS:
            cur.append(tok)
            if len(cur) > len(best):
                best = list(cur)
        else:
            cur.clear()
    if best and not (len(best) == 1 and best[0] in ("CLARO", "ESCURO", "OFF", "WHITE")):
        return " ".join(best).title()
    return ""


def extract_brand_from_name(name: str) -> str:
    norm = _norm_upper(name)
    if not norm:
        return ""
    for pattern, display in _KNOWN_BRANDS:
        if re.search(rf"(?<![A-Z0-9]){re.escape(pattern)}(?![A-Z0-9])", norm):
            return display
    return ""


def extract_model_from_name(name: str) -> str:
    norm = _norm_upper(name)
    if not norm:
        return ""
    m = _MODEL_REF_RE.search(norm)
    if m:
        return m.group(1)
    m = _MODEL_NUM_RE.search(norm)
    if m:
        return m.group(1)
    return ""


def normalize_product(raw: dict) -> dict:
    """Normaliza chaves alternativas do Bling/Webhook e preenche atributos faltantes do nome."""
    product = dict(raw or {})
    name = _first_non_empty(product, ("name", "nome_produto", "nome", "descricao", "Descrição"))
    sku = _first_non_empty(product, ("sku", "SKU", "codigo", "Código", "codigo_produto"))
    barcode = _first_non_empty(
        product,
        ("barcode", "GTIN/EAN", "gtin", "codigoBarra", "codigo_barras", "codigoBarras", "gtinEmbalagem"),
    )
    brand = _first_non_empty(product, ("brand", "marca", "Marca"))
    model = _first_non_empty(product, ("model", "modelo", "Modelo"))
    color = _first_non_empty(product, ("color", "cor", "Cor"))
    size = _first_non_empty(product, ("size", "tamanho", "Tamanho"))

    price_val = product.get("price")
    if price_val in (None, ""):
        for k in ("preco", "valor_venda", "Preço"):
            if product.get(k) not in (None, ""):
                price_val = product.get(k)
                break

    qty_val = product.get("quantity")
    if qty_val in (None, ""):
        for k in ("quantidade", "estoque", "Estoque", "saldo", "stock", "qtd"):
            if product.get(k) not in (None, ""):
                qty_val = product.get(k)
                break

    image_url = _first_non_empty(
        product,
        ("image_url", "imagem_url", "urlDaImagem", "imageUrl", "imagem", "foto", "urlImagem", "thumbnail"),
    )

    if name:
        if not size:
            size = extract_size_from_name(name)
        if not color:
            color = extract_color_from_name(name)
        if not brand:
            brand = extract_brand_from_name(name)
        if not model:
            model = extract_model_from_name(name)

    product["name"] = name
    product["sku"] = sku
    product["barcode"] = barcode
    product["brand"] = brand
    product["model"] = model
    product["color"] = color
    product["size"] = size
    product["image_url"] = image_url
    if price_val not in (None, ""):
        product["price"] = price_val
    if qty_val not in (None, ""):
        product["quantity"] = qty_val
    return product
