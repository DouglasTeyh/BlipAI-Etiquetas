"""Pré-visualização fiel da etiqueta térmica PPLB 33 x 17 mm via QPainter."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from etiquetas_app.pplb import (
    format_attributes,
    format_price_pplb,
    format_product_lines,
    format_thermal_sku,
)


class LabelPreviewWidget(QWidget):
    """Desenha uma prévia proporcional da etiqueta térmica 33x17mm."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._product: dict | None = None
        self._offset_x_mm: float = 0.0
        self._offset_y_mm: float = 0.0
        self.setMinimumHeight(180)

    def set_product(self, product: dict | None, offset_x_mm: float = 0.0, offset_y_mm: float = 0.0) -> None:
        self._product = dict(product) if product else None
        self._offset_x_mm = float(offset_x_mm or 0.0)
        self._offset_y_mm = float(offset_y_mm or 0.0)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        outer = self.rect().adjusted(4, 4, -4, -4)
        painter.setPen(QPen(QColor("#e2e6ec"), 1))
        painter.setBrush(QColor("#f8fafc"))
        painter.drawRoundedRect(outer, 10, 10)

        if not self._product:
            painter.setPen(QColor("#94a3b8"))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(
                outer,
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Selecione uma etiqueta na fila\npara visualizar a prévia térmica",
            )
            return

        # Área da etiqueta proporcional (264 x 136 dots = 33 x 17 mm @ 8 dots/mm)
        avail_w = max(120, outer.width() - 28)
        avail_h = max(80, outer.height() - 42)
        scale = min(avail_w / 264.0, avail_h / 136.0)
        sticker_w = 264.0 * scale
        sticker_h = 136.0 * scale
        ox = outer.left() + (outer.width() - sticker_w) / 2.0
        oy = outer.top() + (avail_h - sticker_h) / 2.0 + 10.0

        # Sombra suave e fundo branco da etiqueta
        shadow_rect = QRectF(ox + 2, oy + 3, sticker_w, sticker_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e2e8f0"))
        painter.drawRoundedRect(shadow_rect, 6, 6)

        sticker_rect = QRectF(ox, oy, sticker_w, sticker_h)
        painter.setPen(QPen(QColor("#0f9d63"), 1.5))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(sticker_rect, 6, 6)

        # Conteúdo fiel ao build_row_data_pplb
        name = self._product.get("name", "")
        color = self._product.get("color", "")
        size = self._product.get("size", "")
        price = str(self._product.get("price", "")).strip()
        sku = str(self._product.get("sku", "")).strip()

        line_one, line_two = format_product_lines(name)
        attributes = format_attributes(color, size)
        price_text = format_price_pplb(price)
        sku_text = format_thermal_sku(sku)

        left_x = ox + 37.0 * scale
        max_text_w = sticker_w - 46.0 * scale

        def pt(dots: float) -> float:
            return max(6.0, dots * scale)

        painter.setPen(QColor("#0f172a"))

        f_name = QFont("Segoe UI", 8, QFont.Weight.Bold)
        f_name.setPixelSize(int(round(pt(11.5))))
        painter.setFont(f_name)
        painter.drawText(
            QRectF(left_x, oy + 14.0 * scale, max_text_w, 16.0 * scale),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            line_one,
        )

        if line_two:
            f_sub = QFont("Segoe UI", 8)
            f_sub.setPixelSize(int(round(pt(10.5))))
            painter.setFont(f_sub)
            painter.drawText(
                QRectF(left_x, oy + 30.0 * scale, max_text_w, 15.0 * scale),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                line_two,
            )

        if attributes:
            f_attr = QFont("Segoe UI", 8)
            f_attr.setPixelSize(int(round(pt(10.0))))
            painter.setFont(f_attr)
            painter.setPen(QColor("#334155"))
            painter.drawText(
                QRectF(left_x, oy + 46.0 * scale, max_text_w, 15.0 * scale),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                attributes,
            )

        painter.setPen(QColor("#0f172a"))
        f_price = QFont("Segoe UI", 10, QFont.Weight.Bold)
        f_price.setPixelSize(int(round(pt(15.5))))
        painter.setFont(f_price)
        painter.drawText(
            QRectF(left_x, oy + 62.0 * scale, max_text_w, 22.0 * scale),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            price_text,
        )

        # Barras estilo CODE 128 determinísticas a partir do SKU
        bar_y = oy + 88.0 * scale
        bar_h = 22.0 * scale
        pattern = self._barcode_bars(sku_text)
        x_cursor = left_x
        unit = max(1.0, 1.3 * scale)
        max_bar_x = ox + sticker_w - 16.0 * scale
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#0f172a"))
        for idx, width_units in enumerate(pattern):
            w = width_units * unit
            if x_cursor + w > max_bar_x:
                break
            if idx % 2 == 0:
                painter.drawRect(QRectF(x_cursor, bar_y, w, bar_h))
            x_cursor += w

        f_sku = QFont("Consolas", 8, QFont.Weight.Bold)
        f_sku.setPixelSize(int(round(pt(10.5))))
        painter.setFont(f_sku)
        painter.setPen(QColor("#0f172a"))
        painter.drawText(
            QRectF(left_x, bar_y + bar_h + 2.0 * scale, max_text_w, 14.0 * scale),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            sku_text,
        )

        # Legenda abaixo da etiqueta
        caption = "33 × 17 mm · PPLB"
        if self._offset_x_mm or self._offset_y_mm:
            caption += f" · Offset ({self._offset_x_mm:+.1f}, {self._offset_y_mm:+.1f} mm)"
        f_cap = QFont("Segoe UI", 8)
        f_cap.setPixelSize(11)
        painter.setFont(f_cap)
        painter.setPen(QColor("#64748b"))
        painter.drawText(
            QRectF(outer.left(), oy + sticker_h + 6, outer.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            caption,
        )

    @staticmethod
    def _barcode_bars(sku_text: str) -> list[int]:
        """Gera sequência determinística de larguras barra/espaço para prévia visual."""
        bars = [2, 1, 1, 2, 1, 4]  # start guard
        for ch in sku_text:
            code = ord(ch)
            bars.extend([
                1 + (code % 3),
                1 + ((code >> 2) % 2),
                1 + ((code >> 3) % 3),
                1 + ((code >> 5) % 2),
            ])
        bars.extend([2, 3, 3, 1, 1, 2])  # stop guard
        return bars
