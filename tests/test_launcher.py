from __future__ import annotations

"""Testes para o ponto de entrada direto painel_automata.py."""

import io
import os
import sys

from etiquetas_app.config import get_resource_path
import painel_automata


def test_exports_available_without_launching_ui():
    assert callable(painel_automata.build_row_data_pplb)
    assert callable(painel_automata.get_windows_printers)
    assert painel_automata.strip_accents("Ação") == "Acao"


def test_missing_dependencies_checks_specs(monkeypatch):
    monkeypatch.setattr(
        painel_automata.importlib.util,
        "find_spec",
        lambda name: None if name == "PyQt5.QtWidgets" else object(),
    )
    assert "PyQt5" in painel_automata._missing_dependencies()


def test_report_fatal_error_logs_and_prints(monkeypatch):
    logged = []
    monkeypatch.setattr(painel_automata, "escrever_erro", logged.append)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    try:
        raise RuntimeError("falha simulada")
    except RuntimeError as exc:
        painel_automata._report_fatal_error(exc)

    assert logged and "falha simulada" in logged[0]
    assert "falha simulada" in sys.stderr.getvalue()


def test_icon_assets_exist():
    assert os.path.isfile(get_resource_path("assets/blipai_etiquetas.ico"))
    assert os.path.isfile(get_resource_path("assets/blipai_etiquetas.png"))
