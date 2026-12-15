from __future__ import annotations

"""Diálogo para criar etiqueta na hora (busca no Bling ou preenchimento manual) e editar item."""

from PyQt5.QtCore import Qt, QThread, pyqtSignal as Signal
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from etiquetas_app.api import ApiClient, ApiError
from etiquetas_app.config import AppConfig
from etiquetas_app.pplb import format_price, parse_copies
from etiquetas_app.preview import LabelPreviewWidget
from etiquetas_app.product_parser import normalize_product


class _SearchWorker(QThread):
    finished_results = Signal(bool, list, str)

    def __init__(self, api_client: ApiClient, termo: str, parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self.termo = termo

    def run(self) -> None:
        try:
            items = self.api_client.search_products(self.termo, limite=30)
            self.finished_results.emit(True, items, "")
        except ApiError as error:
            self.finished_results.emit(False, [], str(error))


class CreateLabelDialog(QDialog):
    """Modal para buscar produto no Bling ou preencher dados manualmente e gerar etiqueta."""

    def __init__(
        self,
        api_client: ApiClient,
        config: AppConfig | None = None,
        initial_product: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.api_client = api_client
        self.config = config or AppConfig()
        self._is_edit = initial_product is not None
        self._base_product = dict(initial_product or {})
        self._search_results: list[dict] = []
        self._search_worker: _SearchWorker | None = None

        self.setWindowTitle(
            "Editar etiqueta"
            if self._is_edit
            else "Nova etiqueta — Buscar no Bling ou preencher manualmente"
        )
        self.setMinimumSize(820, 600 if not self._is_edit else 460)
        self._build_ui()
        if initial_product:
            self.apply_product_to_form(initial_product)
        self._refresh_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        if not self._is_edit:
            root.addWidget(self._build_search_card())

        # Formulário + pré-visualização lado a lado
        content = QHBoxLayout()
        content.setSpacing(12)
        content.addWidget(self._build_form_card(), 3)
        content.addWidget(self._build_preview_card(), 2)
        root.addLayout(content, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.reject)
        footer.addWidget(self.cancel_btn)

        self.submit_btn = QPushButton("Salvar alterações" if self._is_edit else "Adicionar à fila")
        self.submit_btn.setProperty("btnRole", "primary")
        self.submit_btn.clicked.connect(self._on_submit)
        footer.addWidget(self.submit_btn)
        root.addLayout(footer)

    def _build_search_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        title = QLabel("1. Buscar produto no Bling (opcional)")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setPlaceholderText("Digite o nome, SKU ou código de barras para buscar no Bling...")
        self.search_edit.returnPressed.connect(self.run_search)
        bar.addWidget(self.search_edit, 1)

        self.search_btn = QPushButton("Buscar no Bling")
        self.search_btn.setProperty("btnRole", "primary")
        self.search_btn.clicked.connect(self.run_search)
        bar.addWidget(self.search_btn)
        layout.addLayout(bar)

        self.search_status_label = QLabel(
            "Selecione um resultado abaixo para puxar os dados automaticamente, ou preencha abaixo."
        )
        self.search_status_label.setObjectName("MutedLabel")
        layout.addWidget(self.search_status_label)

        self.results_table = QTableWidget(0, 6)
        self.results_table.setHorizontalHeaderLabels(["SKU", "Nome", "Marca", "Cor", "Tam", "Preço"])
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.results_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setShowGrid(False)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.verticalHeader().setDefaultSectionSize(30)
        self.results_table.setFixedHeight(150)

        header = self.results_table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        header.setSectionResizeMode(3, QHeaderView.Interactive)
        header.setSectionResizeMode(4, QHeaderView.Interactive)
        header.setSectionResizeMode(5, QHeaderView.Interactive)
        self.results_table.setColumnWidth(0, 105)
        self.results_table.setColumnWidth(2, 105)
        self.results_table.setColumnWidth(3, 85)
        self.results_table.setColumnWidth(4, 46)
        self.results_table.setColumnWidth(5, 102)

        self.results_table.itemSelectionChanged.connect(self._on_result_selected)
        self.results_table.cellDoubleClicked.connect(lambda _r, _c: self._on_result_selected())
        layout.addWidget(self.results_table)
        return card

    def _build_form_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        heading = "Dados da etiqueta" if self._is_edit else "2. Dados da etiqueta (edite ou complete o que faltar)"
        title = QLabel(heading)
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex.: CONJUNTO BODY FEMININO NINI & BAMBINI")
        self.name_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Nome *:", self.name_edit)

        self.sku_edit = QLineEdit()
        self.sku_edit.setPlaceholderText("Ex.: MEPASR74C")
        self.sku_edit.textChanged.connect(self._refresh_preview)
        self.barcode_edit = QLineEdit()
        self.barcode_edit.setPlaceholderText("Opcional (EAN)")
        row_codes = QHBoxLayout()
        row_codes.setSpacing(8)
        row_codes.addWidget(self.sku_edit, 1)
        row_codes.addWidget(QLabel("EAN:"))
        row_codes.addWidget(self.barcode_edit, 1)
        form.addRow("SKU:", row_codes)

        self.brand_edit = QLineEdit()
        self.brand_edit.setPlaceholderText("Ex.: Nini & Bambini")
        self.brand_edit.textChanged.connect(self._refresh_preview)
        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("Ex.: 05212")
        self.model_edit.textChanged.connect(self._refresh_preview)
        row_bm = QHBoxLayout()
        row_bm.setSpacing(8)
        row_bm.addWidget(self.brand_edit, 1)
        row_bm.addWidget(QLabel("Modelo:"))
        row_bm.addWidget(self.model_edit, 1)
        form.addRow("Marca:", row_bm)

        self.color_edit = QLineEdit()
        self.color_edit.setPlaceholderText("Ex.: Rosa Bege")
        self.color_edit.textChanged.connect(self._refresh_preview)
        self.size_edit = QLineEdit()
        self.size_edit.setPlaceholderText("Ex.: GG, M, P")
        self.size_edit.textChanged.connect(self._refresh_preview)
        row_cs = QHBoxLayout()
        row_cs.setSpacing(8)
        row_cs.addWidget(self.color_edit, 1)
        row_cs.addWidget(QLabel("Tam:"))
        row_cs.addWidget(self.size_edit, 1)
        form.addRow("Cor:", row_cs)

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.0, 99999.99)
        self.price_spin.setDecimals(2)
        self.price_spin.setPrefix("R$ ")
        self.price_spin.valueChanged.connect(self._refresh_preview)
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 9999)
        self.copies_spin.setValue(1)
        row_pc = QHBoxLayout()
        row_pc.setSpacing(8)
        row_pc.addWidget(self.price_spin, 1)
        row_pc.addWidget(QLabel("Cópias:"))
        row_pc.addWidget(self.copies_spin, 1)
        form.addRow("Preço:", row_pc)

        layout.addLayout(form)
        layout.addStretch(1)
        return card

    def _build_preview_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        title = QLabel("Pré-visualização Térmica")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.preview_widget = LabelPreviewWidget()
        self.preview_widget.setMinimumHeight(180)
        layout.addWidget(self.preview_widget)

        tip = QLabel(
            "A etiqueta será adicionada diretamente na fila local para impressão térmica (33×17 mm)."
        )
        tip.setObjectName("MutedLabel")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        layout.addStretch(1)
        return card

    def run_search(self) -> None:
        termo = self.search_edit.text().strip()
        if not termo:
            self.search_status_label.setText("Digite um nome, SKU ou código para buscar no Bling.")
            return
        self.search_btn.setEnabled(False)
        self.search_status_label.setStyleSheet("color: #475569;")
        self.search_status_label.setText(f"Buscando \"{termo}\" no Bling...")
        self._search_worker = _SearchWorker(self.api_client, termo, parent=self)
        self._search_worker.finished_results.connect(self._on_search_finished)
        self._search_worker.start()

    def _on_search_finished(self, ok: bool, items: list, error_msg: str) -> None:
        self.search_btn.setEnabled(True)
        if not ok:
            self.search_status_label.setStyleSheet("color: #b42318;")
            self.search_status_label.setText(f"Falha na busca: {error_msg} (preencha manualmente abaixo)")
            return
        self.set_search_results(items)

    def set_search_results(self, items: list[dict]) -> None:
        """Popula a tabela de resultados da busca (usado pelo worker e testes)."""
        self._search_results = [normalize_product(p) for p in items]
        self.results_table.blockSignals(True)
        self.results_table.setRowCount(len(self._search_results))
        for row_idx, p in enumerate(self._search_results):
            vals = (
                str(p.get("sku") or ""),
                str(p.get("name") or ""),
                str(p.get("brand") or ""),
                str(p.get("color") or ""),
                str(p.get("size") or ""),
                format_price(p.get("price")),
            )
            for col_idx, txt in enumerate(vals):
                cell = QTableWidgetItem(txt)
                if col_idx == 5:
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                elif col_idx == 4:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.results_table.setItem(row_idx, col_idx, cell)
        self.results_table.blockSignals(False)

        if not self._search_results:
            self.search_status_label.setStyleSheet("color: #b54708;")
            self.search_status_label.setText("Nenhum produto encontrado no Bling. Preencha os dados manualmente abaixo.")
        else:
            self.search_status_label.setStyleSheet("color: #0a7a4c;")
            self.search_status_label.setText(
                f"{len(self._search_results)} produto(s) encontrado(s). Clique em uma linha para preencher abaixo."
            )

    def _on_result_selected(self) -> None:
        row = self.results_table.currentRow()
        if 0 <= row < len(self._search_results):
            chosen = self._search_results[row]
            self._base_product = dict(chosen)
            self.apply_product_to_form(chosen)

    def apply_product_to_form(self, product: dict) -> None:
        norm = normalize_product(product)
        self.name_edit.setText(str(norm.get("name") or ""))
        self.sku_edit.setText(str(norm.get("sku") or ""))
        self.brand_edit.setText(str(norm.get("brand") or ""))
        self.model_edit.setText(str(norm.get("model") or ""))
        self.color_edit.setText(str(norm.get("color") or ""))
        self.size_edit.setText(str(norm.get("size") or ""))
        self.barcode_edit.setText(str(norm.get("barcode") or ""))
        try:
            self.price_spin.setValue(float(str(norm.get("price") or 0).replace(",", ".")))
        except (TypeError, ValueError):
            self.price_spin.setValue(0.0)
        self.copies_spin.setValue(parse_copies(norm))
        self._refresh_preview()

    def _build_draft_product(self) -> dict:
        product = dict(self._base_product)
        product["name"] = self.name_edit.text().strip()
        product["sku"] = self.sku_edit.text().strip()
        product["brand"] = self.brand_edit.text().strip()
        product["model"] = self.model_edit.text().strip()
        product["color"] = self.color_edit.text().strip()
        product["size"] = self.size_edit.text().strip()
        product["barcode"] = self.barcode_edit.text().strip()
        product["price"] = float(self.price_spin.value())
        product["copies"] = int(self.copies_spin.value())
        if not self._is_edit:
            product.setdefault("origem", "manual_programa")
        return product

    def _refresh_preview(self) -> None:
        draft = self._build_draft_product()
        has_content = any(draft.get(k) for k in ("name", "sku", "color", "size")) or draft.get("price", 0) > 0
        self.preview_widget.set_product(
            draft if has_content else None,
            self.config.offset_x_mm,
            self.config.offset_y_mm,
        )

    def _on_submit(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Dados obrigatórios", "Informe pelo menos o nome do produto.")
            self.name_edit.setFocus()
            return
        self.accept()

    def result_product(self) -> dict:
        return self._build_draft_product()
