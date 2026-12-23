"""Efficient column-selection widget for wide datasets."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QRegularExpression, QSortFilterProxyModel, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class RowToggleListView(QListView):
    """Toggle a checkable row from any left-click within that row."""

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        index = self.indexAt(event.position().toPoint())
        was_checked = None
        if event.button() == Qt.MouseButton.LeftButton and index.isValid():
            was_checked = (
                self.model().data(index, Qt.ItemDataRole.CheckStateRole)
                == Qt.CheckState.Checked
            )

        super().mouseReleaseEvent(event)

        if was_checked is None:
            return
        current_checked = (
            self.model().data(index, Qt.ItemDataRole.CheckStateRole)
            == Qt.CheckState.Checked
        )
        if current_checked == was_checked:
            next_state = (
                Qt.CheckState.Unchecked
                if was_checked
                else Qt.CheckState.Checked
            )
            self.model().setData(index, next_state, Qt.ItemDataRole.CheckStateRole)


class ColumnSelector(QWidget):
    """Searchable checkbox list that avoids computing column values prematurely."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = QStandardItemModel(self)
        self._model.itemChanged.connect(lambda _item: self._update_selection_summary())
        self._proxy_model = QSortFilterProxyModel(self)
        self._proxy_model.setSourceModel(self._model)
        self._proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy_model.setFilterKeyColumn(0)

        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        section_label = QLabel("Available columns")
        section_label.setObjectName("sectionLabel")

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(6)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("columnSearch")
        self.search_input.setFixedHeight(34)
        self.search_input.setPlaceholderText("Search columns…")
        self.search_input.textChanged.connect(self._filter_columns)

        select_all_button = QPushButton("Select All")
        select_all_button.setObjectName("compactColumnAction")
        select_all_button.setFixedHeight(34)
        select_all_button.clicked.connect(self.select_all)
        deselect_all_button = QPushButton("Deselect All")
        deselect_all_button.setObjectName("compactColumnAction")
        deselect_all_button.setFixedHeight(34)
        deselect_all_button.clicked.connect(self.deselect_all)

        controls.addWidget(self.search_input, 1)
        controls.addWidget(select_all_button)
        controls.addWidget(deselect_all_button)

        self.column_list = RowToggleListView()
        self.column_list.setObjectName("columnList")
        self.column_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.column_list.setModel(self._proxy_model)
        self.column_list.setUniformItemSizes(True)
        self.column_list.setAlternatingRowColors(True)
        self.column_list.setMinimumHeight(260)

        self.selection_summary = QLabel("0 of 0 columns selected")
        self.selection_summary.setObjectName("selectionSummary")

        layout.addWidget(section_label)
        layout.addLayout(controls)
        layout.addWidget(self.column_list, 1)
        layout.addWidget(self.selection_summary)

    def set_columns(self, columns: Sequence[object]) -> None:
        """Replace the available columns, retaining no prior selection."""
        self.search_input.clear()
        self._model.clear()
        for column in columns:
            item = QStandardItem(str(column))
            item.setEditable(False)
            item.setCheckable(True)
            item.setCheckState(Qt.CheckState.Unchecked)
            self._model.appendRow(item)
        self._update_selection_summary()

    def selected_columns(self) -> list[str]:
        """Return selected columns in their original dataset order."""
        return [
            self._model.item(row).text()
            for row in range(self._model.rowCount())
            if self._model.item(row).checkState() == Qt.CheckState.Checked
        ]

    def select_all(self) -> None:
        """Select every column, including those currently filtered out."""
        self._set_all_check_states(Qt.CheckState.Checked)

    def deselect_all(self) -> None:
        """Clear every selected column, including those currently filtered out."""
        self._set_all_check_states(Qt.CheckState.Unchecked)

    def _set_all_check_states(self, state: Qt.CheckState) -> None:
        self._model.blockSignals(True)
        for row in range(self._model.rowCount()):
            self._model.item(row).setCheckState(state)
        self._model.blockSignals(False)
        self._update_selection_summary()

    def _filter_columns(self, text: str) -> None:
        escaped_text = QRegularExpression.escape(text)
        self._proxy_model.setFilterRegularExpression(
            QRegularExpression(escaped_text, QRegularExpression.PatternOption.CaseInsensitiveOption)
        )

    def _update_selection_summary(self) -> None:
        selected_count = len(self.selected_columns())
        self.selection_summary.setText(
            f"{selected_count:,} of {self._model.rowCount():,} columns selected"
        )

