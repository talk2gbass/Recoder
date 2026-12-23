"""Read-only confirmation view for explicit mapping rules."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.mapping.exporters import mapping_to_json, mapping_to_markdown
from app.mapping.models import MappingEntry


class MappingPreview(QWidget):
    """Show rules exactly as they will be applied, without modifying data."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.back_button = QPushButton("Back to Mappings")
        self.apply_button = QPushButton("Save Processed Dataset")
        self.copy_button = QPushButton("Copy Mappings")
        self.export_button = QPushButton("Export Mapping")
        self._mappings: Mapping[str, Sequence[MappingEntry]] = {}
        self._comments: Mapping[str, str | None] = {}
        self._source_file = ""
        self.summary = QLabel("No mappings to preview.")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Column", "Original value", "New value"])
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)

        navigation = QHBoxLayout()
        navigation.addStretch()
        navigation.addWidget(self.copy_button)
        navigation.addWidget(self.export_button)
        layout.addLayout(navigation)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, 1)

        self.copy_button.clicked.connect(self._copy_mapping)
        self.export_button.clicked.connect(self._export_mapping)

    def set_mappings(
        self,
        mappings: Mapping[str, Sequence[MappingEntry]],
        *,
        source_file: str,
        comments: Mapping[str, str | None] | None = None,
    ) -> None:
        """Render a transparent, read-only preview of the mapping draft."""
        self._mappings = mappings
        self._comments = comments or {}
        self._source_file = source_file
        rows = [
            (column, entry)
            for column, entries in mappings.items()
            for entry in entries
            if not entry.is_keep_original
        ]
        mapped_columns = {
            column for column, entries in mappings.items()
            if any(not entry.is_keep_original for entry in entries)
        }
        self.table.setRowCount(len(rows))
        blank_count = 0
        retained_count = sum(
            1 for entries in mappings.values() for entry in entries if entry.is_keep_original
        )
        for row, (column, entry) in enumerate(rows):
            output = entry.output_value
            if output is None:
                output = "[BLANK]"
                blank_count += 1
            column_item = QTableWidgetItem(column)
            if self._comments.get(column):
                column_item.setToolTip(self._comments[column] or "")
            self.table.setItem(row, 0, column_item)
            self.table.setItem(row, 1, QTableWidgetItem(entry.source_display))
            self.table.setItem(row, 2, QTableWidgetItem(str(output)))
        comment_count = sum(bool(self._comments.get(column)) for column in mapped_columns)
        comment_label = "column comment" if comment_count == 1 else "column comments"
        self.summary.setText(
            f"{len(rows):,} mapping rule(s) across {len(mapped_columns):,} column(s); "
            f"{blank_count:,} value(s) will become blank/missing; "
            f"{retained_count:,} value(s) will keep their original value; "
            f"{comment_count:,} {comment_label} included in exports."
        )

    def _choose_mapping_format(
        self, action: str
    ) -> tuple[str, str, Callable[..., str], str] | None:
        dialog = QDialog(self)
        dialog.setWindowTitle(action)
        dialog.setModal(True)
        dialog.setStyleSheet(
            "QDialog { background: #ffffff; color: #24364b; }"
            "QDialog QLabel { background: transparent; color: #24364b; }"
        )

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Choose a format for the mapping:"))

        format_picker = QComboBox(dialog)
        format_picker.addItem("JSON", "json")
        format_picker.addItem("Markdown", "markdown")
        layout.addWidget(format_picker)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        proceed_button = buttons.addButton("Proceed", QDialogButtonBox.ButtonRole.AcceptRole)
        proceed_button.setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        if format_picker.currentData() == "markdown":
            return ".md", "Markdown files (*.md)", mapping_to_markdown, "Markdown"
        return ".json", "JSON files (*.json)", mapping_to_json, "JSON"

    def _mapping_text(self, formatter: Callable[..., str]) -> str:
        return formatter(
            self._mappings,
            source_file=self._source_file,
            comments=self._comments,
        )

    def _copy_mapping(self) -> None:
        choice = self._choose_mapping_format("Copy Mappings")
        if choice is None:
            return
        _suffix, _file_filter, formatter, format_name = choice
        QApplication.clipboard().setText(self._mapping_text(formatter))
        self.summary.setText(f"Copied mapping as {format_name}.")

    def _export_mapping(self) -> None:
        choice = self._choose_mapping_format("Export Mapping")
        if choice is None:
            return
        suffix, file_filter, formatter, format_name = choice
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Mapping",
            f"{self._source_file.rsplit('.', 1)[0]}_mapping{suffix}",
            file_filter,
        )
        if not path:
            return
        if not path.lower().endswith(suffix):
            path += suffix
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as export_file:
                export_file.write(self._mapping_text(formatter))
        except OSError:
            self.summary.setText("Unable to save the mapping export to that location.")
            return
        self.summary.setText(f"Exported {format_name} mapping: {path}")

