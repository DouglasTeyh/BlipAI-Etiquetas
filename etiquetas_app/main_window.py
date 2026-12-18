from __future__ import annotations

"""Janela principal do BlipAI Etiquetas em PyQt5 (compatível com Python 3.8.0)."""

import csv
import os
import time
import urllib.error
import urllib.request
import uuid

from PyQt5.QtCore import Qt, QThread, pyqtSignal as Signal
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAction,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QShortcut,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from etiquetas_app import APP_NAME, VERSAO
from etiquetas_app.api import ApiClient, ApiError, ApiWatcher
from etiquetas_app.config import AppConfig, USER_AGENT, escrever_erro, get_resource_path, load_config, save_config
from etiquetas_app.create_label_dialog import CreateLabelDialog
from etiquetas_app.pplb import build_print_batches, format_price, parse_copies, strip_accents
from etiquetas_app.preview import LabelPreviewWidget
from etiquetas_app.printer import (
    NO_PRINTER_LABEL,
    get_windows_printers,
    save_printed_csv,
    send_batches_raw,
)
from etiquetas_app.product_parser import normalize_product
from etiquetas_app.settings_dialog import SettingsDialog


class _PrintWorker(QThread):
    progress = Signal(int, int, int)  # batch_idx, total_batches, total_labels
    completed = Signal(bool, str, list, str)  # ok, error_msg, printed_uids, api_warning

    def __init__(
        self,
        printer_name: str,
        products: list[dict],
        config: AppConfig,
        api_client: ApiClient,
        used_codes: set,
        parent=None,
    ):
        super().__init__(parent)
        self.printer_name = printer_name
        self.products = [dict(p) for p in products]
        self.config = config
        self.api_client = api_client
        self.used_codes = set(used_codes)

    def run(self) -> None:
        try:
            streams, total_labels = build_print_batches(
                self.products,
                offset_x_mm=self.config.offset_x_mm,
                offset_y_mm=self.config.offset_y_mm,
                batch_size=self.config.batch_size,
                used_codes=self.used_codes,
            )
            escrever_erro(f"{total_labels} etiqueta(s), {len(streams)} lote(s) preparado(s)")
            send_batches_raw(
                self.printer_name,
                streams,
                total_labels,
                batch_pause=self.config.batch_pause,
                on_progress=lambda i, t, c: self.progress.emit(i, t, c),
            )
        except Exception as error:
            escrever_erro(f"Impressao: {error}")
            self.completed.emit(False, str(error), [], "")
            return

        api_warning = ""
        try:
            self.api_client.confirm_items(self.products)
        except ApiError as error:
            api_warning = f"Falha ao confirmar no servidor: {error}"
            escrever_erro(api_warning)

        if self.config.confirmar_csv:
            try:
                itens = [
                    {
                        "fila_id": str(p.get("fila_id", "") or "").strip(),
                        "name": str(p.get("name", "") or "")[:80],
                    }
                    for p in self.products
                ]
                save_printed_csv(itens)
            except OSError as error:
                escrever_erro(f"Falha ao salvar CSV de impressos: {error}")

        printed_uids = [p.get("_uid") for p in self.products if p.get("_uid")]
        escrever_erro("Impressao concluida: todos os lotes foram enviados integralmente ao spooler RAW")
        self.completed.emit(True, "", printed_uids, api_warning)


class _ConfirmRemovalWorker(QThread):
    completed = Signal(bool, str, int)  # ok, error_msg, count

    def __init__(self, api_client: ApiClient, products: list[dict], parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self.products = [dict(p) for p in products]

    def run(self) -> None:
        try:
            self.api_client.confirm_items(self.products)
            self.completed.emit(True, "", len(self.products))
        except ApiError as error:
            escrever_erro(f"Remover da API: {error}")
            self.completed.emit(False, str(error), len(self.products))


class _SyncOnceWorker(QThread):
    completed = Signal(bool, list, dict, str)  # ok, items, stats, error_msg

    def __init__(self, api_client: ApiClient, parent=None):
        super().__init__(parent)
        self.api_client = api_client

    def run(self) -> None:
        try:
            items = self.api_client.fetch_queue(esperar=False)
            stats = {}
            try:
                stats = self.api_client.fetch_stats(timeout=15)
            except ApiError:
                pass
            self.completed.emit(True, items, stats, "")
        except ApiError as error:
            self.completed.emit(False, [], {}, str(error))


class _ImageFetchWorker(QThread):
    loaded = Signal(str, bytes)  # url, raw_bytes

    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self) -> None:
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            self.loaded.emit(self.url, data or b"")
        except Exception:
            self.loaded.emit(self.url, b"")


