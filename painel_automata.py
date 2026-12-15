from __future__ import annotations

"""BlipAI Etiquetas - Ponto de entrada direto (clique duplo no .py em Python 3.8.0)."""

import ctypes
import importlib
import importlib.util
import os
import site
import subprocess
import sys
import traceback

APP_DIR = (
    os.path.dirname(sys.executable)
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
if APP_DIR and APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from etiquetas_app import APP_NAME  # noqa: E402
from etiquetas_app.config import escrever_erro, get_resource_path  # noqa: E402
from etiquetas_app.pplb import build_row_data_pplb, strip_accents  # noqa: E402
from etiquetas_app.printer import get_windows_printers  # noqa: E402

__all__ = [
    "build_row_data_pplb",
    "get_windows_printers",
    "main",
    "strip_accents",
]


def _missing_dependencies() -> list[str]:
    """Verifica dependências obrigatórias antes de abrir a interface PyQt5."""
    missing: list[str] = []
    if importlib.util.find_spec("PyQt5.QtWidgets") is None:
        missing.append("PyQt5")
    if sys.platform == "win32" and importlib.util.find_spec("win32print") is None:
        missing.append("pywin32")
    return missing


def _ensure_dependencies() -> None:
    """Instala dependências na primeira execução ao clicar duas vezes em painel_automata.py."""
    if getattr(sys, "frozen", False):
        return
    missing = _missing_dependencies()
    if not missing:
        return

    req_file = os.path.join(APP_DIR, "requirements.txt")
    print(f"Primeira execucao: instalando dependencias ({', '.join(missing)})...")

    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "pip<25"],
        check=False,
    )

    install_target = ["-r", req_file] if os.path.isfile(req_file) else missing
    res = subprocess.run([sys.executable, "-m", "pip", "install", *install_target], check=False)
    if res.returncode != 0:
        res = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--user", *install_target],
            check=False,
        )
    if res.returncode != 0:
        raise RuntimeError(
            "Falha ao instalar PyQt5 / pywin32 automaticamente.\n"
            f"Execute manualmente: \"{sys.executable}\" -m pip install -r \"{req_file}\""
        )

    try:
        user_site = site.getusersitepackages()
        if user_site and os.path.isdir(user_site):
            site.addsitedir(user_site)
    except Exception:
        pass
    importlib.invalidate_caches()


def _configure_qt_windows_plugins() -> None:
    """Garante QT_PLUGIN_PATH válido no Windows (evita erro de platform plugin)."""
    if sys.platform != "win32" or os.environ.get("QT_PLUGIN_PATH"):
        return
    try:
        import PyQt5

        plugins_dir = os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins")
        if os.path.isdir(plugins_dir):
            os.environ["QT_PLUGIN_PATH"] = plugins_dir
    except Exception:
        pass


def _hide_windows_console() -> None:
    """Oculta a janela do terminal no Windows após a UI abrir com sucesso."""
    if (
        sys.platform != "win32"
        or getattr(sys, "frozen", False)
        or "--debug" in sys.argv
        or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    ):
        return
    try:
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def _report_fatal_error(exc: BaseException) -> None:
    """Registra falha no log, mostra alerta no Windows e pausa terminal se interativo."""
    details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    escrever_erro(f"Erro fatal ao iniciar: {details}")
    sys.stderr.write(details + "\n")

    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        try:
            ctypes.windll.user32.MessageBoxW(
                0,
                f"Nao foi possivel iniciar o {APP_NAME}:\n\n{exc}",
                f"{APP_NAME} - Erro",
                0x10,
            )
        except Exception:
            pass

    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Pressione ENTER para fechar...")
        except EOFError:
            pass


def main() -> int:
    if not getattr(sys, "frozen", False) and APP_DIR:
        os.chdir(APP_DIR)

    _ensure_dependencies()
    _configure_qt_windows_plugins()

    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QApplication

    from etiquetas_app.main_window import MainWindow
    from etiquetas_app.styles import APP_STYLESHEET

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BlipAI.Etiquetas.App")
        except Exception:
            pass

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)

    for rel in ("assets/blipai_etiquetas.ico", "assets/blipai_etiquetas.png"):
        icon_path = get_resource_path(rel)
        if os.path.isfile(icon_path):
            app.setWindowIcon(QIcon(icon_path))
            break

    window = MainWindow()
    window.show()
    _hide_windows_console()
    return app.exec_()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        _report_fatal_error(exc)
        raise SystemExit(1)
