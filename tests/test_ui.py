from __future__ import annotations

"""Testes GUI offscreen em PyQt5 para MainWindow e SettingsDialog."""

import os

import pytest
from PyQt5.QtWidgets import QApplication

from etiquetas_app.config import AppConfig
from etiquetas_app.create_label_dialog import CreateLabelDialog
from etiquetas_app.main_window import MainWindow
from etiquetas_app.settings_dialog import SettingsDialog
from etiquetas_app.styles import APP_STYLESHEET


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(APP_STYLESHEET)
    return app


class _StubApiClient:
    def __init__(self):
        self.confirmed_batches = []
        self.api_url = "https://stub.local"
        self.api_token = "tok"

    def update_credentials(self, api_url, api_token):
        self.api_url = api_url
        self.api_token = api_token

    def confirm_items(self, produtos, timeout=30):
        self.confirmed_batches.append([p.get("fila_id") for p in produtos])
        return {"ok": True}

    def fetch_queue(self, esperar=False, timeout=70):
        return []

    def fetch_stats(self, timeout=20):
        return {"pendentes": 0, "impressos_periodo": 0}


SAMPLE_ITEMS = [
    {
        "id": "1001",
        "fila_id": "1001|MEPASR74C|148.90",
        "sku": "MEPASR74C",
        "barcode": "7899260656668",
        "name": "CONJUNTO BODY E SHORT FEMININO PASSARINHO",
        "brand": "Nini & Bambini",
        "model": "Verão",
        "color": "Rosa",
        "size": "GG",
        "price": 148.90,
        "copies": 2,
        "quantity": 2,
    },
    {
        "id": "1002",
        "fila_id": "1002|ENCONUG02|94.90",
        "sku": "ENCONUG02",
        "barcode": "",
        "name": "CONJUNTO 05212 BEGE TRUFADO",
        "brand": "Casa do Bebê",
        "model": "",
        "color": "Bege",
        "size": "M",
        "price": 94.90,
        "copies": 1,
        "quantity": 1,
    },
    {
        "id": "1003",
        "fila_id": "1003||39.90",
        "sku": "",
        "barcode": "",
        "name": "MEIA ANTIDERRAPANTE INFANTIL",
        "brand": "",
        "model": "",
        "color": "Branco",
        "size": "P",
        "price": 39.90,
        "copies": 3,
        "quantity": 3,
    },
]


def _make_window(qapp):
    stub_api = _StubApiClient()
    win = MainWindow(config=AppConfig(), api_client=stub_api, start_watcher=False)
    win.set_queue_items(SAMPLE_ITEMS)
    return win, stub_api


def test_table_rendering_search_and_sort(qapp):
    win, _ = _make_window(qapp)
    assert win.table.rowCount() == 3
    assert "3 itens" in win.count_badge.text()
    assert "6 etiquetas" in win.count_badge.text()
    assert win.table.item(0, win.COL_BRAND).text() == "Nini & Bambini"
    assert win.table.item(0, win.COL_MODEL).text() == "Verão"
    assert win.table.item(0, win.COL_COLOR).text() == "Rosa"
    assert win.table.item(0, win.COL_SIZE).text() == "GG"

    # Busca filtra em tempo real
    win.search_input.setText("passarinho")
    assert win.table.rowCount() == 1
    assert win.table.item(0, win.COL_SKU).text() == "MEPASR74C"

    win.search_input.clear()
    assert win.table.rowCount() == 3

    # Ordenação por preço crescente e decrescente
    win._on_header_clicked(win.COL_PRICE)
    assert win.queue[0]["id"] == "1003"
    win._on_header_clicked(win.COL_PRICE)
    assert win.queue[0]["id"] == "1001"
    win.close()


def test_inline_copies_and_duplicate_safe_removal(qapp):
    win, stub_api = _make_window(qapp)

    # Seleciona linha 0 e atualiza cópias via stepper lateral
    win.table.selectRow(0)
    qapp.processEvents()
    win.detail_copies_spin.setValue(5)
    assert win.queue[0]["copies"] == 5
    assert win.table.item(0, win.COL_COPIES).text() == "5"

    # Duplica o item 0 -> passa a existir outro _uid com mesmo fila_id
    win.duplicate_selected_items()
    assert len(win.queue) == 4
    dup = win.queue[-1]
    assert dup["fila_id"] == win.queue[0]["fila_id"]
    assert dup["_uid"] != win.queue[0]["_uid"]

    # Remover SOMENTE a cópia duplicada NÃO deve confirmar o fila_id no servidor
    confirmed = win.confirm_and_remove_items([dup], remove_from_server=True)
    assert confirmed == []
    assert dup["fila_id"] not in win._dismissed_fila_ids
    assert len(win.queue) == 3

    # Agora remove o original: deve confirmar no servidor e bloquear reentrada no watcher
    orig = win.queue[0]
    confirmed_orig = win.confirm_and_remove_items([orig], remove_from_server=True)
    qapp.processEvents()
    for w in list(win._workers):
        w.wait(2000)
    qapp.processEvents()

    assert len(confirmed_orig) == 1
    assert orig["fila_id"] in win._dismissed_fila_ids
    assert [orig["fila_id"]] in stub_api.confirmed_batches

    # Se a API retornar o item removido no próximo poll, ele não volta para a fila
    added = win._merge_api_items([{"fila_id": orig["fila_id"], "sku": orig["sku"], "name": orig["name"]}])
    assert added == 0
    assert len(win.queue) == 2
    win.close()