class _MetadataEnrichWorker(QThread):
    enriched = Signal(list)  # list of (uid, updates_dict)

    def __init__(self, api_client: ApiClient, products: list[dict], parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self.products = [dict(p) for p in products]

    def run(self) -> None:
        results: list[tuple[str, dict]] = []
        cache: dict = {}
        for item in self.products:
            uid = str(item.get("_uid") or "")
            if not uid:
                continue
            updates = self.api_client.enrich_product_metadata(item, cache=cache)
            if updates:
                results.append((uid, updates))
        if results:
            self.enriched.emit(results)


class MainWindow(QMainWindow):
    """Interface principal de impressão e gestão da fila de etiquetas térmicas."""

    COL_SKU = 0
    COL_NAME = 1
    COL_BRAND = 2
    COL_MODEL = 3
    COL_COLOR = 4
    COL_SIZE = 5
    COL_PRICE = 6
    COL_COPIES = 7
    COL_REMOVE = 8

    def __init__(
        self,
        config: AppConfig | None = None,
        api_client: ApiClient | None = None,
        start_watcher: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self._persist_on_disk = config is None
        self.config = config if config is not None else load_config()
        self.api_client = api_client if api_client is not None else ApiClient(
            self.config.api_url, self.config.api_token
        )

        self.queue: list[dict] = []
        self.used_codes: set[str] = set()
        self._known_fila_ids: set[str] = set()
        saved_dismissed = self.config.extra.get("dismissed_fila_ids", []) if isinstance(self.config.extra, dict) else []
        self._dismissed_fila_ids: set[str] = {str(fid).strip() for fid in saved_dismissed if str(fid).strip()}
        self._removed_uids: set[str] = set()
        self._image_cache: dict[str, QPixmap] = {}
        self._image_fetching: set[str] = set()
        self._ultimo_stats: dict = {}
        self._sort_col: int | None = None
        self._sort_desc: bool = False
        self._is_printing: bool = False
        self._updating_detail: bool = False
        self._workers: list[QThread] = []

        self.setWindowTitle(APP_NAME)
        self.resize(1280, 780)
        self.setMinimumSize(1000, 660)
        for rel in ("assets/blipai_etiquetas.ico", "assets/blipai_etiquetas.png"):
            icon_path = get_resource_path(rel)
            if os.path.isfile(icon_path):
                self.setWindowIcon(QIcon(icon_path))
                break

        self._build_ui()
        self._setup_shortcuts()
        self.refresh_printers()
        self._render_table()
        self._update_detail()
        self._update_stats_status()

        if start_watcher:
            self.watcher = ApiWatcher(self.api_client, parent=self)
            self.watcher.connected_changed.connect(self._on_api_status_changed)
            self.watcher.queue_synced.connect(self._on_queue_synced)
            self.watcher.stats_updated.connect(self._on_stats_updated)
            self.watcher.start()
        else:
            self.watcher = None
            self._on_api_status_changed(True, "Pronto")

        escrever_erro(f"App iniciado v{VERSAO} | impressora: {self.current_printer()} | fila: {len(self.queue)}")

    # ------------------------------------------------------------------
    # Construção da UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header_bar())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, 12, 16, 12)
        body_layout.setSpacing(10)
        body_layout.addLayout(self._build_toolbar())

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._build_queue_card())
        self.splitter.addWidget(self._build_detail_card())
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([860, 360])
        body_layout.addWidget(self.splitter, 1)

        root.addWidget(body, 1)
        root.addWidget(self._build_footer_bar())

        self.status_bar = self.statusBar()
        self.status_msg_label = QLabel("Pronto")
        self.status_msg_label.setObjectName("MutedLabel")
        self.status_bar.addWidget(self.status_msg_label, 1)

        self.status_right_label = QLabel("")
        self.status_right_label.setObjectName("MutedLabel")
        self.status_bar.addPermanentWidget(self.status_right_label)

    def _build_header_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("HeaderBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(10)

        png_path = get_resource_path("assets/blipai_etiquetas.png")
        if os.path.isfile(png_path):
            logo = QLabel()
            pix = QPixmap(png_path)
            if not pix.isNull():
                logo.setPixmap(pix.scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                logo.setFixedSize(28, 28)
                layout.addWidget(logo)

        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        layout.addWidget(title)

        self.count_badge = QLabel("0 itens · 0 etiquetas")
        self.count_badge.setObjectName("CountBadge")
        layout.addWidget(self.count_badge)

        layout.addStretch(1)

        self.api_status_btn = QPushButton("● Conectando...")
        self.api_status_btn.setObjectName("ApiStatusPill")
        self.api_status_btn.setProperty("state", "warn")
        self.api_status_btn.setCursor(Qt.PointingHandCursor)
        self.api_status_btn.setToolTip("Clique para sincronizar manualmente com o Webhook")
        self.api_status_btn.clicked.connect(self.sync_now)
        layout.addWidget(self.api_status_btn)

        self.sync_btn = QPushButton("Atualizar")
        self.sync_btn.clicked.connect(self.sync_now)
        layout.addWidget(self.sync_btn)

        self.settings_btn = QPushButton("Configurações")
        self.settings_btn.clicked.connect(self.open_settings)
        layout.addWidget(self.settings_btn)

        return bar

    def _build_toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setPlaceholderText("Buscar por SKU, nome, marca, cor...")
        self.search_input.setMinimumWidth(180)
        self.search_input.textChanged.connect(self._render_table)
        row.addWidget(self.search_input, 1)

        self.new_label_btn = QPushButton("+ Nova etiqueta")
        self.new_label_btn.setProperty("btnRole", "primary")
        self.new_label_btn.setToolTip("Buscar produto no Bling ou criar etiqueta manualmente")
        self.new_label_btn.clicked.connect(self.open_create_label_dialog)
        row.addWidget(self.new_label_btn)

        self.select_all_btn = QPushButton("Selecionar tudo")
        self.select_all_btn.clicked.connect(self.select_all_rows)
        row.addWidget(self.select_all_btn)

        self.edit_item_btn = QPushButton("Editar")
        self.edit_item_btn.setToolTip("Editar dados da etiqueta selecionada")
        self.edit_item_btn.clicked.connect(self.edit_selected_item)
        row.addWidget(self.edit_item_btn)

        self.edit_copies_btn = QPushButton("Cópias")
        self.edit_copies_btn.setToolTip("Editar quantidade de cópias")
        self.edit_copies_btn.clicked.connect(self.edit_selected_copies)
        row.addWidget(self.edit_copies_btn)

        self.duplicate_btn = QPushButton("Duplicar")
        self.duplicate_btn.clicked.connect(self.duplicate_selected_items)
        row.addWidget(self.duplicate_btn)

        self.remove_selected_btn = QPushButton("Remover")
        self.remove_selected_btn.setProperty("btnRole", "danger")
        self.remove_selected_btn.setToolTip("Remover etiquetas selecionadas da fila (Delete)")
        self.remove_selected_btn.clicked.connect(self.remove_selected_items)
        row.addWidget(self.remove_selected_btn)

        self.clear_queue_btn = QPushButton("Limpar fila")
        self.clear_queue_btn.setProperty("btnRole", "danger-ghost")
        self.clear_queue_btn.clicked.connect(self.clear_queue)
        row.addWidget(self.clear_queue_btn)

        self.export_csv_btn = QPushButton("CSV")
        self.export_csv_btn.setToolTip("Exportar fila para arquivo CSV")
        self.export_csv_btn.clicked.connect(self.export_queue_csv)
        row.addWidget(self.export_csv_btn)

        return row

    def _build_queue_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        head = QHBoxLayout()
        lbl = QLabel("Fila de impressão")
        lbl.setObjectName("SectionTitle")
        head.addWidget(lbl)
        head.addStretch(1)
        hint = QLabel("Duplo clique para editar cópias · Delete para remover")
        hint.setObjectName("MutedLabel")
        head.addWidget(hint)
        layout.addLayout(head)

        self.queue_stack = QStackedWidget()

        # Página 0: Tabela
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "SKU",
            "Nome",
            "Marca",
            "Modelo",
            "Cor",
            "Tam",
            "Preço",
            "Cópias",
            "",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_table_context_menu)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self.edit_selected_copies())

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSortIndicatorShown(True)
        header.setMinimumSectionSize(40)
        header.sectionClicked.connect(self._on_header_clicked)
        header.setSectionResizeMode(self.COL_SKU, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_NAME, QHeaderView.Stretch)
        header.setSectionResizeMode(self.COL_BRAND, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_MODEL, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_COLOR, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_SIZE, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_PRICE, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_COPIES, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_REMOVE, QHeaderView.Fixed)

        self.table.setColumnWidth(self.COL_SKU, 96)
        self.table.setColumnWidth(self.COL_BRAND, 96)
        self.table.setColumnWidth(self.COL_MODEL, 72)
        self.table.setColumnWidth(self.COL_COLOR, 80)
        self.table.setColumnWidth(self.COL_SIZE, 44)
        self.table.setColumnWidth(self.COL_PRICE, 94)
        self.table.setColumnWidth(self.COL_COPIES, 54)
        self.table.setColumnWidth(self.COL_REMOVE, 38)

        self.queue_stack.addWidget(self.table)

        # Página 1: Estado vazio
        empty_box = QWidget()
        empty_layout = QVBoxLayout(empty_box)
        empty_layout.setAlignment(Qt.AlignCenter)
        empty_layout.setSpacing(6)
        self.empty_title_label = QLabel("Fila de impressão vazia")
        self.empty_title_label.setObjectName("SectionTitle")
        self.empty_title_label.setAlignment(Qt.AlignCenter)
        self.empty_desc_label = QLabel(
            "Novos produtos do Bling/Webhook sem EAN aparecem aqui automaticamente.\n"
            "Clique em Atualizar para verificar novamente."
        )
        self.empty_desc_label.setObjectName("MutedLabel")
        self.empty_desc_label.setAlignment(Qt.AlignCenter)
        self.empty_desc_label.setWordWrap(True)
        empty_layout.addWidget(self.empty_title_label)
        empty_layout.addWidget(self.empty_desc_label)
        self.queue_stack.addWidget(empty_box)

        layout.addWidget(self.queue_stack, 1)
        return card

    def _build_detail_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        card.setMinimumWidth(275)
        outer = QVBoxLayout(card)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(7)

        prev_title = QLabel("Pré-visualização Térmica")
        prev_title.setObjectName("SectionTitle")
        layout.addWidget(prev_title)

        self.preview_widget = LabelPreviewWidget()
        layout.addWidget(self.preview_widget)

        det_title = QLabel("Detalhes do Item")
        det_title.setObjectName("SectionTitle")
        layout.addWidget(det_title)

        img_wrap = QHBoxLayout()
        img_wrap.setAlignment(Qt.AlignCenter)
        self.detail_image_label = QLabel("Sem imagem")
        self.detail_image_label.setFixedSize(120, 120)
        self.detail_image_label.setAlignment(Qt.AlignCenter)
        self.detail_image_label.setStyleSheet(
            "border: 1px solid #d4d4d8; border-radius: 6px; background: #fafafa; color: #71717a; font-size: 11px;"
        )
        img_wrap.addWidget(self.detail_image_label)
        layout.addLayout(img_wrap)

        form = QFormLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(2)
        form.setLabelAlignment(Qt.AlignLeft)
        self._detail_labels: dict[str, QLabel] = {}
        fields = (
            ("sku", "SKU:"),
            ("barcode", "EAN/Barcode:"),
            ("name", "Nome:"),
            ("brand", "Marca:"),
            ("model", "Modelo:"),
            ("color", "Cor:"),
            ("size", "Tamanho:"),
            ("price", "Preço:"),
            ("quantity", "Estoque:"),
            ("id", "ID Bling:"),
        )
        for key, caption in fields:
            val_label = QLabel("-")
            val_label.setWordWrap(True)
            val_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            key_label = QLabel(caption)
            key_label.setObjectName("MutedLabel")
            form.addRow(key_label, val_label)
            self._detail_labels[key] = val_label
        layout.addLayout(form)

        # Controle rápido de cópias do item focado
        copies_row = QHBoxLayout()
        copies_row.setSpacing(6)
        copies_lbl = QLabel("Cópias:")
        copies_lbl.setObjectName("MutedLabel")
        copies_row.addWidget(copies_lbl)

        self.detail_minus_btn = QPushButton("−")
        self.detail_minus_btn.setProperty("btnRole", "stepper")
        self.detail_minus_btn.setFixedSize(32, 30)
        self.detail_minus_btn.clicked.connect(lambda: self._step_focused_copies(-1))
        copies_row.addWidget(self.detail_minus_btn)

        self.detail_copies_spin = QSpinBox()
        self.detail_copies_spin.setRange(1, 9999)
        self.detail_copies_spin.valueChanged.connect(self._on_detail_copies_changed)
        copies_row.addWidget(self.detail_copies_spin, 1)

        self.detail_plus_btn = QPushButton("+")
        self.detail_plus_btn.setProperty("btnRole", "stepper")
        self.detail_plus_btn.setFixedSize(32, 30)
        self.detail_plus_btn.clicked.connect(lambda: self._step_focused_copies(1))
        copies_row.addWidget(self.detail_plus_btn)
        layout.addLayout(copies_row)

        self.detail_remove_btn = QPushButton("Remover este item da fila")
        self.detail_remove_btn.setProperty("btnRole", "danger")
        self.detail_remove_btn.clicked.connect(self._remove_focused_item)
        layout.addWidget(self.detail_remove_btn)

        layout.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return card

    def _build_footer_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("FooterBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(10)

        printer_lbl = QLabel("Impressora:")
        printer_lbl.setObjectName("SectionTitle")
        layout.addWidget(printer_lbl)

        self.printer_combo = QComboBox()
        self.printer_combo.setMinimumWidth(180)
        self.printer_combo.setMaximumWidth(280)
        self.printer_combo.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        layout.addWidget(self.printer_combo, 1)

        self.refresh_printers_btn = QPushButton("Recarregar")
        self.refresh_printers_btn.setToolTip("Atualizar lista de impressoras")
        self.refresh_printers_btn.clicked.connect(self.refresh_printers)
        layout.addWidget(self.refresh_printers_btn)

        layout.addStretch(1)

        self.total_summary_label = QLabel("0 etiquetas · Total R$ 0,00")
        self.total_summary_label.setObjectName("TotalSummary")
        self.total_summary_label.setMinimumWidth(170)
        layout.addWidget(self.total_summary_label)

        self.print_selected_btn = QPushButton("Imprimir selecionadas")
        self.print_selected_btn.clicked.connect(lambda: self.print_queue(only_selected=True))
        layout.addWidget(self.print_selected_btn)

        self.print_all_btn = QPushButton("IMPRIMIR FILA")
        self.print_all_btn.setProperty("btnRole", "primary")
        self.print_all_btn.setMinimumHeight(38)
        self.print_all_btn.clicked.connect(lambda: self.print_queue(only_selected=False))
        layout.addWidget(self.print_all_btn)

        return bar

    def _setup_shortcuts(self) -> None:
        del_shortcut = QShortcut(QKeySequence(Qt.Key_Delete), self.table)
        del_shortcut.setContext(Qt.WidgetShortcut)
        del_shortcut.activated.connect(self.remove_selected_items)

        bs_shortcut = QShortcut(QKeySequence(Qt.Key_Backspace), self.table)
        bs_shortcut.setContext(Qt.WidgetShortcut)
        bs_shortcut.activated.connect(self.remove_selected_items)

        find_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        find_shortcut.activated.connect(self.search_input.setFocus)

    # ------------------------------------------------------------------
    # Helpers de dados e seleção
    # ------------------------------------------------------------------
    @staticmethod
    def _ensure_uid(product: dict) -> dict:
        item = normalize_product(product)
        if not item.get("_uid"):
            item["_uid"] = uuid.uuid4().hex
        item["copies"] = parse_copies(item)
        return item

    def set_queue_items(self, products: list[dict]) -> None:
        """Substitui a fila local (útil em testes e carga inicial)."""
        self.queue = [self._ensure_uid(p) for p in products]
        self._removed_uids.clear()
        self._known_fila_ids = {
            str(p.get("fila_id") or "").strip()
            for p in self.queue
            if str(p.get("fila_id") or "").strip()
        }
        self._render_table()
        self._update_detail()

    def add_product(self, product: dict) -> dict:
        """Adiciona manualmente um item na fila."""
        item = self._ensure_uid(product)
        self.queue.append(item)
        fila_id = str(item.get("fila_id") or "").strip()
        if fila_id:
            self._known_fila_ids.add(fila_id)
            self._dismissed_fila_ids.discard(fila_id)
        self._render_table()
        self._update_detail()
        self._set_status(f"Fila: {len(self.queue)} item(ns)")
        return item

    def _filtered_queue(self) -> list[dict]:
        term = strip_accents(self.search_input.text()).lower().strip()
        if not term:
            return list(self.queue)
        matched: list[dict] = []
        for p in self.queue:
            haystack = strip_accents(
                " ".join(
                    str(p.get(field, "") or "")
                    for field in ("sku", "name", "brand", "model", "color", "size", "barcode")
                )
            ).lower()
            if term in haystack:
                matched.append(p)
        return matched

    def _find_by_uid(self, uid: str) -> dict | None:
        for item in self.queue:
            if item.get("_uid") == uid:
                return item
        return None

    def selected_products(self) -> list[dict]:
        """Retorna os produtos atualmente selecionados na tabela (ordem visual)."""
        seen_uids: set[str] = set()
        products: list[dict] = []
        for idx in self.table.selectionModel().selectedRows():
            cell = self.table.item(idx.row(), self.COL_SKU)
            if cell is None:
                continue
            uid = cell.data(Qt.UserRole)
            if not uid or uid in seen_uids:
                continue
            seen_uids.add(uid)
            product = self._find_by_uid(uid)
            if product is not None:
                products.append(product)
        return products

    def _focused_product(self) -> dict | None:
        selected = self.selected_products()
        if selected:
            return selected[0]
        row = self.table.currentRow()
        if row >= 0:
            cell = self.table.item(row, self.COL_SKU)
            if cell is not None:
                return self._find_by_uid(cell.data(Qt.UserRole))
        return None

    # ------------------------------------------------------------------
    # Renderização da tabela e detalhes
    # ------------------------------------------------------------------
    def _render_table(self) -> None:
        selected_uids = {p.get("_uid") for p in self.selected_products()}
        visible = self._filtered_queue()

        self.table.blockSignals(True)
        self.table.setRowCount(len(visible))

        total_labels = 0
        total_price = 0.0

        for row_idx, product in enumerate(visible):
            uid = product["_uid"]
            copies = parse_copies(product)
            total_labels += copies
            try:
                total_price += float(product.get("price") or 0.0) * copies
            except (TypeError, ValueError):
                pass

            sku_val = str(product.get("sku") or "").strip()
            missing_sku = not sku_val

            values = (
                sku_val or "(SEM SKU)",
                str(product.get("name") or ""),
                str(product.get("brand") or ""),
                str(product.get("model") or ""),
                str(product.get("color") or ""),
                str(product.get("size") or ""),
                format_price(product.get("price")),
                str(copies),
            )

            for col_idx, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col_idx == self.COL_SKU:
                    item.setData(Qt.UserRole, uid)
                if col_idx == self.COL_PRICE:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                elif col_idx in (self.COL_COPIES, self.COL_SIZE):
                    item.setTextAlignment(Qt.AlignCenter)
                else:
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)

                if missing_sku:
                    item.setBackground(QColor("#fffaeb"))
                    item.setForeground(QColor("#92600f"))

                self.table.setItem(row_idx, col_idx, item)

            # Botão de remoção por linha
            remove_btn = QPushButton("✕")
            remove_btn.setProperty("btnRole", "row-remove")
            remove_btn.setToolTip("Remover esta etiqueta da fila")
            remove_btn.setCursor(Qt.PointingHandCursor)
            remove_btn.clicked.connect(lambda _checked=False, target_uid=uid: self._remove_by_uid(target_uid))

            btn_wrap = QWidget()
            btn_layout = QHBoxLayout(btn_wrap)
            btn_layout.setContentsMargins(2, 2, 2, 2)
            btn_layout.setAlignment(Qt.AlignCenter)
            btn_layout.addWidget(remove_btn)
            self.table.setCellWidget(row_idx, self.COL_REMOVE, btn_wrap)

            if uid in selected_uids:
                self.table.selectRow(row_idx)

        self.table.blockSignals(False)

        if visible:
            self.queue_stack.setCurrentIndex(0)
        else:
            if self.queue and self.search_input.text().strip():
                self.empty_title_label.setText("Nenhuma etiqueta corresponde à busca")
                self.empty_desc_label.setText("Limpe ou altere o termo digitado para visualizar os itens da fila.")
            else:
                self.empty_title_label.setText("Fila de impressão vazia")
                self.empty_desc_label.setText(
                    "Novos produtos do Bling/Webhook sem EAN aparecem aqui automaticamente.\n"
                    "Clique em Atualizar para verificar novamente."
                )
            self.queue_stack.setCurrentIndex(1)

        total_items = len(visible)
        self.count_badge.setText(
            f"{total_items} {'item' if total_items == 1 else 'itens'} · "
            f"{total_labels} {'etiqueta' if total_labels == 1 else 'etiquetas'}"
        )
        self.total_summary_label.setText(
            f"{total_labels} {'etiqueta' if total_labels == 1 else 'etiquetas'} · "
            f"Total {format_price(total_price)}"
        )
        self._update_action_states()

    def _update_action_states(self) -> None:
        sel_count = len(self.selected_products())
        has_queue = bool(self.queue)
        busy = self._is_printing

        self.remove_selected_btn.setEnabled(sel_count > 0 and not busy)
        self.remove_selected_btn.setText(f"Remover ({sel_count})" if sel_count > 0 else "Remover")
        self.edit_item_btn.setEnabled(sel_count > 0 and not busy)
        self.edit_copies_btn.setEnabled(sel_count > 0 and not busy)
        self.duplicate_btn.setEnabled(sel_count > 0 and not busy)
        self.clear_queue_btn.setEnabled(has_queue and not busy)
        self.export_csv_btn.setEnabled(has_queue)
        self.select_all_btn.setEnabled(self.table.rowCount() > 0)

        self.print_selected_btn.setEnabled(sel_count > 0 and not busy)
        self.print_selected_btn.setText(
            f"Imprimir selecionadas ({sel_count})" if sel_count > 0 else "Imprimir selecionadas"
        )
        self.print_all_btn.setEnabled(has_queue and not busy)
        self.print_all_btn.setText("Imprimindo..." if busy else "IMPRIMIR FILA")

    def _on_selection_changed(self) -> None:
        self._update_detail()
        self._update_action_states()

    def _update_detail(self) -> None:
        product = self._focused_product()
        self._updating_detail = True
        try:
            if product is None:
                for label in self._detail_labels.values():
                    label.setText("-")
                self.detail_copies_spin.setValue(1)
                self.detail_copies_spin.setEnabled(False)
                self.detail_minus_btn.setEnabled(False)
                self.detail_plus_btn.setEnabled(False)
                self.detail_remove_btn.setEnabled(False)
                self.detail_image_label.setPixmap(QPixmap())
                self.detail_image_label.setText("Sem imagem")
                self.preview_widget.set_product(None, self.config.offset_x_mm, self.config.offset_y_mm)
                return

            self._detail_labels["sku"].setText(str(product.get("sku") or "(sem SKU)"))
            self._detail_labels["barcode"].setText(str(product.get("barcode") or "sem código"))
            self._detail_labels["name"].setText(str(product.get("name") or "-"))
            self._detail_labels["brand"].setText(str(product.get("brand") or "-"))
            self._detail_labels["model"].setText(str(product.get("model") or "-"))
            self._detail_labels["color"].setText(str(product.get("color") or "-"))
            self._detail_labels["size"].setText(str(product.get("size") or "-"))
            self._detail_labels["price"].setText(format_price(product.get("price")))
            self._detail_labels["quantity"].setText(str(product.get("quantity") if product.get("quantity") not in (None, "") else "-"))
            self._detail_labels["id"].setText(str(product.get("id") or "-"))

            self._update_detail_image(str(product.get("image_url") or "").strip())

            self.detail_copies_spin.setValue(parse_copies(product))
            enabled = not self._is_printing
            self.detail_copies_spin.setEnabled(enabled)
            self.detail_minus_btn.setEnabled(enabled)
            self.detail_plus_btn.setEnabled(enabled)
            self.detail_remove_btn.setEnabled(enabled)

            self.preview_widget.set_product(product, self.config.offset_x_mm, self.config.offset_y_mm)
        finally:
            self._updating_detail = False

    def _update_detail_image(self, url: str) -> None:
        if not url:
            self.detail_image_label.setPixmap(QPixmap())
            self.detail_image_label.setText("Sem imagem")
            return
        cached = self._image_cache.get(url)
        if cached is not None:
            if not cached.isNull():
                scaled = cached.scaled(114, 114, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.detail_image_label.setPixmap(scaled)
                self.detail_image_label.setText("")
            else:
                self.detail_image_label.setPixmap(QPixmap())
                self.detail_image_label.setText("Sem imagem")
            return
        self.detail_image_label.setPixmap(QPixmap())
        self.detail_image_label.setText("Carregando...")
        if url not in self._image_fetching:
            self._image_fetching.add(url)
            worker = _ImageFetchWorker(url, parent=self)
            self._track_worker(worker)
            worker.loaded.connect(self._on_image_loaded)
            worker.start()

    def _on_image_loaded(self, url: str, raw_bytes: bytes) -> None:
        self._image_fetching.discard(url)
        pix = QPixmap()
        if raw_bytes:
            pix.loadFromData(raw_bytes)
        self._image_cache[url] = pix
        focused = self._focused_product()
        if focused is not None and str(focused.get("image_url") or "").strip() == url:
            self._update_detail_image(url)

    def _on_header_clicked(self, col: int) -> None:
        if col == self.COL_REMOVE:
            return
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = False

        field_map = {
            self.COL_SKU: "sku",
            self.COL_NAME: "name",
            self.COL_BRAND: "brand",
            self.COL_MODEL: "model",
            self.COL_COLOR: "color",
            self.COL_SIZE: "size",
            self.COL_PRICE: "price",
            self.COL_COPIES: "copies",
        }
        key_name = field_map.get(col)
        if not key_name:
            return

        def sort_key(p: dict):
            if key_name in ("price", "copies"):
                try:
                    return float(str(p.get(key_name) or 0).replace(",", "."))
                except ValueError:
                    return 0.0
            return strip_accents(str(p.get(key_name) or "")).lower()

        self.queue.sort(key=sort_key, reverse=self._sort_desc)
        order = Qt.DescendingOrder if self._sort_desc else Qt.AscendingOrder
        self.table.horizontalHeader().setSortIndicator(col, order)
        self._render_table()

    def _show_table_context_menu(self, pos) -> None:
        selected = self.selected_products()
        if not selected:
            return
        menu = QMenu(self)
        act_edit = QAction("Editar dados da etiqueta...", self)
        act_edit.triggered.connect(self.edit_selected_item)
        act_copies = QAction("Editar cópias...", self)
        act_copies.triggered.connect(self.edit_selected_copies)
        act_dup = QAction("Duplicar", self)
        act_dup.triggered.connect(self.duplicate_selected_items)
        act_print = QAction(f"Imprimir selecionadas ({len(selected)})", self)
        act_print.triggered.connect(lambda: self.print_queue(only_selected=True))
        act_remove = QAction(f"Remover da fila ({len(selected)})", self)
        act_remove.triggered.connect(self.remove_selected_items)

        menu.addAction(act_edit)
        menu.addAction(act_copies)
        menu.addAction(act_dup)
        menu.addAction(act_print)
        menu.addSeparator()
        menu.addAction(act_remove)
        menu.exec_(self.table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Ações na fila (seleção, edição, duplicação, remoção, CSV)
    # ------------------------------------------------------------------
    def open_create_label_dialog(self) -> None:
        dlg = CreateLabelDialog(self.api_client, config=self.config, parent=self)
        if dlg.exec_() != CreateLabelDialog.Accepted:
            return
        created = dlg.result_product()
        added = self.add_product(created)
        for row_idx in range(self.table.rowCount()):
            cell = self.table.item(row_idx, self.COL_SKU)
            if cell is not None and cell.data(Qt.UserRole) == added["_uid"]:
                self.table.selectRow(row_idx)
                break
        self._set_status(f"Etiqueta adicionada: {added.get('sku') or added.get('name')}")

    def edit_selected_item(self) -> None:
        product = self._focused_product()
        if product is None:
            QMessageBox.information(self, "Fila", "Selecione um item na fila para editar.")
            return
        dlg = CreateLabelDialog(
            self.api_client,
            config=self.config,
            initial_product=product,
            parent=self,
        )
        if dlg.exec_() != CreateLabelDialog.Accepted:
            return
        updated = dlg.result_product()
        updated["_uid"] = product["_uid"]
        for idx, item in enumerate(self.queue):
            if item.get("_uid") == product["_uid"]:
                self.queue[idx] = updated
                break
        self._render_table()
        self._update_detail()
        self._set_status(f"Etiqueta atualizada: {updated.get('sku') or updated.get('name')}")

    def select_all_rows(self) -> None:
        self.table.selectAll()

    def _step_focused_copies(self, delta: int) -> None:
        self.detail_copies_spin.setValue(max(1, self.detail_copies_spin.value() + delta))

    def _on_detail_copies_changed(self, value: int) -> None:
        if self._updating_detail:
            return
        product = self._focused_product()
        if product is None:
            return
        product["copies"] = max(1, int(value))
        product["_copies_edited"] = True
        self._render_table()

    def edit_selected_copies(self) -> None:
        products = self.selected_products()
        if not products:
            QMessageBox.information(self, "Fila", "Selecione um ou mais itens na fila para editar as cópias.")
            return
        current = parse_copies(products[0])
        val, ok = QInputDialog.getInt(
            self,
            "Editar cópias",
            f"Quantidade de cópias para {len(products)} {'item' if len(products) == 1 else 'itens'}:",
            current,
            1,
            9999,
        )
        if not ok:
            return
        for p in products:
            p["copies"] = val
            p["_copies_edited"] = True
        self._render_table()
        self._update_detail()

    def duplicate_selected_items(self) -> None:
        products = self.selected_products()
        if not products:
            QMessageBox.information(self, "Fila", "Selecione um ou mais itens na fila para duplicar.")
            return
        for product in products:
            dup = dict(product)
            dup["_uid"] = uuid.uuid4().hex
            dup["copies"] = 1
            dup["_copies_edited"] = True
            self.queue.append(dup)
        self._render_table()
        self._set_status(f"{len(products)} item(ns) duplicado(s)")

    def _remove_by_uid(self, uid: str) -> None:
        product = self._find_by_uid(uid)
        if product is not None:
            self.remove_items([product], title="Remover etiqueta")

    def _remove_focused_item(self) -> None:
        product = self._focused_product()
        if product is not None:
            self.remove_items([product], title="Remover etiqueta")

    def remove_selected_items(self) -> None:
        products = self.selected_products()
        if not products:
            QMessageBox.information(self, "Remover", "Selecione um ou mais itens na fila para remover.")
            return
        self.remove_items(products, title="Remover etiqueta(s)")

    def clear_queue(self) -> None:
        if not self.queue:
            return
        self.remove_items(list(self.queue), title="Limpar toda a fila")

    def remove_items(self, products: list[dict], title: str = "Remover etiqueta(s)") -> None:
        """Solicita confirmação e remove itens da fila local e opcionalmente da API."""
        if not products or self._is_printing:
            return

        if len(products) == 1:
            p = products[0]
            sku = str(p.get("sku") or "SEM SKU")
            name = str(p.get("name") or "Produto")
            msg = f"Deseja remover a etiqueta abaixo da fila?\n\n• {sku} — {name}"
        else:
            preview_lines = "\n".join(
                f"• {p.get('sku') or 'SEM SKU'} — {str(p.get('name') or '')[:45]}"
                for p in products[:5]
            )
            extra = f"\n... e mais {len(products) - 5} item(ns)." if len(products) > 5 else ""
            msg = f"Deseja remover {len(products)} etiqueta(s) da fila?\n\n{preview_lines}{extra}"

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(title)
        box.setText(msg)

        has_server_ids = any(str(p.get("fila_id") or "").strip() for p in products)
        chk = None
        if has_server_ids:
            chk = QCheckBox("Remover definitivamente da fila do servidor (não voltará ao recarregar)")
            chk.setChecked(True)
            box.setCheckBox(chk)

        btn_yes = box.addButton("Remover", QMessageBox.AcceptRole)
        box.addButton("Cancelar", QMessageBox.RejectRole)
        box.exec_()

        if box.clickedButton() is not btn_yes:
            return

        remove_from_server = bool(chk.isChecked()) if chk is not None else False
        self.confirm_and_remove_items(products, remove_from_server=remove_from_server)

    def _persist_dismissed_fila_ids(self) -> None:
        if not isinstance(self.config.extra, dict):
            self.config.extra = {}
        dismissed_list = sorted(self._dismissed_fila_ids)[-500:]
        self.config.extra["dismissed_fila_ids"] = dismissed_list
        if self._persist_on_disk:
            try:
                save_config(self.config)
            except OSError:
                pass

    def confirm_and_remove_items(self, products: list[dict], remove_from_server: bool = True) -> list[dict]:
        """Remove os itens da fila local e dispara confirmação assíncrona na API se aplicável.

        Se houver cópias duplicadas com o mesmo `fila_id` permanecendo na fila,
        NÃO confirma esse `fila_id` no servidor nem o marca como descartado.
        """
        uids_to_remove = {p.get("_uid") for p in products if p.get("_uid")}
        removed = [p for p in self.queue if p.get("_uid") in uids_to_remove]
        if not removed:
            return []

        self._removed_uids.update(uids_to_remove)
        self.queue = [p for p in self.queue if p.get("_uid") not in uids_to_remove]
        remaining_fila_ids = {
            str(p.get("fila_id") or "").strip()
            for p in self.queue
            if str(p.get("fila_id") or "").strip()
        }

        to_confirm_server: list[dict] = []
        seen_confirm_ids: set[str] = set()
        for item in removed:
            fila_id = str(item.get("fila_id") or "").strip()
            if not fila_id or fila_id in remaining_fila_ids:
                continue
            self._dismissed_fila_ids.add(fila_id)
            if remove_from_server and fila_id not in seen_confirm_ids:
                seen_confirm_ids.add(fila_id)
                to_confirm_server.append(item)

        self._persist_dismissed_fila_ids()
        self.table.clearSelection()
        self._render_table()
        self._update_detail()

        if to_confirm_server:
            self._set_status(f"Removendo {len(removed)} item(ns) da fila e do servidor...")
            worker = _ConfirmRemovalWorker(self.api_client, to_confirm_server, parent=self)
            self._track_worker(worker)
            worker.completed.connect(self._on_server_removal_completed)
            worker.start()
        else:
            self._set_status(f"{len(removed)} item(ns) removido(s) da fila")
        return to_confirm_server

    def _on_server_removal_completed(self, ok: bool, error_msg: str, count: int) -> None:
        if ok:
            self._set_status(f"{count} item(ns) removido(s) da fila e do servidor")
            if self.watcher is not None:
                self.watcher.trigger_sync()
        else:
            self._set_status(f"Removido localmente, mas falhou no servidor: {error_msg}")
            QMessageBox.warning(
                self,
                "Aviso de sincronização",
                f"Os itens foram removidos da fila local, mas não foi possível confirmar "
                f"a remoção no servidor:\n\n{error_msg}\n\n"
                "Eles podem reaparecer ao reabrir o programa.",
            )

    def export_queue_csv(self) -> None:
        if not self.queue:
            QMessageBox.information(self, "Fila", "A fila está vazia.")
            return
        default_name = f"fila_etiquetas_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar fila em CSV",
            default_name,
            "CSV (*.csv)",
        )
        if not path:
            return
        cols = ("sku", "barcode", "name", "brand", "model", "color", "size", "price", "copies", "id", "fila_id")
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
                writer.writeheader()
                for p in self.queue:
                    writer.writerow({c: p.get(c, "") for c in cols})
            self._set_status(f"Fila exportada: {path}")
        except OSError as error:
            QMessageBox.critical(self, "Exportação", f"Falha ao exportar:\n{error}")

    # ------------------------------------------------------------------
    # Sincronização com API
    # ------------------------------------------------------------------
    def sync_now(self) -> None:
        self._set_status("Sincronizando fila com a API...")
        self.sync_btn.setEnabled(False)
        worker = _SyncOnceWorker(self.api_client, parent=self)
        self._track_worker(worker)
        worker.completed.connect(self._on_manual_sync_completed)
        worker.start()

    def _on_manual_sync_completed(self, ok: bool, items: list, stats: dict, error_msg: str) -> None:
        self.sync_btn.setEnabled(True)
        if not ok:
            self._on_api_status_changed(False, error_msg)
            QMessageBox.warning(self, "API", f"Não foi possível sincronizar:\n{error_msg}")
            return
        self._on_api_status_changed(True, "API conectada")
        added = self._merge_api_items(items)
        if stats:
            self._on_stats_updated(stats)
        self._set_status(f"Sincronizado · {added} novo(s) | Fila: {len(self.queue)} item(ns)")

    def _on_api_status_changed(self, connected: bool, detail: str) -> None:
        if connected:
            self.api_status_btn.setText("● API conectada")
            self.api_status_btn.setProperty("state", "ok")
            self.api_status_btn.setToolTip("Conectado ao Webhook BlipAI. Clique para atualizar.")
        else:
            self.api_status_btn.setText("● API desconectada")
            self.api_status_btn.setProperty("state", "err")
            self.api_status_btn.setToolTip(f"Erro na API: {detail}")
        self.api_status_btn.style().unpolish(self.api_status_btn)
        self.api_status_btn.style().polish(self.api_status_btn)

    def _on_queue_synced(self, items: list, _is_full_sync: bool) -> None:
        added = self._merge_api_items(items)
        if added > 0:
            self._set_status(f"API: {added} produto(s) novo(s) | Fila: {len(self.queue)} item(ns)")
            if self.config.auto_imprimir and not self._is_printing:
                self.print_queue(only_selected=False)

    def _merge_api_items(self, items: list[dict]) -> int:
        new_items: list[dict] = []
        for raw in items:
            fila_id = str(raw.get("fila_id") or "").strip()
            if not fila_id:
                continue
            if fila_id in self._known_fila_ids or fila_id in self._dismissed_fila_ids:
                continue
            self._known_fila_ids.add(fila_id)
            new_items.append(self._ensure_uid(raw))

        if new_items:
            self.queue.extend(new_items)
            self._render_table()
            if self.table.currentRow() < 0 and self.table.rowCount() > 0:
                self.table.selectRow(0)
            self._update_detail()
            need_enrich = [
                p for p in new_items
                if not str(p.get("image_url") or "").strip() or p.get("quantity") in (None, "")
            ]
            if need_enrich and hasattr(self.api_client, "enrich_product_metadata"):
                enricher = _MetadataEnrichWorker(self.api_client, need_enrich, parent=self)
                self._track_worker(enricher)
                enricher.enriched.connect(self._on_metadata_enriched)
                enricher.start()
        return len(new_items)

    def _on_metadata_enriched(self, results: list) -> None:
        if not results:
            return
        changed = False
        by_uid = {item.get("_uid"): item for item in self.queue if item.get("_uid")}
        for uid, updates in results:
            item = by_uid.get(uid)
            if item is None:
                continue
            if updates.get("image_url") and not str(item.get("image_url") or "").strip():
                item["image_url"] = updates["image_url"]
                changed = True
            if updates.get("quantity") not in (None, "") and item.get("quantity") in (None, ""):
                item["quantity"] = updates["quantity"]
                if not item.get("_copies_edited"):
                    try:
                        item["copies"] = max(1, int(float(updates["quantity"])))
                    except (TypeError, ValueError):
                        pass
                changed = True
        if changed:
            self._render_table()
            self._update_detail()

    def _on_stats_updated(self, stats: dict) -> None:
        self._ultimo_stats = dict(stats or {})
        self._update_stats_status()

    def _update_stats_status(self) -> None:
        pendentes = self._ultimo_stats.get("pendentes", "--")
        hoje = self._ultimo_stats.get("impressos_periodo", "--")
        self.status_right_label.setText(
            f"Pendentes API: {pendentes}  ·  Impressos hoje: {hoje}  ·  v{VERSAO}"
        )

    # ------------------------------------------------------------------
    # Impressão
    # ------------------------------------------------------------------
    def refresh_printers(self) -> None:
        names = get_windows_printers()
        current = self.current_printer()
        self.printer_combo.clear()
        self.printer_combo.addItems(names)
        if current and current in names:
            self.printer_combo.setCurrentText(current)
        elif names:
            self.printer_combo.setCurrentIndex(0)

    def current_printer(self) -> str:
        return self.printer_combo.currentText().strip() if hasattr(self, "printer_combo") else ""

    def print_queue(self, only_selected: bool = False) -> None:
        if self._is_printing:
            return
        escrever_erro("Botao IMPRIMIR clicado")
        active_uids = {p.get("_uid") for p in self.queue if p.get("_uid")}
        raw_products = self.selected_products() if only_selected else list(self.queue)
        products = [
            dict(p) for p in raw_products
            if p.get("_uid")
            and p.get("_uid") in active_uids
            and p.get("_uid") not in self._removed_uids
            and str(p.get("fila_id") or "").strip() not in self._dismissed_fila_ids
        ]
        if not self.queue or (not products and not only_selected):
            QMessageBox.warning(self, "Impressão", "A fila está vazia.")
            return

        if not products:
            QMessageBox.information(self, "Impressão", "Nenhum item selecionado.")
            return

        printer_name = self.current_printer()
        escrever_erro(f"Fila: {len(products)} itens | impressora selecionada: {printer_name}")
        if not printer_name or printer_name == NO_PRINTER_LABEL:
            QMessageBox.critical(
                self,
                "Impressão",
                "Não foi encontrada nenhuma impressora ativa no sistema.",
            )
            return

        self._is_printing = True
        self._update_action_states()
        self._set_status(f"Preparando impressão de {len(products)} item(ns)...")

        cfg_snapshot = AppConfig(
            offset_x_mm=self.config.offset_x_mm,
            offset_y_mm=self.config.offset_y_mm,
            api_url=self.config.api_url,
            api_token=self.config.api_token,
            batch_size=self.config.batch_size,
            batch_pause=self.config.batch_pause,
            auto_imprimir=self.config.auto_imprimir,
            confirmar_csv=self.config.confirmar_csv,
            extra=dict(self.config.extra),
        )
        worker = _PrintWorker(
            printer_name=printer_name,
            products=products,
            config=cfg_snapshot,
            api_client=self.api_client,
            used_codes=self.used_codes,
            parent=self,
        )
        self._track_worker(worker)
        worker.progress.connect(
            lambda idx, tot, cnt: self._set_status(f"Enviando lote {idx}/{tot} ({cnt} etiquetas)...")
        )
        worker.completed.connect(self._on_print_completed)
        worker.start()

    def _on_print_completed(self, ok: bool, error_msg: str, printed_uids: list, api_warning: str) -> None:
        self._is_printing = False
        if not ok:
            self._update_action_states()
            self._set_status(f"Erro de impressão: {error_msg}")
            QMessageBox.critical(self, "Erro de impressão", error_msg)
            return

        self.apply_printed_cleanup(printed_uids)
        self._update_action_states()

        if api_warning:
            self._set_status("Impressão concluída (aviso ao confirmar na API)")
            QMessageBox.warning(
                self,
                "Impressão concluída com aviso",
                f"As etiquetas foram enviadas à impressora com sucesso, porém houve "
                f"falha ao confirmar no servidor:\n\n{api_warning}",
            )
        else:
            self._set_status("Impressão concluída com sucesso")
            if self.watcher is not None:
                self.watcher.trigger_sync()
            QMessageBox.information(self, "Impressão", "Etiquetas enviadas com sucesso!")

    def apply_printed_cleanup(self, printed_uids: list[str]) -> None:
        """Remove da fila os itens efetivamente impressos."""
        uid_set = set(printed_uids)
        if not uid_set:
            return
        removed = [p for p in self.queue if p.get("_uid") in uid_set]
        self.queue = [p for p in self.queue if p.get("_uid") not in uid_set]
        remaining_ids = {
            str(p.get("fila_id") or "").strip()
            for p in self.queue
            if str(p.get("fila_id") or "").strip()
        }
        self._removed_uids.update(uid_set)
        for item in removed:
            fid = str(item.get("fila_id") or "").strip()
            if fid and fid not in remaining_ids:
                self._dismissed_fila_ids.add(fid)
        self._persist_dismissed_fila_ids()
        self._render_table()
        self._update_detail()

    # ------------------------------------------------------------------
    # Configurações e ciclo de vida
    # ------------------------------------------------------------------
    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, printer_name=self.current_printer(), parent=self)
        if dlg.exec_() != SettingsDialog.Accepted:
            return
        self.config = dlg.result_config()
        try:
            save_config(self.config)
        except OSError as error:
            QMessageBox.warning(self, "Configurações", f"Falha ao salvar arquivo:\n{error}")
        self.api_client.update_credentials(self.config.api_url, self.config.api_token)
        self._update_detail()
        self._set_status("Configurações salvas")
        if self.watcher is not None:
            self.watcher.trigger_sync()

    def _set_status(self, text: str) -> None:
        self.status_msg_label.setText(text)

    def _track_worker(self, worker: QThread) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    def closeEvent(self, event) -> None:
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher.wait(1500)
        for worker in list(self._workers):
            if worker.isRunning():
                worker.wait(1000)
        super().closeEvent(event)
