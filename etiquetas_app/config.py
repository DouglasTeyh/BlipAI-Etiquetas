from __future__ import annotations

"""Configuração persistente e logging thread-safe do BlipAI Etiquetas."""

from dataclasses import dataclass, field
import json
import os
import sys
import threading
import time


def get_config_dir() -> str:
    """Retorna o diretório base onde residem o config JSON e o log."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_path(relative_path: str) -> str:
    """Resolve caminho de recursos empacotados (PyInstaller _MEIPASS ou raiz do projeto)."""
    base = getattr(sys, "_MEIPASS", None) or get_config_dir()
    return os.path.join(base, relative_path)


CONFIG_FILE = os.path.join(get_config_dir(), "painel_automata_config.json")
LOG_FILE = os.path.join(get_config_dir(), "painel_automata_erros.log")
API_URL_PADRAO = "https://webhook.casadobebeoficial.com.br"
API_TOKEN_PADRAO = "BVv7d1vTLLpHWd5MpiuknLsBW-b5AQFgreoX3Y4SKvc"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

_LOG_LOCK = threading.Lock()


@dataclass
class AppConfig:
    """Configurações da aplicação persistidas em painel_automata_config.json."""

    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
    api_url: str = API_URL_PADRAO
    api_token: str = API_TOKEN_PADRAO
    batch_size: int = 15
    batch_pause: float = 3.0
    auto_imprimir: bool = False
    confirmar_csv: bool = False
    extra: dict = field(default_factory=dict)


_KNOWN_KEYS = {
    "offset_x_mm",
    "offset_y_mm",
    "api_url",
    "api_token",
    "batch_size",
    "batch_pause",
    "auto_imprimir",
    "confirmar_csv",
}


def load_config(path: str = CONFIG_FILE) -> AppConfig:
    """Carrega configuração do disco aplicando fallbacks seguros."""
    cfg = AppConfig()
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            return cfg
    except (OSError, ValueError, TypeError):
        return cfg

    try:
        cfg.offset_x_mm = float(raw.get("offset_x_mm", 0.0) or 0.0)
    except (TypeError, ValueError):
        cfg.offset_x_mm = 0.0

    try:
        cfg.offset_y_mm = float(raw.get("offset_y_mm", 0.0) or 0.0)
    except (TypeError, ValueError):
        cfg.offset_y_mm = 0.0

    cfg.api_url = (str(raw.get("api_url") or API_URL_PADRAO).strip().rstrip("/")) or API_URL_PADRAO
    cfg.api_token = (str(raw.get("api_token") or API_TOKEN_PADRAO).strip()) or API_TOKEN_PADRAO

    try:
        cfg.batch_size = max(1, int(raw.get("batch_size", 15)))
    except (TypeError, ValueError):
        cfg.batch_size = 15

    try:
        cfg.batch_pause = max(0.0, float(raw.get("batch_pause", 3.0)))
    except (TypeError, ValueError):
        cfg.batch_pause = 3.0

    cfg.auto_imprimir = bool(raw.get("auto_imprimir", False))
    cfg.confirmar_csv = bool(raw.get("confirmar_csv", False))
    cfg.extra = {k: v for k, v in raw.items() if k not in _KNOWN_KEYS}
    return cfg


def save_config(cfg: AppConfig, path: str = CONFIG_FILE) -> dict:
    """Persiste a configuração preservando chaves extras desconhecidas."""
    payload = dict(cfg.extra)
    payload.update({
        "offset_x_mm": float(cfg.offset_x_mm),
        "offset_y_mm": float(cfg.offset_y_mm),
        "api_url": (cfg.api_url or API_URL_PADRAO).strip().rstrip("/"),
        "api_token": (cfg.api_token or API_TOKEN_PADRAO).strip(),
        "batch_size": max(1, int(cfg.batch_size)),
        "batch_pause": max(0.0, float(cfg.batch_pause)),
        "auto_imprimir": bool(cfg.auto_imprimir),
        "confirmar_csv": bool(cfg.confirmar_csv),
    })
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return payload


def escrever_erro(texto: str, log_path: str = LOG_FILE) -> None:
    """Registra eventos e erros no arquivo de log de forma thread-safe."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {texto}\n"
    with _LOG_LOCK:
        try:
            with open(log_path, "a", encoding="utf-8") as log_file:
                log_file.write(line)
        except OSError:
            pass
