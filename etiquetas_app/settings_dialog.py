from __future__ import annotations

"""Diálogo de configurações (Conexão, Impressão/Offsets e Diagnóstico)."""

import os
import subprocess
import sys

from PyQt5.QtCore import QThread, pyqtSignal as Signal
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from etiquetas_app.api import ApiClient, ApiError
from etiquetas_app.config import AppConfig, CONFIG_FILE, LOG_FILE, escrever_erro, get_config_dir
from etiquetas_app.pplb import generate_test_label_stream
from etiquetas_app.printer import NO_PRINTER_LABEL, send_batches_raw


class _ConnectionTestWorker(QThread):
    finished_result = Signal(bool, str)

    def __init__(self, api_url: str, api_token: str, parent=None):
        super().__init__(parent)
        self.api_url = api_url
        self.api_token = api_token

    def run(self) -> None:
        client = ApiClient(self.api_url, self.api_token)
        try:
            stats = client.fetch_stats(timeout=20)
            pendentes = stats.get("pendentes", 0)
            confirmados = stats.get("total_confirmados", 0)
            self.finished_result.emit(
                True,
                f"Conexao OK · {pendentes} pendente(s), {confirmados} confirmado(s) no total",
            )
        except ApiError as error:
            self.finished_result.emit(False, f"Falha: {error}")


