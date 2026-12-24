"""Editable, explicit mapping interface for inspected categorical values."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import Qt, QPoint, QSize, QEvent, QItemSelectionModel, QPropertyAnimation
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QMenu,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QApplication,
)

from app.data.value_inspector import ValueFrequency
from app.mapping.models import MappingEntry, validate_mappings


class _FillHandle(QPushButton):
    """Small drag grip that repeats a mapping down the visible table rows."""

    def __init__(self, table: QTableWidget, row: int, fill, preview, *, blank: bool = False) -> None:
        super().__init__("⋮", table)
        self.setObjectName("mappingFillHandle")
        self._table = table
        self._row = row
        self._fill = fill
        self._preview = preview
        self._blank = blank
        self._dragging = False
        self.setFixedSize(18, 26)
        self.setToolTip("Drag down to fill this value through consecutive rows")
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            point = self._table.viewport().mapFromGlobal(event.globalPosition().toPoint())
            target_row = self._table.rowAt(point.y())
            if target_row >= 0:
                self._preview(self._row, target_row, blank=self._blank)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if not self._dragging or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        self._dragging = False
        point = self._table.viewport().mapFromGlobal(event.globalPosition().toPoint())
        target_row = self._table.rowAt(point.y())
        self._preview(self._row, self._row, blank=self._blank)
        if target_row >= 0:
            self._fill(self._row, target_row, blank=self._blank)
        event.accept()


class _BlankDragCheckBox(QCheckBox):
    """Allow dragging directly from a blank-conversion checkbox to fill rows."""

    def __init__(self, table: QTableWidget, row: int, fill, preview) -> None:
        super().__init__()
        self._table = table
        self._row = row
        self._fill = fill
        self._preview = preview
        self._dragging = False
        self._press_global = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._press_global is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.globalPosition().toPoint() - self._press_global).manhattanLength() >= QApplication.startDragDistance():
                self._dragging = True
            if self._dragging:
                point = self._table.viewport().mapFromGlobal(event.globalPosition().toPoint())
                target_row = self._table.rowAt(point.y())
                if target_row >= 0:
                    self._preview(self._row, target_row, blank=True)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            point = self._table.viewport().mapFromGlobal(event.globalPosition().toPoint())
            target_row = self._table.rowAt(point.y())
            self._preview(self._row, self._row, blank=True)
            self._dragging = False
            self._press_global = None
            self.setDown(False)
            if target_row >= 0:
                self._fill(self._row, target_row, blank=True)
            event.accept()
            return
        self._press_global = None
        super().mouseReleaseEvent(event)


class MappingEditor(QWidget):
    """Collect mappings without treating an empty text field as a blank mapping."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values_by_column: Mapping[str, Sequence[ValueFrequency]] = {}
        self._drafts: dict[str, list[MappingEntry]] = {}
        self._displayed_column: str | None = None
        self._comments: dict[str, str] = {}
        self._comment_drafts: dict[str, str] = {}
        self._comment_dialogs: dict[str, QDialog] = {}
        self._comment_editors: dict[str, QPlainTextEdit] = {}
        self._fill_preview_frame: QFrame | None = None
        self._fill_preview_animation: QPropertyAnimation | None = None
        self._undo_history: list[dict[str, list[MappingEntry]]] = []
        self._redo_history: list[dict[str, list[MappingEntry]]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        self.back_button = QPushButton("Back to Value Inspection")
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
        self.focus_button = QPushButton("⛶ Focus workspace")
        self.focus_button.setToolTip("Hide surrounding panels and expand the mapping table.")
        comment_layout.addWidget(self.focus_button)
        comment_layout.addWidget(self.comment_button)

        self.column_list = QListWidget()
        self.column_list.setObjectName("mappingColumnList")
        self.column_list.setMinimumWidth(145)
        self.column_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.column_list.currentRowChanged.connect(self._show_row)
        column_panel = QWidget()
        column_layout = QVBoxLayout(column_panel)
        column_layout.setContentsMargins(0, 0, 0, 0)
        column_layout.setSpacing(6)
        column_label = QLabel("Columns being recoded")
        column_label.setObjectName("sectionLabel")
        column_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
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
        self.mapping_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mapping_table.setAlternatingRowColors(True)
        self.mapping_table.setShowGrid(True)
        self.mapping_table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.mapping_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectItems)
        self.mapping_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.mapping_table.customContextMenuRequested.connect(self._copy_context_menu)
        self.mapping_table.horizontalHeader().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.mapping_table.horizontalHeader().customContextMenuRequested.connect(
            self._copy_header_context_menu
        )
        self._copy_shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.mapping_table)
        self._copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._copy_shortcut.activated.connect(self._copy_selected_cells)
        self.mapping_table.setColumnWidth(0, 260)
        self.mapping_table.setColumnWidth(1, 100)
        self.mapping_table.setColumnWidth(2, 280)
        self.mapping_table.horizontalHeader().setStretchLastSection(True)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(column_panel)
        splitter.addWidget(self.mapping_table)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.splitter = splitter
        splitter.setSizes([155, 1050])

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

        self.summary = QLabel("Empty replacement fields keep the original value.")
        self.summary.setObjectName("selectionSummary")
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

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
        self._comment_drafts.clear()
        self._undo_history.clear()
        self._redo_history.clear()
        self._update_history_buttons()
        self.column_list.blockSignals(True)
        self.column_list.clear()
        for column in values_by_column:
            self._add_column_item(column)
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
            column = current_item.data(Qt.ItemDataRole.UserRole) if current_item else ""
        entries = self._drafts.get(column, [])
        self.mapping_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            source_label = QLabel(entry.source_display)
            source_label.setMargin(8)
            source_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
                | Qt.TextInteractionFlag.TextSelectableByKeyboard
            )
            source_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            source_label.customContextMenuRequested.connect(
                lambda pos, label=source_label: self._label_copy_menu(label, pos)
            )
            self.mapping_table.setCellWidget(row, 0, source_label)
            count = self._values_by_column[column][row].count
            count_label = QLabel(f"{count:,}")
            count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            count_label.setMargin(8)
            count_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            count_label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            count_label.customContextMenuRequested.connect(
                lambda pos, label=count_label: self._label_copy_menu(label, pos)
            )
            self.mapping_table.setCellWidget(row, 1, count_label)
            field = QLineEdit(entry.destination)
            field.setObjectName("mappingDestination")
            field.setPlaceholderText("Leave empty to keep original")
            blank_box = _BlankDragCheckBox(
                self.mapping_table, row, self._fill_rows, self._preview_fill
            )
            blank_box.setChecked(entry.convert_to_blank)
            field.setEnabled(not entry.convert_to_blank)
            blank_box.toggled.connect(field.setDisabled)
            field.textEdited.connect(lambda text, active_row=row: self._change_destination(active_row, text))
            blank_box.toggled.connect(lambda checked, active_row=row: self._change_blank(active_row, checked))
            destination_cell = QWidget()
            destination_layout = QHBoxLayout(destination_cell)
            destination_layout.setContentsMargins(0, 0, 2, 0)
            destination_layout.setSpacing(2)
            destination_layout.addWidget(field, 1)
            destination_layout.addWidget(
                _FillHandle(self.mapping_table, row, self._fill_rows, self._preview_fill)
            )
            self.mapping_table.setCellWidget(row, 2, destination_cell)
            self.mapping_table.setRowHeight(row, 44)
            blank_cell = QWidget()
            blank_layout = QHBoxLayout(blank_cell)
            blank_layout.setContentsMargins(0, 0, 0, 0)
            blank_layout.addStretch(1)
            blank_layout.addWidget(blank_box)
            blank_layout.addStretch(1)
            blank_layout.addWidget(
                _FillHandle(
                    self.mapping_table, row, self._fill_rows, self._preview_fill, blank=True
                )
            )
            self.mapping_table.setCellWidget(row, 3, blank_cell)
        self._displayed_column = column or None
        self._update_comment_panel(column)

    def _show_row(self, row: int) -> None:
        item = self.column_list.item(row) if row >= 0 else None
        self._show_column(item.data(Qt.ItemDataRole.UserRole) if item else "")

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            column = watched.property("mappingColumnName")
            for row in range(self.column_list.count()):
                item = self.column_list.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == column:
                    self.column_list.setCurrentItem(item)
                    break
        return super().eventFilter(watched, event)

    def _add_column_item(self, column: str) -> None:
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, column)
        self.column_list.addItem(item)
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(2, 1, 3, 1)
        row_layout.setSpacing(5)
        remove_button = QPushButton("▸")
        remove_button.setObjectName("removeMappedColumn")
        remove_button.setToolTip(f"Remove {column} from mapping")
        remove_button.setFixedSize(24, 23)
        remove_button.clicked.connect(lambda _checked=False, name=column: self._confirm_remove_column(name))
        name_label = QLabel(column)
        name_label.setMinimumWidth(0)
        name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for widget in (row, name_label):
            widget.setProperty("mappingColumnName", column)
            widget.installEventFilter(self)
            widget.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        row_layout.addWidget(remove_button)
        row_layout.addWidget(name_label, 1)
        row.setFixedHeight(31)
        item.setSizeHint(QSize(180, 31))
        self.column_list.setItemWidget(item, row)

    def _confirm_remove_column(self, column: str) -> None:
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle("Remove column from mapping?")
        dialog.setText(f"Remove column from mapping?\n\n{column}")
        dialog.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        dialog.setStyleSheet(
            "QMessageBox { background: #ffffff; color: #24364b; }"
            "QMessageBox QLabel { background: transparent; color: #24364b; font-size: 13px; }"
            "QMessageBox QPushButton { background: #ffffff; color: #24364b; "
            "border: 1px solid #cbd7e4; border-radius: 6px; padding: 7px 16px; min-width: 60px; }"
            "QMessageBox QPushButton:hover { background: #eef5fb; border-color: #9db8d3; }"
        )
        answer = dialog.exec()
        if answer == QMessageBox.StandardButton.Yes:
            self._remove_column(column)

    def _remove_column(self, column: str) -> None:
        if column not in self._drafts:
            return
        self._store_displayed_column()
        self._save_undo_state()
        row = next(
            (
                i
                for i in range(self.column_list.count())
                if self.column_list.item(i).data(Qt.ItemDataRole.UserRole) == column
            ),
            -1,
        )
        if row >= 0:
            self.column_list.takeItem(row)
        self._drafts.pop(column, None)
        self._displayed_column = None
        next_item = self.column_list.currentItem()
        self._show_column(
            next_item.data(Qt.ItemDataRole.UserRole) if next_item else ""
        )
        self._validate()

    def _copy_context_menu(self, position: QPoint) -> None:
        if self.mapping_table.itemAt(position) is not None:
            from PySide6.QtWidgets import QMenu
            index = self.mapping_table.indexAt(position)
            if index.isValid() and index not in self.mapping_table.selectedIndexes():
                self.mapping_table.clearSelection()
                self.mapping_table.setCurrentCell(index.row(), index.column())
                self.mapping_table.selectionModel().select(
                    index, QItemSelectionModel.SelectionFlag.Select
                )
            menu = QMenu(self.mapping_table)
            action = menu.addAction("Copy selected text")
            action.triggered.connect(self._copy_selected_cells)
            menu.exec(self.mapping_table.viewport().mapToGlobal(position))

    def _copy_header_context_menu(self, position: QPoint) -> None:
        from PySide6.QtWidgets import QApplication, QMenu
        header = self.mapping_table.horizontalHeader()
        section = header.logicalIndexAt(position)
        if section < 0:
            return
        menu = QMenu(header)
        action = menu.addAction("Copy header text")
        action.triggered.connect(
            lambda: QApplication.clipboard().setText(self.mapping_table.horizontalHeaderItem(section).text())
        )
        menu.exec(header.mapToGlobal(position))

    def _label_copy_menu(self, label: QLabel, position: QPoint) -> None:
        menu = QMenu(label)
        action = menu.addAction("Copy text")
        action.triggered.connect(lambda: QApplication.clipboard().setText(label.text()))
        menu.exec(label.mapToGlobal(position))

    def _copy_selected_cells(self) -> None:
        selected = self.mapping_table.selectedIndexes()
        if not selected:
            return
        rows = sorted({index.row() for index in selected})
        columns = sorted({index.column() for index in selected})
        parts = []
        for row in rows:
            values = []
            for column in columns:
                if not self.mapping_table.model().index(row, column).isValid():
                    values.append("")
                elif column in (0, 1):
                    widget = self.mapping_table.cellWidget(row, column)
                    item = self.mapping_table.item(row, column)
                    values.append(widget.text() if isinstance(widget, QLabel) else (item.text() if item else ""))
                else:
                    widget = self.mapping_table.cellWidget(row, column)
                    field = widget.findChild(QLineEdit) if widget else None
                    checkbox = widget.findChild(QCheckBox) if widget else None
                    values.append(field.text() if field else ("Yes" if checkbox and checkbox.isChecked() else "No" if checkbox else ""))
            parts.append("\t".join(values))
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText("\n".join(parts))

    def _preview_fill(self, source_row: int, target_row: int, *, blank: bool) -> None:
        if target_row == source_row:
            if self._fill_preview_frame is not None:
                self._fill_preview_frame.hide()
            return
        column = 3 if blank else 2
        top, bottom = sorted((source_row, target_row))
        first = self.mapping_table.visualRect(self.mapping_table.model().index(top, column))
        last = self.mapping_table.visualRect(self.mapping_table.model().index(bottom, column))
        rect = first.united(last).adjusted(1, 1, -1, -1)
        created = self._fill_preview_frame is None
        if created:
            self._fill_preview_frame = QFrame(self.mapping_table.viewport())
            self._fill_preview_frame.setObjectName("mappingFillPreview")
            self._fill_preview_frame.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self._fill_preview_frame.setGeometry(rect)
        self._fill_preview_frame.show()
        self._fill_preview_frame.raise_()
        if created:
            return
        if self._fill_preview_animation is None:
            self._fill_preview_animation = QPropertyAnimation(
                self._fill_preview_frame, b"geometry", self
            )
            self._fill_preview_animation.setDuration(90)
        self._fill_preview_animation.stop()
        self._fill_preview_animation.setStartValue(self._fill_preview_frame.geometry())
        self._fill_preview_animation.setEndValue(rect)
        self._fill_preview_animation.start()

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

        existing = self._comment_dialogs.get(column)
        if existing is not None:
            existing.show()
            existing.raise_()
            existing.activateWindow()
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Column comment")
        dialog.setMinimumWidth(520)
        dialog.setModal(False)
        dialog.setStyleSheet(
            "QDialog { background: #ffffff; color: #24364b; }"
            "QDialog QLabel { background: transparent; color: #24364b; }"
        )
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        prompt = QLabel(f"Add an optional note for “{column}”.")
        prompt.setWordWrap(True)
        editor = QPlainTextEdit(dialog)
        editor.setPlaceholderText(
            "Why is this column being recoded this way? This note will travel with the mapping export."
        )
        editor.setPlainText(self._comment_drafts.get(column, self._comments.get(column, "")))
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

        self._comment_dialogs[column] = dialog
        self._comment_editors[column] = editor
        editor.textChanged.connect(lambda: self._remember_comment_draft(column, editor))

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

        def save_comment() -> None:
            comment = editor.toPlainText().strip()
            if not comment or len(comment) > 500:
                return
            self._comments[column] = comment
            self._comment_drafts.pop(column, None)
            self._update_comment_panel(column)
            dialog.hide()

        def clear_comment() -> None:
            self._comments.pop(column, None)
            self._comment_drafts.pop(column, None)
            editor.clear()
            self._update_comment_panel(column)
            dialog.hide()

        save_button.clicked.connect(save_comment)
        cancel_button.clicked.connect(dialog.hide)
        clear_button.clicked.connect(clear_comment)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _remember_comment_draft(self, column: str, editor: QPlainTextEdit) -> None:
        text = editor.toPlainText()
        if text:
            self._comment_drafts[column] = text
        else:
            self._comment_drafts.pop(column, None)

    def _store_displayed_column(self) -> None:
        """Save edits using the column the visible table actually represents."""
        column = self._displayed_column
        if column is None:
            return
        if self.mapping_table.rowCount() != len(self._drafts.get(column, [])):
            return
        updated: list[MappingEntry] = []
        for row, previous in enumerate(self._drafts[column]):
            cell = self.mapping_table.cellWidget(row, 2)
            field = cell.findChild(QLineEdit) if cell else None
            blank_cell = self.mapping_table.cellWidget(row, 3)
            blank_box = blank_cell.findChild(QCheckBox) if blank_cell else None
            updated.append(
                MappingEntry(
                    previous.source_value,
                    previous.source_display,
                    field.text() if field is not None else "",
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

    def _fill_rows(self, source_row: int, target_row: int, *, blank: bool) -> None:
        column = self._displayed_column
        if column is None or source_row == target_row:
            return
        entries = self._drafts[column]
        if not (0 <= source_row < len(entries) and 0 <= target_row < len(entries)):
            return
        source = entries[source_row]
        self._save_undo_state()
        start, end = sorted((source_row, target_row))
        for row in range(start, end + 1):
            previous = entries[row]
            entries[row] = MappingEntry(
                previous.source_value,
                previous.source_display,
                previous.destination if blank else source.destination,
                source.convert_to_blank if blank else False,
                previous.source_is_blank,
            )
        self._displayed_column = None
        self._show_column(column)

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
        self.column_list.blockSignals(True)
        self.column_list.clear()
        for column in self._drafts:
            self._add_column_item(column)
        selected_row = next(
            (
                row
                for row in range(self.column_list.count())
                if self.column_list.item(row).data(Qt.ItemDataRole.UserRole) == active_column
            ),
            0 if self.column_list.count() else -1,
        )
        self.column_list.setCurrentRow(selected_row)
        self.column_list.blockSignals(False)
        self._displayed_column = None
        selected = self.column_list.currentItem()
        self._show_column(
            selected.data(Qt.ItemDataRole.UserRole) if selected else ""
        )
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        self.undo_button.setEnabled(bool(self._undo_history))
        self.redo_button.setEnabled(bool(self._redo_history))

    def _store_current_column(self) -> None:
        """Backward-compatible name for callers collecting the active draft."""
        self._store_displayed_column()

    def _validate(self) -> None:
        mappings = self.mappings()
        validation = validate_mappings(mappings)
        if validation.is_valid:
            entries = [entry for column_entries in mappings.values() for entry in column_entries]
            keep_count = sum(entry.is_keep_original for entry in entries)
            blank_count = sum(entry.convert_to_blank for entry in entries)
            recode_count = len(entries) - keep_count - blank_count
            self.summary.setText(
                f"{recode_count:,} value(s) to recode · {blank_count:,} to blank · "
                f"{keep_count:,} will keep their original value."
            )
            self.continue_button.setEnabled(True)
            return
        self.summary.setText(
            f"{validation.unmapped_count:,} value(s) are still unmapped. "
            "Enter a new value or explicitly tick ‘Convert to blank’."
        )
        self.continue_button.setEnabled(False)

