"""Animated neon identity ring with a softly moving data web."""

from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget


class DataFlowIllustration(QWidget):
    """Paint a glowing name ring over a slowly twisting network of data nodes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 220)
        self.setObjectName("dataFlowIllustration")
        self._phase = 0.0
        self._animation_requested = False
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._advance_animation)

    def set_animation_enabled(self, enabled: bool) -> None:
        """Run only while the welcome view and application are active."""
        self._animation_requested = enabled
        self._sync_timer()

    def showEvent(self, event: QEvent) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event: QEvent) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        should_run = (
            self._animation_requested
            and self.isVisible()
            and self.window().isActiveWindow()
        )
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def _advance_animation(self) -> None:
        if not self._animation_requested or not self.isVisible() or not self.window().isActiveWindow():
            self._timer.stop()
            return
        # Keep time unwrapped: the layered wave components should not all snap
        # back to the same phase together after one short loop.
        self._phase += 0.05
        self.update()

    @staticmethod
    def _mesh_point(column: int, row: int, phase: float) -> QPointF:
        u = column / 8
        v = row / 6
        # Several incommensurate, low-frequency swells make the mesh wander
        # like a current. Their changing mix gently bends the web into
        # different silhouettes instead of repeating one obvious orbit.
        tide = math.sin(phase * 0.19 + 0.8)
        cross_current = math.sin(phase * 0.13 - 1.1)
        swell = math.sin(phase * 0.23 + u * 3.9 - v * 2.2 + 0.4)
        eddy = math.sin(phase * 0.31 - u * 2.7 - v * 3.4 + 1.7)
        diagonal = math.sin(phase * 0.17 + u * 2.0 + v * 2.8 - 0.6)

        x = (
            34 + u * 292
            + (4.0 + 2.0 * tide) * swell
            + (2.0 + 1.5 * cross_current) * eddy
        )
        y = (
            34 + v * 212
            + (10.0 + 5.0 * tide) * swell
            + (5.0 + 2.5 * cross_current) * eddy
            + 3.5 * diagonal
        )
        return QPointF(x, y)

    def _draw_data_web(self, painter: QPainter) -> None:
        for row in range(7):
            for column in range(8):
                point = self._mesh_point(column, row, self._phase)
                pulse = (math.sin(self._phase + row * 0.7 + column * 0.45) + 1) / 2

                if column < 8:
                    next_point = self._mesh_point(column + 1, row, self._phase)
                    alpha = 10 + int(11 * pulse)
                    painter.setPen(QPen(QColor(67, 135, 196, alpha), 1.0))
                    painter.drawLine(point, next_point)
                if row < 6:
                    next_point = self._mesh_point(column, row + 1, self._phase)
                    alpha = 9 + int(10 * pulse)
                    painter.setPen(QPen(QColor(67, 135, 196, alpha), 1.0))
                    painter.drawLine(point, next_point)

                if (row + column) % 3 == 0:
                    node_radius = 1.2 + pulse * 0.8
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(75, 159, 205, 35 + int(22 * pulse)))
                    painter.drawEllipse(point, node_radius, node_radius)

    @staticmethod
    def _ring_radius(angle: float, phase: float, base_radius: float = 82.0) -> float:
        """Give the identity ring a slow, tide-like shape without sharp corners."""
        swell = math.sin(angle * 2.0 + phase * 0.23 + 0.4)
        cross_current = math.sin(angle * 3.0 - phase * 0.17 + 1.2)
        broad_tide = math.sin(angle + phase * 0.11 - 0.7)
        return base_radius + 3.0 * swell + 1.8 * cross_current + 1.2 * broad_tide

    @classmethod
    def _ring_path(cls, center: QPointF, phase: float, base_radius: float = 82.0) -> QPainterPath:
        path = QPainterPath()
        sample_count = 120
        for index in range(sample_count + 1):
            angle = math.tau * index / sample_count
            radius = cls._ring_radius(angle, phase, base_radius)
            point = QPointF(
                center.x() + math.cos(angle) * radius,
                center.y() + math.sin(angle) * radius,
            )
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()
        return path

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        design_width, design_height = 360.0, 280.0
        available_width = max(1.0, self.width() - 28.0)
        available_height = max(1.0, self.height() - 24.0)
        scale = min(available_width / design_width, available_height / design_height)
        painter.translate(
            (self.width() - design_width * scale) / 2,
            (self.height() - design_height * scale) / 2,
        )
        painter.scale(scale, scale)
        painter.translate(16, 8)

        self._draw_data_web(painter)

        center = QPointF(180, 140)
        radius = 82.0
        breathe = (math.sin(self._phase * 1.4) + 1.0) / 2.0
        ring_path = self._ring_path(center, self._phase, radius)

        atmosphere = QRadialGradient(center, 126)
        atmosphere.setColorAt(0.0, QColor(79, 161, 225, 22 + int(10 * breathe)))
        atmosphere.setColorAt(0.72, QColor(73, 176, 211, 8))
        atmosphere.setColorAt(1.0, QColor(73, 176, 211, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(atmosphere)
        painter.drawEllipse(center, 126, 126)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in ((24.0, 7), (15.0, 15 + int(8 * breathe)), (8.0, 31 + int(12 * breathe))):
            glow_pen = QPen(QColor(62, 157, 231, alpha), width)
            painter.setPen(glow_pen)
            painter.drawPath(ring_path)

        ring_gradient = QConicalGradient(center, math.degrees(self._phase * 0.16))
        ring_gradient.setColorAt(0.00, QColor("#59baff"))
        ring_gradient.setColorAt(0.28, QColor("#61e4dc"))
        ring_gradient.setColorAt(0.58, QColor("#78aaff"))
        ring_gradient.setColorAt(0.82, QColor("#b09aff"))
        ring_gradient.setColorAt(1.00, QColor("#59baff"))
        painter.setPen(QPen(ring_gradient, 4.2))
        painter.drawPath(ring_path)
        painter.setPen(QPen(QColor(114, 205, 231, 95), 1.0))
        painter.drawPath(self._ring_path(center, self._phase + 0.5, radius - 6.5))

        # The signature floats with the same current as the ring. Keep the
        # movement small and transform the whole text block as one unit.
        text_sway = math.sin(self._phase * 0.23 + 0.4)
        text_drift = math.sin(self._phase * 0.17 - 1.1)
        painter.save()
        painter.translate(180 + 1.4 * text_drift, 140 + 1.7 * text_sway)
        painter.rotate(1.7 * text_sway + 0.6 * text_drift)
        painter.scale(1.0 + 0.008 * text_sway, 1.0 - 0.006 * text_sway)
        painter.translate(-180, -140)

        painter.setPen(QColor("#8292a8"))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(96, 115, 168, 15),
            Qt.AlignmentFlag.AlignCenter,
            "© 2026",
        )
        signature_font = QFont("Segoe Script", 15, QFont.Weight.DemiBold)
        signature_font.setItalic(True)
        painter.setFont(signature_font)
        painter.setPen(QColor("#9a66d2"))
        painter.drawText(
            QRectF(92, 130, 176, 26),
            Qt.AlignmentFlag.AlignCenter,
            "Godwin J.",
        )
        painter.setPen(QColor("#a0a9ba"))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Medium))
        painter.drawText(
            QRectF(94, 158, 172, 14),
            Qt.AlignmentFlag.AlignCenter,
            "All rights reserved.",
        )
        painter.restore()

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(3):
            angle = (
                self._phase * (0.33 + index * 0.025)
                + index * math.tau / 3
                - math.pi / 2
                + 0.12 * math.sin(self._phase * 0.19 + index * 1.7)
            )
            dot_radius = self._ring_radius(angle, self._phase, radius)
            point = QPointF(
                center.x() + math.cos(angle) * dot_radius,
                center.y() + math.sin(angle) * dot_radius,
            )
            dot_glow = QRadialGradient(point, 12.0)
            dot_glow.setColorAt(0.0, QColor(104, 224, 229, 105))
            dot_glow.setColorAt(1.0, QColor(104, 224, 229, 0))
            painter.setBrush(dot_glow)
            painter.drawEllipse(point, 12.0, 12.0)
            painter.setBrush(QColor("#ffffff"))
            painter.setPen(QPen(QColor("#55cbd3"), 2.0))
            painter.drawEllipse(point, 4.2, 4.2)
            painter.setPen(Qt.PenStyle.NoPen)