class SettingsDialog(QDialog):
    """Modal para editar API, offsets térmicos, preferências e consultar diagnóstico."""

    def __init__(self, config: AppConfig, printer_name: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações — BlipAI Etiquetas")
        self.setMinimumSize(600, 480)
        self._config = AppConfig(
            offset_x_mm=config.offset_x_mm,
            offset_y_mm=config.offset_y_mm,
            api_url=config.api_url,
            api_token=config.api_token,
            batch_size=config.batch_size,
            batch_pause=config.batch_pause,
            auto_imprimir=config.auto_imprimir,
            confirmar_csv=config.confirmar_csv,
            extra=dict(config.extra),
        )
        self._printer_name = printer_name
        self._test_worker: _ConnectionTestWorker | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_connection_tab(), "Conexão")
        self.tabs.addTab(self._build_print_tab(), "Impressão / Offsets")
        self.tabs.addTab(self._build_diag_tab(), "Diagnóstico")

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.reject)
        footer.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Salvar configurações")
        self.save_btn.setProperty("btnRole", "primary")
        self.save_btn.clicked.connect(self._on_save)
        footer.addWidget(self.save_btn)
        root.addLayout(footer)

    def _build_connection_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.api_url_edit = QLineEdit(self._config.api_url)
        self.api_url_edit.setPlaceholderText("https://webhook.casadobebeoficial.com.br")
        form.addRow("URL da API:", self.api_url_edit)

        token_row = QHBoxLayout()
        token_row.setSpacing(6)
        self.api_token_edit = QLineEdit(self._config.api_token)
        self.api_token_edit.setEchoMode(QLineEdit.Password)
        token_row.addWidget(self.api_token_edit, 1)

        self.toggle_token_btn = QPushButton("Mostrar")
        self.toggle_token_btn.setCheckable(True)
        self.toggle_token_btn.toggled.connect(self._toggle_token_visibility)
        token_row.addWidget(self.toggle_token_btn)
        form.addRow("Token Bearer:", token_row)

        layout.addLayout(form)

        test_row = QHBoxLayout()
        self.test_conn_btn = QPushButton("Testar conexão")
        self.test_conn_btn.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_conn_btn)
        test_row.addStretch(1)
        layout.addLayout(test_row)

        self.conn_status_label = QLabel("")
        self.conn_status_label.setWordWrap(True)
        layout.addWidget(self.conn_status_label)
        layout.addStretch(1)
        return tab

    def _build_print_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.offset_x_spin = QDoubleSpinBox()
        self.offset_x_spin.setRange(-50.0, 50.0)
        self.offset_x_spin.setSingleStep(0.5)
        self.offset_x_spin.setDecimals(1)
        self.offset_x_spin.setSuffix(" mm")
        self.offset_x_spin.setValue(self._config.offset_x_mm)
        form.addRow("Offset horizontal (X):", self.offset_x_spin)

        self.offset_y_spin = QDoubleSpinBox()
        self.offset_y_spin.setRange(-50.0, 50.0)
        self.offset_y_spin.setSingleStep(0.5)
        self.offset_y_spin.setDecimals(1)
        self.offset_y_spin.setSuffix(" mm")
        self.offset_y_spin.setValue(self._config.offset_y_mm)
        form.addRow("Offset vertical (Y):", self.offset_y_spin)

        self.batch_size_spin = QSpinBox()
        self.batch_size_spin.setRange(1, 500)
        self.batch_size_spin.setValue(self._config.batch_size)
        form.addRow("Tamanho do lote (etiquetas):", self.batch_size_spin)

        self.batch_pause_spin = QDoubleSpinBox()
        self.batch_pause_spin.setRange(0.0, 60.0)
        self.batch_pause_spin.setSingleStep(0.5)
        self.batch_pause_spin.setDecimals(1)
        self.batch_pause_spin.setSuffix(" s")
        self.batch_pause_spin.setValue(self._config.batch_pause)
        form.addRow("Pausa entre lotes:", self.batch_pause_spin)

        layout.addLayout(form)

        self.auto_print_chk = QCheckBox("Imprimir automaticamente novos itens ao chegar da API")
        self.auto_print_chk.setChecked(self._config.auto_imprimir)
        layout.addWidget(self.auto_print_chk)

        self.csv_chk = QCheckBox("Salvar histórico CSV das etiquetas impressas")
        self.csv_chk.setChecked(self._config.confirmar_csv)
        layout.addWidget(self.csv_chk)

        hint = QLabel(
            "A impressão utiliza protocolo BPLB/RAW (3 colunas de 33×17 mm). "
            "Ajuste os offsets caso a etiqueta saia deslocada na térmica."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedLabel")
        layout.addWidget(hint)

        btn_row = QHBoxLayout()
        self.print_test_btn = QPushButton("Imprimir etiqueta teste")
        self.print_test_btn.clicked.connect(self._print_test_label)
        btn_row.addWidget(self.print_test_btn)

        self.gen_bin_btn = QPushButton("Gerar etiqueta_teste.bin")
        self.gen_bin_btn.clicked.connect(self._generate_test_bin)
        btn_row.addWidget(self.gen_bin_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)
        layout.addStretch(1)
        return tab

    def _build_diag_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        info = QLabel(
            f"<b>Configuração:</b> {CONFIG_FILE}<br>"
            f"<b>Arquivo de log:</b> {LOG_FILE}<br>"
            f"<b>Endpoints:</b> /api/etiquetas/produtos · /produtos/confirmar · /stats"
        )
        info.setTextInteractionFlags(info.textInteractionFlags())
        info.setWordWrap(True)
        layout.addWidget(info)

        actions = QHBoxLayout()
        self.open_folder_btn = QPushButton("Abrir pasta do app")
        self.open_folder_btn.clicked.connect(self._open_app_folder)
        actions.addWidget(self.open_folder_btn)

        self.refresh_log_btn = QPushButton("Atualizar log")
        self.refresh_log_btn.clicked.connect(self._reload_log)
        actions.addWidget(self.refresh_log_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.log_viewer = QPlainTextEdit()
        self.log_viewer.setReadOnly(True)
        layout.addWidget(self.log_viewer, 1)
        self._reload_log()
        return tab

    def _toggle_token_visibility(self, checked: bool) -> None:
        self.api_token_edit.setEchoMode(
            QLineEdit.Normal if checked else QLineEdit.Password
        )
        self.toggle_token_btn.setText("Ocultar" if checked else "Mostrar")

    def _test_connection(self) -> None:
        url = self.api_url_edit.text().strip().rstrip("/")
        token = self.api_token_edit.text().strip()
        if not url or not token:
            QMessageBox.warning(self, "Conexão", "Informe a URL da API e o token.")
            return
        self.test_conn_btn.setEnabled(False)
        self.conn_status_label.setStyleSheet("color: #475569;")
        self.conn_status_label.setText("Testando conexão com a API...")
        self._test_worker = _ConnectionTestWorker(url, token, parent=self)
        self._test_worker.finished_result.connect(self._on_test_finished)
        self._test_worker.start()

    def _on_test_finished(self, ok: bool, message: str) -> None:
        self.test_conn_btn.setEnabled(True)
        color = "#0a7a4c" if ok else "#b42318"
        self.conn_status_label.setStyleSheet(f"color: {color}; font-weight: 600;")
        self.conn_status_label.setText(message)

    def _generate_test_bin(self) -> None:
        stream = generate_test_label_stream(
            offset_x_mm=self.offset_x_spin.value(),
            offset_y_mm=self.offset_y_spin.value(),
        )
        path = os.path.join(get_config_dir(), "etiqueta_teste.bin")
        try:
            with open(path, "wb") as fh:
                fh.write(stream)
            QMessageBox.information(
                self,
                "Etiqueta Teste",
                f"Arquivo BPLB gerado em:\n{path}\n\n"
                "Pode ser enviado como RAW para calibrar os offsets.",
            )
        except OSError as error:
            QMessageBox.critical(self, "Erro", f"Falha ao gerar arquivo:\n{error}")

    def _print_test_label(self) -> None:
        if not self._printer_name or self._printer_name == NO_PRINTER_LABEL:
            QMessageBox.warning(
                self,
                "Impressora",
                "Nenhuma impressora válida está selecionada na janela principal.",
            )
            return
        stream = generate_test_label_stream(
            offset_x_mm=self.offset_x_spin.value(),
            offset_y_mm=self.offset_y_spin.value(),
        )
        try:
            send_batches_raw(self._printer_name, [stream], 1, batch_pause=0)
            QMessageBox.information(
                self,
                "Etiqueta Teste",
                f"Etiqueta teste enviada para {self._printer_name}.",
            )
        except Exception as error:
            escrever_erro(f"Teste de impressao: {error}")
            QMessageBox.critical(self, "Erro de impressão", str(error))

    def _open_app_folder(self) -> None:
        target = get_config_dir()
        try:
            if sys.platform.startswith("win"):
                os.startfile(target)  # type: ignore[attr-defined]
            elif sys.platform.startswith("darwin"):
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
        except Exception as error:
            QMessageBox.warning(self, "Pasta", f"Não foi possível abrir a pasta:\n{error}")

    def _reload_log(self) -> None:
        try:
            with open(LOG_FILE, encoding="utf-8") as fh:
                lines = fh.readlines()[-60:]
            self.log_viewer.setPlainText("".join(lines) if lines else "(log vazio)")
        except OSError:
            self.log_viewer.setPlainText("(sem arquivo de log ainda)")

    def _on_save(self) -> None:
        api_url = self.api_url_edit.text().strip().rstrip("/")
        api_token = self.api_token_edit.text().strip()
        if not api_url or not api_token:
            QMessageBox.warning(self, "Configurações", "URL da API e Token são obrigatórios.")
            return
        self._config.api_url = api_url
        self._config.api_token = api_token
        self._config.offset_x_mm = float(self.offset_x_spin.value())
        self._config.offset_y_mm = float(self.offset_y_spin.value())
        self._config.batch_size = int(self.batch_size_spin.value())
        self._config.batch_pause = float(self.batch_pause_spin.value())
        self._config.auto_imprimir = self.auto_print_chk.isChecked()
        self._config.confirmar_csv = self.csv_chk.isChecked()
        self.accept()

    def result_config(self) -> AppConfig:
        return self._config
