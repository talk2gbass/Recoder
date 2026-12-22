"""A small modal progress view for longer local dataset operations."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)


class ActivitySpinner(QWidget):
    """A lightweight animated spinner that stays active between progress updates."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 26)
        self._step = 0
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._advance)
        self._timer.start()

    def _advance(self) -> None:
        self._step = (self._step + 1) % 12
        self.update()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        for index in range(12):
            age = (index - self._step) % 12
            alpha = 40 + int(190 * (12 - age) / 12)
            angle = math.tau * index / 12 - math.pi / 2
            point = QPointF(
                center.x() + math.cos(angle) * 9,
                center.y() + math.sin(angle) * 9,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(71, 157, 232, alpha))
            painter.drawEllipse(point, 2.1, 2.1)


class ProcessingDialog(QDialog):
    """Show a moving activity spinner and measured task progress."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Processing")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setFixedWidth(390)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        self.heading = QLabel(title)
        self.heading.setStyleSheet("font-size: 15px; font-weight: 700; color: #18324f;")
        layout.addWidget(self.heading)

        status_row = QHBoxLayout()
        status_row.setSpacing(9)
        self.spinner = ActivitySpinner(self)
        status_row.addWidget(self.spinner)
        self.status = QLabel("Preparing…")
        self.status.setStyleSheet("color: #52677f; font-size: 12px;")
        status_row.addWidget(self.status, 1)
        self.percent = QLabel("0%")
        self.percent.setMinimumWidth(40)
        self.percent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.percent.setStyleSheet("color: #245f9f; font-size: 12px; font-weight: 700;")
        status_row.addWidget(self.percent)
        layout.addLayout(status_row)

        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        self.progress.setStyleSheet(
            "QProgressBar { background: #e5edf5; border: none; border-radius: 3px; }"
            "QProgressBar::chunk { background: #347fca; border-radius: 3px; }"
        )
        layout.addWidget(self.progress)

    def set_progress(self, percent: int, status: str) -> None:
        safe_percent = max(0, min(100, percent))
        self.progress.setValue(safe_percent)
        self.percent.setText(f"{safe_percent}%")
        self.status.setText(status)


class ProcessingWorker(QThread):
    """Run a local operation away from the UI thread and forward its progress."""

    progress_changed = Signal(int, str)
    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(
        self,
        operation: Callable[[Callable[[int, str], None]], object],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._operation = operation

    def run(self) -> None:
        try:
            result = self._operation(self.progress_changed.emit)
        except Exception as error:
            self.failed.emit(error)
        else:
            self.succeeded.emit(result)

