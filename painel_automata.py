from __future__ import annotations

"""BlipAI Etiquetas - Ponto de entrada da aplicação PyQt5 (compatível com Python 3.8.0)."""

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from etiquetas_app import APP_NAME
from etiquetas_app.main_window import MainWindow
from etiquetas_app.pplb import build_row_data_pplb, strip_accents
from etiquetas_app.printer import get_windows_printers
from etiquetas_app.styles import APP_STYLESHEET

__all__ = [
    "MainWindow",
    "build_row_data_pplb",
    "get_windows_printers",
    "main",
    "strip_accents",
]


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
