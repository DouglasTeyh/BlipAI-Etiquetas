from __future__ import annotations

"""Estilos visuais (QSS) modernos em tema claro para o BlipAI Etiquetas."""

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #f5f7f9;
    color: #0f172a;
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}

QWidget {
    color: #0f172a;
}

QFrame#HeaderBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e6ec;
}

QFrame#FooterBar {
    background-color: #ffffff;
    border-top: 1px solid #e2e6ec;
}

QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #e2e6ec;
    border-radius: 10px;
}

QLabel#AppTitle {
    font-size: 17px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#MutedLabel {
    color: #64748b;
    font-size: 12px;
}

QLabel#CountBadge {
    background-color: #e7f6ef;
    color: #0a7a4c;
    border: 1px solid #b7e4cf;
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#TotalSummary {
    font-size: 13px;
    font-weight: 600;
    color: #334155;
}

QPushButton {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton:pressed {
    background-color: #f1f5f9;
}

QPushButton:disabled {
    background-color: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}

QPushButton[btnRole="primary"] {
    background-color: #0f9d63;
    color: #ffffff;
    border: 1px solid #0d8a57;
    font-weight: 700;
    padding: 7px 16px;
}

QPushButton[btnRole="primary"]:hover {
    background-color: #0a7a4c;
    border-color: #096941;
}

QPushButton[btnRole="primary"]:pressed {
    background-color: #08633e;
}

QPushButton[btnRole="primary"]:disabled {
    background-color: #9fd8be;
    border-color: #9fd8be;
    color: #ffffff;
}

QPushButton[btnRole="danger"] {
    background-color: #fef3f2;
    color: #b42318;
    border: 1px solid #fecdca;
}

QPushButton[btnRole="danger"]:hover {
    background-color: #fee4e2;
    border-color: #fda29b;
}

QPushButton[btnRole="danger"]:disabled {
    background-color: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}

QPushButton[btnRole="danger-ghost"] {
    background-color: transparent;
    color: #b42318;
    border: 1px solid #e2e8f0;
}

QPushButton[btnRole="danger-ghost"]:hover {
    background-color: #fef3f2;
    border-color: #fecdca;
}

QPushButton[btnRole="danger-ghost"]:disabled {
    color: #94a3b8;
    border-color: #e2e8f0;
    background-color: transparent;
}

QPushButton[btnRole="row-remove"] {
    background-color: transparent;
    color: #b42318;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 2px 6px;
    min-height: 18px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton[btnRole="row-remove"]:hover {
    background-color: #fee4e2;
    border-color: #fda29b;
}

QPushButton[btnRole="stepper"] {
    padding: 0px;
    min-height: 0px;
    font-size: 15px;
    font-weight: 700;
}

QPushButton#ApiStatusPill {
    border-radius: 14px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#ApiStatusPill[state="ok"] {
    background-color: #e7f6ef;
    color: #0a7a4c;
    border: 1px solid #b7e4cf;
}

QPushButton#ApiStatusPill[state="warn"] {
    background-color: #fffaeb;
    color: #b54708;
    border: 1px solid #fedf89;
}

QPushButton#ApiStatusPill[state="err"] {
    background-color: #fef3f2;
    color: #b42318;
    border: 1px solid #fecdca;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 5px 10px;
    min-height: 22px;
    font-size: 13px;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #0f9d63;
}

QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #e2e6ec;
    border-radius: 8px;
    gridline-color: #eef2f6;
    selection-background-color: #e7f6ef;
    selection-color: #0f172a;
    outline: 0;
}

QTableWidget::item {
    padding: 4px 5px;
    border-bottom: 1px solid #f1f5f9;
}

QTableWidget::item:selected {
    background-color: #e7f6ef;
    color: #0f172a;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #334155;
    font-weight: 700;
    font-size: 12px;
    padding: 7px 8px;
    border: none;
    border-right: 1px solid #e2e6ec;
    border-bottom: 1px solid #cbd5e1;
}

QHeaderView::section:hover {
    background-color: #e2e8f0;
}

QSplitter::handle {
    background-color: #e2e6ec;
    width: 2px;
    margin: 6px 2px;
}

QTabWidget::pane {
    border: 1px solid #e2e6ec;
    border-radius: 8px;
    background-color: #ffffff;
    padding: 10px;
}

QTabBar::tab {
    background-color: #eef2f6;
    color: #475569;
    border: 1px solid #e2e6ec;
    border-bottom: none;
    padding: 8px 20px;
    margin-right: 4px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #0a7a4c;
    border-top: 2px solid #0f9d63;
}

QPlainTextEdit {
    background-color: #0f172a;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 7px;
    font-family: "Consolas", "Menlo", monospace;
    font-size: 11px;
    padding: 8px;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QStatusBar {
    background-color: #eef1f5;
    border-top: 1px solid #e2e6ec;
    color: #475569;
    font-size: 12px;
}
"""
