"""Editable, explicit mapping interface for inspected categorical values."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.data.value_inspector import ValueFrequency
from app.mapping.models import MappingEntry, validate_mappings


class MappingEditor(QWidget):
    """Collect mappings without treating an empty text field as a blank mapping."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values_by_column: Mapping[str, Sequence[ValueFrequency]] = {}
        self._drafts: dict[str, list[MappingEntry]] = {}
        self._displayed_column: str | None = None
        self._comments: dict[str, str] = {}
        self._undo_history: list[dict[str, list[MappingEntry]]] = []
        self._redo_history: list[dict[str, list[MappingEntry]]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        self.back_button = QPushButton("Back to Value Inspection")
        guidance = QLabel(
            "Enter a new value for each original value, or tick ‘Convert to blank’. "
            "An untouched empty field remains unfinished and will be reported."
        )
        guidance.setWordWrap(True)

        comment_panel = QFrame()
        comment_panel.setObjectName("columnCommentPanel")
        comment_layout = QHBoxLayout(comment_panel)
        comment_layout.setContentsMargins(12, 8, 12, 8)
        comment_layout.setSpacing(12)
        comment_text_layout = QVBoxLayout()
        comment_text_layout.setContentsMargins(0, 0, 0, 0)
        comment_text_layout.setSpacing(2)
        self.comment_column_label = QLabel("No column selected")
        self.comment_column_label.setObjectName("commentColumnLabel")
        self.comment_preview = QLabel("No comment added · optional")
        self.comment_preview.setObjectName("commentPreview")
        self.comment_preview.setWordWrap(True)
        self.comment_preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        comment_text_layout.addWidget(self.comment_column_label)
        comment_text_layout.addWidget(self.comment_preview)
        self.comment_button = QPushButton("Comment")
        self.comment_button.setToolTip("Add or edit the optional rationale for this column.")
        self.comment_button.clicked.connect(self._edit_comment)
        self.comment_button.setEnabled(False)
        comment_layout.addLayout(comment_text_layout, 1)
        comment_layout.addWidget(self.comment_button)

        self.column_list = QListWidget()
        self.column_list.setMinimumWidth(180)
        self.column_list.currentTextChanged.connect(self._show_column)
        column_panel = QWidget()
        column_layout = QVBoxLayout(column_panel)
        column_layout.setContentsMargins(0, 0, 0, 0)
        column_layout.setSpacing(6)
        column_label = QLabel("Columns being recoded")
        column_label.setObjectName("sectionLabel")
        column_layout.addWidget(column_label)
        column_layout.addWidget(self.column_list, 1)
        self.mapping_table = QTableWidget(0, 4)
        self.mapping_table.setHorizontalHeaderLabels(
            ["Original value", "Frequency", "New value", "Convert to blank"]
        )
        self.mapping_table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.mapping_table.horizontalHeaderItem(1).setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.mapping_table.horizontalHeaderItem(3).setTextAlignment(
            Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter
        )
        self.mapping_table.verticalHeader().setVisible(False)
        self.mapping_table.setAlternatingRowColors(True)
        self.mapping_table.setColumnWidth(0, 260)
        self.mapping_table.setColumnWidth(1, 100)
        self.mapping_table.setColumnWidth(2, 280)
        self.mapping_table.horizontalHeader().setStretchLastSection(True)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(column_panel)
        splitter.addWidget(self.mapping_table)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 700])

        buttons = QHBoxLayout()
        self.undo_button = QPushButton("Undo")
        self.undo_button.setEnabled(False)
        self.undo_button.clicked.connect(self._undo)
        self.redo_button = QPushButton("Redo")
        self.redo_button.setEnabled(False)
        self.redo_button.clicked.connect(self._redo)
        self.validate_button = QPushButton("Validate Mappings")
        self.validate_button.clicked.connect(self._validate)
        self.continue_button = QPushButton("Preview Mappings")
        self.continue_button.setEnabled(False)
        buttons.addWidget(self.undo_button)
        buttons.addWidget(self.redo_button)
        buttons.addWidget(self.validate_button)
        buttons.addStretch()
        buttons.addWidget(self.continue_button)

        self.summary = QLabel("Complete all mappings before previewing.")
        self.summary.setObjectName("selectionSummary")

        layout.addWidget(guidance)
        layout.addWidget(comment_panel)
        layout.addWidget(splitter, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.summary)

    def set_values(self, values_by_column: Mapping[str, Sequence[ValueFrequency]]) -> None:
        """Prepare a fresh mapping draft for the inspected source values."""
        self._values_by_column = values_by_column
        self._drafts = {
            column: [
                MappingEntry(item.value, item.display_value, "", source_is_blank=item.is_blank)
                for item in values
            ]
            for column, values in values_by_column.items()
        }
        self._displayed_column = None
        self._comments.clear()
        self._undo_history.clear()
        self._redo_history.clear()
        self._update_history_buttons()
        self.column_list.blockSignals(True)
        self.column_list.clear()
        self.column_list.addItems(values_by_column.keys())
        self.column_list.setCurrentRow(0)
        self.column_list.blockSignals(False)
        self.continue_button.setEnabled(False)
        self._show_column()

    def mappings(self) -> dict[str, list[MappingEntry]]:
        """Return the current draft after capturing active editor widgets."""
        self._store_current_column()
        return self._drafts

    def _show_column(self, column: str = "") -> None:
        """Persist the old table before replacing it with the newly selected column."""
        self._store_displayed_column()
        if not column:
            current_item = self.column_list.currentItem()
            column = current_item.text() if current_item else ""
        entries = self._drafts.get(column, [])
        self.mapping_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            self.mapping_table.setItem(row, 0, QTableWidgetItem(entry.source_display))
            count = self._values_by_column[column][row].count
            count_item = QTableWidgetItem(f"{count:,}")
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.mapping_table.setItem(row, 1, count_item)
            field = QLineEdit(entry.destination)
            field.setPlaceholderText("Enter replacement")
            blank_box = QCheckBox()
            blank_box.setChecked(entry.convert_to_blank)
            field.setEnabled(not entry.convert_to_blank)
            blank_box.toggled.connect(field.setDisabled)
            field.textEdited.connect(lambda text, active_row=row: self._change_destination(active_row, text))
            blank_box.toggled.connect(lambda checked, active_row=row: self._change_blank(active_row, checked))
            self.mapping_table.setCellWidget(row, 2, field)
            blank_cell = QWidget()
            blank_layout = QHBoxLayout(blank_cell)
            blank_layout.setContentsMargins(0, 0, 0, 0)
            blank_layout.addStretch(1)
            blank_layout.addWidget(blank_box)
            blank_layout.addStretch(1)
            self.mapping_table.setCellWidget(row, 3, blank_cell)
        self._displayed_column = column or None
        self._update_comment_panel(column)

    def _update_comment_panel(self, column: str) -> None:
        comment = self._comments.get(column)
        self.comment_column_label.setText(
            f"Current column: {column}" if column else "No column selected"
        )
        self.comment_button.setEnabled(bool(column))
        if comment:
            preview = " ".join(comment.split())
            if len(preview) > 150:
                preview = preview[:147].rstrip() + "…"
            self.comment_preview.setText(f"Comment: {preview}")
            self.comment_preview.setToolTip(comment)
        else:
            self.comment_preview.setText("No comment added · optional")
            self.comment_preview.setToolTip("Add a short reason for recoding this column.")

    def comments(self) -> dict[str, str | None]:
        """Return one optional rationale for each column in the mapping draft."""
        self._store_current_column()
        return {
            column: self._comments.get(column)
            for column in self._drafts
        }

    def _edit_comment(self) -> None:
        column = self._displayed_column
        if column is None:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Column comment")
        dialog.setMinimumWidth(520)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        prompt = QLabel(f"Add an optional note for “{column}”.")
        prompt.setWordWrap(True)
        editor = QPlainTextEdit(dialog)
        editor.setPlaceholderText(
            "Why is this column being recoded this way? This note will travel with the mapping export."
        )
        editor.setPlainText(self._comments.get(column, ""))
        editor.setMinimumHeight(130)

        counter = QLabel()
        counter.setObjectName("commentCounter")
        save_button = QPushButton("Save comment")
        save_button.setObjectName("primaryButton")
        clear_button = QPushButton("Clear comment")
        clear_button.setEnabled(column in self._comments)
        cancel_button = QPushButton("Cancel")

        def update_counter() -> None:
            length = len(editor.toPlainText().strip())
            counter.setText(f"{length:,} / 500 characters")
            save_button.setEnabled(0 < length <= 500)

        editor.textChanged.connect(update_counter)
        update_counter()

        buttons = QHBoxLayout()
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)

        layout.addWidget(prompt)
        layout.addWidget(editor)
        layout.addWidget(counter, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(buttons)

        save_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)
        clear_button.clicked.connect(lambda: dialog.done(2))

        result = dialog.exec()
        if result == 2:
            self._comments.pop(column, None)
        elif result == QDialog.DialogCode.Accepted:
            comment = editor.toPlainText().strip()
            if comment:
                self._comments[column] = comment
            else:
                self._comments.pop(column, None)
        else:
            return
        self._update_comment_panel(column)

    def _store_displayed_column(self) -> None:
        """Save edits using the column the visible table actually represents."""
        column = self._displayed_column
        if column is None:
            return
        if self.mapping_table.rowCount() != len(self._drafts.get(column, [])):
            return
        updated: list[MappingEntry] = []
        for row, previous in enumerate(self._drafts[column]):
            field = self.mapping_table.cellWidget(row, 2)
            blank_cell = self.mapping_table.cellWidget(row, 3)
            blank_box = blank_cell.findChild(QCheckBox) if blank_cell else None
            updated.append(
                MappingEntry(
                    previous.source_value,
                    previous.source_display,
                    field.text() if isinstance(field, QLineEdit) else "",
                    blank_box.isChecked() if isinstance(blank_box, QCheckBox) else False,
                    previous.source_is_blank,
                )
            )
        self._drafts[column] = updated

    def _change_destination(self, row: int, destination: str) -> None:
        if self._displayed_column is None:
            return
        previous = self._drafts[self._displayed_column][row]
        if previous.destination == destination:
            return
        self._save_undo_state()
        self._drafts[self._displayed_column][row] = MappingEntry(
            previous.source_value,
            previous.source_display,
            destination,
            previous.convert_to_blank,
            previous.source_is_blank,
        )

    def _change_blank(self, row: int, convert_to_blank: bool) -> None:
        if self._displayed_column is None:
            return
        previous = self._drafts[self._displayed_column][row]
        if previous.convert_to_blank == convert_to_blank:
            return
        self._save_undo_state()
        self._drafts[self._displayed_column][row] = MappingEntry(
            previous.source_value,
            previous.source_display,
            previous.destination,
            convert_to_blank,
            previous.source_is_blank,
        )

    def _save_undo_state(self) -> None:
        self._undo_history.append(self._copy_drafts())
        self._redo_history.clear()
        self._update_history_buttons()

    def _undo(self) -> None:
        if not self._undo_history:
            return
        self._redo_history.append(self._copy_drafts())
        self._restore_drafts(self._undo_history.pop())

    def _redo(self) -> None:
        if not self._redo_history:
            return
        self._undo_history.append(self._copy_drafts())
        self._restore_drafts(self._redo_history.pop())

    def _copy_drafts(self) -> dict[str, list[MappingEntry]]:
        return {column: list(entries) for column, entries in self._drafts.items()}

    def _restore_drafts(self, drafts: dict[str, list[MappingEntry]]) -> None:
        active_column = self._displayed_column
        self._drafts = {column: list(entries) for column, entries in drafts.items()}
        self._displayed_column = None
        self._show_column(active_column or "")
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        self.undo_button.setEnabled(bool(self._undo_history))
        self.redo_button.setEnabled(bool(self._redo_history))

    def _store_current_column(self) -> None:
        """Backward-compatible name for callers collecting the active draft."""
        self._store_displayed_column()

    def _validate(self) -> None:
        validation = validate_mappings(self.mappings())
        if validation.is_valid:
            self.summary.setText("Mappings are complete. Review them in the preview before applying.")
            self.continue_button.setEnabled(True)
            return
        self.summary.setText(
            f"{validation.unmapped_count:,} value(s) are still unmapped. "
            "Enter a new value or explicitly tick ‘Convert to blank’."
        )
        self.continue_button.setEnabled(False)

