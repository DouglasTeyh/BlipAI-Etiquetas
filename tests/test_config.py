from __future__ import annotations

"""Testes unitários para leitura e persistência da configuração."""

import json

from etiquetas_app.config import API_TOKEN_PADRAO, API_URL_PADRAO, AppConfig, load_config, save_config


def test_load_config_defaults_when_missing(tmp_path):
    cfg = load_config(str(tmp_path / "missing.json"))
    assert cfg.api_url == API_URL_PADRAO
    assert cfg.api_token == API_TOKEN_PADRAO
    assert cfg.batch_size == 15
    assert cfg.offset_x_mm == 0.0


def test_save_and_load_preserves_unknown_keys(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "offset_x_mm": 1.5,
            "offset_y_mm": -0.5,
            "api_url": "https://example.test/",
            "api_token": "tok123",
            "curadoria_url": "http://127.0.0.1:5050",
            "dashboard_seg": 45,
        }),
        encoding="utf-8",
    )

    cfg = load_config(str(path))
    assert cfg.offset_x_mm == 1.5
    assert cfg.offset_y_mm == -0.5
    assert cfg.api_url == "https://example.test"
    assert cfg.extra["curadoria_url"] == "http://127.0.0.1:5050"

    cfg.batch_size = 24
    cfg.auto_imprimir = True
    save_config(cfg, str(path))

    reloaded = json.loads(path.read_text(encoding="utf-8"))
    assert reloaded["batch_size"] == 24
    assert reloaded["auto_imprimir"] is True
    assert reloaded["curadoria_url"] == "http://127.0.0.1:5050"
    assert reloaded["dashboard_seg"] == 45