def test_local_only_removal_and_post_print_cleanup(qapp):
    win, stub_api = _make_window(qapp)
    first = win.queue[0]
    second = win.queue[1]

    # Remoção apenas local (sem enviar confirm ao servidor)
    sent = win.confirm_and_remove_items([first], remove_from_server=False)
    assert sent == []
    assert stub_api.confirmed_batches == []
    assert len(win.queue) == 2

    # Limpeza após impressão parcial mantém itens não impressos
    win.apply_printed_cleanup([second["_uid"]])
    assert len(win.queue) == 1
    assert win.queue[0]["id"] == "1003"
    win.close()


def test_settings_dialog_roundtrip(qapp):
    cfg = AppConfig(offset_x_mm=1.0, offset_y_mm=-1.5, batch_size=21, auto_imprimir=True)
    dlg = SettingsDialog(cfg)
    assert dlg.offset_x_spin.value() == pytest.approx(1.0)
    assert dlg.offset_y_spin.value() == pytest.approx(-1.5)
    assert dlg.batch_size_spin.value() == 21
    assert dlg.auto_print_chk.isChecked() is True

    dlg.offset_x_spin.setValue(2.5)
    dlg.batch_size_spin.setValue(18)
    dlg._on_save()
    updated = dlg.result_config()
    assert updated.offset_x_mm == pytest.approx(2.5)
    assert updated.batch_size == 18
    dlg.close()


def test_create_label_dialog_search_autofill_and_manual_edit(qapp):
    stub_api = _StubApiClient()
    dlg = CreateLabelDialog(stub_api, AppConfig())
    dlg.set_search_results([{
        "id": 9901,
        "sku": "TST-001",
        "name": "CONJUNTO 05212 BEGE TRUFADO - TAMANHO M",
        "brand": "",
        "model": "",
        "color": "",
        "size": "",
        "price": 89.9,
    }])
    assert dlg.results_table.rowCount() == 1
    dlg.results_table.selectRow(0)
    qapp.processEvents()

    assert dlg.sku_edit.text() == "TST-001"
    assert dlg.model_edit.text() == "05212"
    assert dlg.color_edit.text() == "Bege Trufado"
    assert dlg.size_edit.text() == "M"

    # Completa marca manualmente quando faltou no Bling
    dlg.brand_edit.setText("Casa do Bebê")
    dlg.copies_spin.setValue(3)
    dlg._on_submit()
    created = dlg.result_product()
    assert created["brand"] == "Casa do Bebê"
    assert created["copies"] == 3
    assert created["price"] == pytest.approx(89.9)
    dlg.close()


def test_deleted_item_never_prints_and_detail_image_updates(qapp, monkeypatch):
    from PyQt5.QtGui import QImage, QPixmap
    from etiquetas_app import main_window as mw

    win, _ = _make_window(qapp)
    win.printer_combo.clear()
    win.printer_combo.addItem("BTP-L42")
    win.printer_combo.setCurrentText("BTP-L42")

    captured = []

    class _FakePrintWorker:
        progress = type("_Sig", (), {"connect": lambda *a, **k: None})()
        completed = type("_Sig", (), {"connect": lambda *a, **k: None})()

        def __init__(self, printer_name, products, config, api_client, used_codes, parent=None):
            captured.append([dict(p) for p in products])

        def start(self):
            pass

    monkeypatch.setattr(mw, "_PrintWorker", _FakePrintWorker)
    monkeypatch.setattr(mw, "_track_worker", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(win, "_track_worker", lambda *a, **k: None)

    removed_item = win.queue[0]
    win.confirm_and_remove_items([removed_item], remove_from_server=True)
    for w in list(win._workers):
        w.wait(2000)

    assert removed_item["fila_id"] in win._dismissed_fila_ids
    assert removed_item["fila_id"] in win.config.extra.get("dismissed_fila_ids", [])

    # Mesmo se a API retornar o item removido, ele não reentra
    assert win._merge_api_items([{"fila_id": removed_item["fila_id"], "sku": "X", "name": "Removido"}]) == 0

    # Imprimir fila inteira não inclui o item removido
    win.print_queue(only_selected=False)
    assert len(captured) == 1
    printed_ids = {p["id"] for p in captured[0]}
    assert removed_item["id"] not in printed_ids
    assert printed_ids == {"1002", "1003"}

    # Testa exibição de imagem em cache no painel de detalhes
    win._is_printing = False
    img = QImage(16, 16, QImage.Format_RGB32)
    img.fill(0xFF336699)
    url = "https://cdn.example.com/prod.jpg"
    win._image_cache[url] = QPixmap.fromImage(img)
    win.queue[0]["image_url"] = url
    win.table.selectRow(0)
    qapp.processEvents()
    assert win.detail_image_label.pixmap() is not None
    assert not win.detail_image_label.pixmap().isNull()

    # Produto sem imagem mostra placeholder textual
    win.queue[1]["image_url"] = ""
    win.table.selectRow(1)
    qapp.processEvents()
    assert win.detail_image_label.text() == "Sem imagem"
    win.close()
