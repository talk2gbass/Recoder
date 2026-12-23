"""Viewer for locally inspected values and frequencies."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.data.value_inspector import ValueFrequency
from app.utils.value_export import to_json, to_markdown


class ValueViewer(QWidget):
    """Display selected columns one at a time, with filtering and sorting."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values_by_column: Mapping[str, Sequence[ValueFrequency]] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.back_button = QPushButton("Back to Column Selection")
        self.create_mappings_button = QPushButton("Create Mappings")
        self.copy_export_button = QPushButton("Copy Column Names")
        self.save_export_button = QPushButton("Export Column Names")

        controls = QHBoxLayout()
        self.sort_picker = QComboBox()
        self.sort_picker.addItem("Alphabetical", "alphabetical")
        self.sort_picker.addItem("Frequency", "frequency")
        self.sort_picker.currentIndexChanged.connect(self._refresh_table)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter values…")
        self.search_input.textChanged.connect(self._refresh_table)
        controls.addWidget(QLabel("Sort:"))
        controls.addWidget(self.sort_picker)
        controls.addWidget(self.search_input, 1)

        self.column_list = QListWidget()
        self.column_list.setMinimumWidth(180)
        self.column_list.currentTextChanged.connect(self._refresh_table)
        column_panel = QWidget()
        column_layout = QVBoxLayout(column_panel)
        column_layout.setContentsMargins(0, 0, 0, 0)
        column_layout.setSpacing(6)
        column_label = QLabel("Selected columns")
        column_label.setObjectName("sectionLabel")
        column_layout.addWidget(column_label)
        column_layout.addWidget(self.column_list, 1)

        self.value_table = QTableWidget(0, 2)
        self.value_table.setHorizontalHeaderLabels(["Original value", "Frequency"])
        self.value_table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.value_table.horizontalHeaderItem(1).setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.value_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.value_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.value_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.value_table.setAlternatingRowColors(True)
        self.value_table.verticalHeader().setVisible(False)
        self.value_table.horizontalHeader().setStretchLastSection(True)
        self.value_table.setColumnWidth(0, 420)

        self.summary = QLabel()
        self.summary.setObjectName("selectionSummary")

        navigation = QHBoxLayout()
        navigation.addStretch()
        navigation.addWidget(self.copy_export_button)
        navigation.addWidget(self.save_export_button)
        layout.addLayout(navigation)
        table_panel = QWidget()
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(5)
        table_layout.addLayout(controls)
        table_layout.addWidget(self.value_table, 1)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(column_panel)
        splitter.addWidget(table_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 700])

        layout.addWidget(splitter, 1)
        layout.addWidget(self.summary)

        self.copy_export_button.clicked.connect(self._copy_export)
        self.save_export_button.clicked.connect(self._save_export)

    def set_values(self, values_by_column: Mapping[str, Sequence[ValueFrequency]]) -> None:
        """Set the locally derived values to display."""
        self._values_by_column = values_by_column
        self.search_input.clear()
        self.column_list.blockSignals(True)
        self.column_list.clear()
        self.column_list.addItems(values_by_column.keys())
        self.column_list.setCurrentRow(0)
        self.column_list.blockSignals(False)
        self._refresh_table()

    def _refresh_table(self) -> None:
        column = self.column_list.currentItem().text() if self.column_list.currentItem() else ""
        values = list(self._values_by_column.get(column, []))
        if self.sort_picker.currentData() == "frequency":
            values.sort(key=lambda item: (-item.count, item.display_value.casefold()))
        else:
            values.sort(key=lambda item: item.display_value.casefold())

        filter_text = self.search_input.text().casefold()
        if filter_text:
            values = [item for item in values if filter_text in item.display_value.casefold()]

        self.value_table.setRowCount(len(values))
        for row, item in enumerate(values):
            value_cell = QTableWidgetItem(item.display_value)
            value_cell.setData(Qt.ItemDataRole.UserRole, item.value)
            count_cell = QTableWidgetItem(f"{item.count:,}")
            count_cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.value_table.setItem(row, 0, value_cell)
            self.value_table.setItem(row, 1, count_cell)

        self.summary.setText(
            f"Showing all {len(values):,} matching distinct value(s) in {column or 'the selected column'}"
        )

    def _copy_export(self) -> None:
        """Copy a JSON or Markdown column export, with optional category detail."""
        from PySide6.QtWidgets import QApplication

        choice = self._choose_export_options("Copy Column Names")
        if choice is None:
            return
        include_values, export_format = choice
        content = self._format_export(include_values, export_format)
        QApplication.clipboard().setText(content)
        detail = "with unique values and frequencies" if include_values else "only"
        self.summary.setText(f"Copied column names {detail} as {export_format}.")

    def _save_export(self) -> None:
        """Save a JSON or Markdown column export without dataset rows."""
        choice = self._choose_export_options("Export Column Names")
        if choice is None:
            return
        include_values, export_format = choice
        suffix = ".json" if export_format == "JSON" else ".md"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Column Names",
            f"selected_columns{suffix}",
            "JSON files (*.json)" if export_format == "JSON" else "Markdown files (*.md)",
        )
        if not path:
            return
        if not path.lower().endswith(suffix):
            path += suffix
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as export_file:
                export_file.write(self._format_export(include_values, export_format))
        except OSError:
            self.summary.setText("Unable to save the column export to that location.")
            return
        detail = "with unique values and frequencies" if include_values else "only"
        self.summary.setText(f"Saved column names {detail} as {export_format}.")

    def _choose_export_options(self, action: str) -> tuple[bool, str] | None:
        prompt = QMessageBox(self)
        prompt.setWindowTitle(action)
        prompt.setText("Include unique values and their frequencies?")
        prompt.setInformativeText(
            "Yes: export column names, unique values, and frequencies.\n"
            "No: export column names only."
        )
        prompt.setStandardButtons(
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel
        )
        prompt.setDefaultButton(QMessageBox.StandardButton.Yes)
        prompt.setStyleSheet(self._dialog_style())
        include_values = prompt.exec()
        if include_values == QMessageBox.StandardButton.Cancel:
            return None

        format_dialog = QInputDialog(self)
        format_dialog.setWindowTitle(action)
        format_dialog.setLabelText("Choose export format:")
        format_dialog.setComboBoxItems(["JSON", "Markdown"])
        format_dialog.setStyleSheet(self._dialog_style())
        if not format_dialog.exec():
            return None
        return include_values == QMessageBox.StandardButton.Yes, format_dialog.textValue()

    def _format_export(self, include_values: bool, export_format: str) -> str:
        if export_format == "JSON":
            return to_json(self._values_by_column, include_values=include_values)
        return to_markdown(self._values_by_column, include_values=include_values)

    @staticmethod
    def _dialog_style() -> str:
        return """
            QMessageBox, QInputDialog { background: #ffffff; color: #172033; }
            QMessageBox QLabel, QInputDialog QLabel { color: #172033; font-size: 14px; }
            QMessageBox QPushButton, QInputDialog QPushButton {
                background: #1f5fa7; color: #ffffff; border: none; border-radius: 5px;
                min-width: 78px; padding: 7px 12px;
            }
            QInputDialog QComboBox {
                background: #ffffff; color: #172033; border: 1px solid #aebdce;
                border-radius: 5px; padding: 5px;
            }
            QInputDialog QComboBox QAbstractItemView {
                background: #ffffff; color: #172033; border: 1px solid #aebdce;
                selection-background-color: #1f5fa7; selection-color: #ffffff;
            }
        """

