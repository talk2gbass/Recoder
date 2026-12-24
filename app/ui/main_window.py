"""Main application window for the Recoder desktop workflow."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, QTimer, Qt, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.data.dataset_loader import LoadedDataset, load_dataset
from app.data.value_inspector import ValueFrequency, inspect_unique_values
from app.mapping.processor import (
    apply_mappings,
    export_processed_dataset,
)
from app.ui.column_selector import ColumnSelector
from app.ui.data_flow_illustration import DataFlowIllustration
from app.ui.mapping_editor import MappingEditor
from app.ui.mapping_preview import MappingPreview
from app.ui.processing_dialog import ProcessingDialog, ProcessingWorker
from app.ui.value_viewer import ValueViewer


class MainWindow(QMainWindow):
    """A guided, local-first workspace for recoding research datasets."""

    STEP_TITLES = (
        ("Open a dataset", "Choose a CSV or XLSX file to begin. The source file stays unchanged."),
        ("Select columns", "Search the dataset fields and choose the columns you want to inspect."),
        ("Inspect values", "Review distinct values and frequencies before deciding how to recode them."),
        ("Create mappings", "Enter explicit replacements. Blank conversions must be selected deliberately."),
        ("Review mappings", "Check every rule before copying, exporting, or saving a processed copy."),
    )
    STEP_NAMES = ("Dataset", "Columns", "Inspect", "Mappings", "Review")

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Recoder")
        logo_path = Path(__file__).resolve().parents[2] / "assets" / "recoder_logo.png"
        self.setWindowIcon(QIcon(str(logo_path)))
        self.resize(1360, 900)
        self.setMinimumSize(1000, 640)
        self.dataset: LoadedDataset | None = None
        # Keep using the previous settings key so the saved dataset path and
        # other preferences survive the product rename.
        self.settings = QSettings("DataRecoder", "Data Recoder")
        self._current_step = 0
        self._max_reached_step = 0
        self._mapping_initialized = False
        self._processing_worker: ProcessingWorker | None = None
        self._processing_dialog: ProcessingDialog | None = None
        self.step_buttons: list[QPushButton] = []
        QApplication.instance().installEventFilter(self)
        self._build_ui()
        self._activate_step(0)

    def eventFilter(self, watched, event):
        if isinstance(watched, QPushButton) and event.type() in (
            QEvent.Type.Enter, QEvent.Type.EnabledChange, QEvent.Type.Polish
        ):
            watched.setCursor(
                Qt.CursorShape.PointingHandCursor if watched.isEnabled() else Qt.CursorShape.ArrowCursor
            )
        return super().eventFilter(watched, event)

    def _build_ui(self) -> None:
        central_widget = QWidget(self)
        central_widget.setObjectName("appSurface")
        self.setCentralWidget(central_widget)

        shell = QHBoxLayout(central_widget)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self._build_sidebar(shell)
        self._build_main_area(shell)
        self.workspace_scroll_tracker = QScrollBar(Qt.Orientation.Vertical, central_widget)
        self.workspace_scroll_tracker.setObjectName("workspaceScrollTracker")
        self.workspace_scroll_tracker.setFixedWidth(9)
        self.workspace_scroll_tracker.setToolTip("Vertical position in the current workspace")
        shell.addWidget(self.workspace_scroll_tracker)
        self._scroll_source: QScrollBar | None = None
        self._set_style()
        for label in self.findChildren(QLabel):
            flags = label.textInteractionFlags()
            label.setTextInteractionFlags(flags | Qt.TextInteractionFlag.TextSelectableByMouse)

    def _toggle_mapping_focus(self) -> None:
        focused = not self.sidebar.isHidden()
        self.sidebar.setVisible(not focused)
        self.topbar.setVisible(not focused)
        self.step_kicker.setVisible(not focused)
        self.workspace_heading.setVisible(not focused)
        self.workspace_message.setVisible(not focused)
        self.footer.setVisible(not focused)
        self.content_layout.setContentsMargins(0, 4 if focused else 24, 0, 4 if focused else 16)
        self.content_layout.setSpacing(4 if focused else 12)
        self.mapping_editor.focus_button.setText("Exit focus" if focused else "Focus work area")

    def _sync_scroll_tracker(self, step: int) -> None:
        if self._scroll_source is not None:
            try:
                self._scroll_source.valueChanged.disconnect(self.workspace_scroll_tracker.setValue)
                self._scroll_source.rangeChanged.disconnect(self.workspace_scroll_tracker.setRange)
                self.workspace_scroll_tracker.valueChanged.disconnect(self._scroll_source.setValue)
            except RuntimeError:
                pass
        sources = {
            1: self.column_selector.column_list.verticalScrollBar(),
            2: self.value_viewer.value_table.verticalScrollBar(),
            3: self.mapping_editor.mapping_table.verticalScrollBar(),
            4: self.mapping_preview.table.verticalScrollBar(),
        }
        self._scroll_source = sources.get(step)
        if self._scroll_source is None:
            self.workspace_scroll_tracker.setRange(0, 0)
            self.workspace_scroll_tracker.setValue(0)
            return
        self._scroll_source.rangeChanged.connect(self.workspace_scroll_tracker.setRange)
        self._scroll_source.valueChanged.connect(self.workspace_scroll_tracker.setValue)
        self.workspace_scroll_tracker.valueChanged.connect(self._scroll_source.setValue)
        self.workspace_scroll_tracker.setRange(
            self._scroll_source.minimum(), self._scroll_source.maximum()
        )
        self.workspace_scroll_tracker.setPageStep(self._scroll_source.pageStep())
        self.workspace_scroll_tracker.setValue(self._scroll_source.value())

    def showEvent(self, event: QEvent) -> None:
        super().showEvent(event)
        self._sync_welcome_animation()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.ActivationChange,
            QEvent.Type.WindowStateChange,
        ):
            self._sync_welcome_animation()

    def _sync_welcome_animation(self) -> None:
        illustration = getattr(self, "welcome_illustration", None)
        if illustration is not None:
            illustration.set_animation_enabled(
                self._current_step == 0
                and self.isVisible()
                and not self.isMinimized()
            )

    def _build_sidebar(self, shell: QHBoxLayout) -> None:
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(188)
        layout = QVBoxLayout(self.sidebar)
        layout.setContentsMargins(18, 22, 18, 18)
        layout.setSpacing(10)

        brand_mark = QLabel()
        brand_mark.setObjectName("brandMark")
        brand_mark.setFixedSize(38, 38)
        logo_path = Path(__file__).resolve().parents[2] / "assets" / "recoder_logo.png"
        logo = QPixmap(str(logo_path))
        if not logo.isNull():
            brand_mark.setPixmap(
                logo.scaled(
                    brand_mark.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        brand = QLabel("Recoder")
        brand.setObjectName("sidebarTitle")
        tagline = QLabel(
            "Local reproducible data recoding for survey and research datasets."
        )
        tagline.setObjectName("sidebarSubtitle")
        tagline.setWordWrap(True)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        brand_row.addWidget(brand_mark)
        brand_row.addWidget(brand, 1)
        layout.addLayout(brand_row)
        layout.addWidget(tagline)

        divider = QFrame()
        divider.setObjectName("sidebarDivider")
        divider.setFixedHeight(1)
        layout.addSpacing(8)
        layout.addWidget(divider)

        rail_heading = QLabel("WORKFLOW")
        rail_heading.setObjectName("railHeading")
        layout.addWidget(rail_heading)

        for step, name in enumerate(self.STEP_NAMES):
            button = QPushButton(name)
            button.setObjectName("stepButton")
            button.setCheckable(True)
            button.setMinimumHeight(42)
            button.clicked.connect(
                lambda _checked=False, target_step=step: self._navigate_to_step(target_step)
            )
            self.step_buttons.append(button)
            layout.addWidget(button)

        layout.addStretch(1)

        privacy_card = QFrame()
        privacy_card.setObjectName("privacyCard")
        privacy_layout = QVBoxLayout(privacy_card)
        privacy_layout.setContentsMargins(12, 12, 12, 12)
        privacy_layout.setSpacing(5)
        privacy_title = QLabel("LOCAL BY DESIGN")
        privacy_title.setObjectName("privacyTitle")
        privacy_copy = QLabel("Your dataset stays on this computer.")
        privacy_copy.setObjectName("privacyCopy")
        privacy_copy.setWordWrap(True)
        privacy_layout.addWidget(privacy_title)
        privacy_layout.addWidget(privacy_copy)
        layout.addWidget(privacy_card)

        shell.addWidget(self.sidebar)

    def _build_main_area(self, shell: QHBoxLayout) -> None:
        main_area = QWidget()
        main_area.setObjectName("mainArea")
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(16, 0, 16, 0)
        main_layout.setSpacing(0)

        self.topbar = QFrame()
        self.topbar.setObjectName("topbar")
        topbar_layout = QHBoxLayout(self.topbar)
        topbar_layout.setContentsMargins(0, 12, 0, 12)
        topbar_layout.setSpacing(12)

        self.dataset_context = QLabel("No dataset loaded")
        self.dataset_context.setObjectName("datasetContext")
        self.dataset_context.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        open_button = QPushButton("＋  Open dataset")
        open_button.setObjectName("primaryButton")
        open_button.setMinimumHeight(40)
        open_button.clicked.connect(self._choose_dataset)
        topbar_layout.addWidget(self.dataset_context, 1)
        topbar_layout.addWidget(open_button)
        main_layout.addWidget(self.topbar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 24, 0, 16)
        content_layout.setSpacing(12)
        self.content_layout = content_layout

        self.step_kicker = QLabel("STEP 1 OF 5")
        self.step_kicker.setObjectName("stepKicker")
        self.workspace_heading = QLabel()
        self.workspace_heading.setObjectName("workspaceHeading")
        self.workspace_message = QLabel()
        self.workspace_message.setObjectName("workspaceMessage")
        self.workspace_message.setWordWrap(True)

        content_layout.addWidget(self.step_kicker)
        content_layout.addWidget(self.workspace_heading)
        content_layout.addWidget(self.workspace_message)

        self.inspection_stack = QStackedWidget()
        self.inspection_stack.setObjectName("workSurface")
        self.inspection_stack.addWidget(self._build_welcome_page())

        self.column_page = self._build_column_page()
        self.inspection_stack.addWidget(self.column_page)

        self.value_viewer = ValueViewer()
        self.value_viewer.back_button.hide()
        self.value_viewer.create_mappings_button.hide()
        self.inspection_stack.addWidget(self.value_viewer)

        self.mapping_editor = MappingEditor()
        self.mapping_editor.back_button.hide()
        self.mapping_editor.continue_button.hide()
        self.mapping_editor.validate_button.clicked.connect(self._sync_mapping_footer)
        self.mapping_editor.focus_button.clicked.connect(self._toggle_mapping_focus)
        self.inspection_stack.addWidget(self.mapping_editor)

        self.mapping_preview = MappingPreview()
        self.mapping_preview.back_button.hide()
        self.mapping_preview.apply_button.hide()
        self.inspection_stack.addWidget(self.mapping_preview)

        content_layout.addWidget(self.inspection_stack, 1)
        main_layout.addWidget(content, 1)

        self.footer = QFrame()
        self.footer.setObjectName("footer")
        footer_layout = QHBoxLayout(self.footer)
        footer_layout.setContentsMargins(0, 12, 0, 12)
        footer_layout.setSpacing(10)
        self.status = QLabel("Ready. Dataset files stay on this computer.")
        self.status.setObjectName("status")
        footer_layout.addWidget(self.status, 1)

        self.footer_back = QPushButton("Back")
        self.footer_back.clicked.connect(self._go_back)
        footer_layout.addWidget(self.footer_back)

        self.footer_primary = QPushButton("Open dataset")
        self.footer_primary.setObjectName("primaryButton")
        self.footer_primary.clicked.connect(self._continue_from_footer)
        footer_layout.addWidget(self.footer_primary)

        main_layout.addWidget(self.footer)
        shell.addWidget(main_area, 1)

    def _build_welcome_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("welcomePage")
        layout = QHBoxLayout(page)
        layout.setContentsMargins(38, 30, 28, 30)
        layout.setSpacing(20)

        copy_panel = QWidget()
        copy_layout = QVBoxLayout(copy_panel)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(11)
        copy_layout.addStretch(1)

        eyebrow = QLabel("LOCAL DATA WORKSPACE")
        eyebrow.setObjectName("welcomeEyebrow")
        title = QLabel("Start with a dataset")
        title.setObjectName("welcomeTitle")
        copy = QLabel(
            "Open a file to inspect its columns, review values, "
            "and build clear, repeatable recoding rules. Your source file stays unchanged."
        )
        copy.setObjectName("welcomeCopy")
        copy.setWordWrap(True)
        copy.setMaximumWidth(440)
        copy.setMinimumHeight(62)
        local_note = QLabel("CSV and Excel  ·  Private, local processing")
        local_note.setObjectName("welcomeLocalNote")
        open_button = QPushButton("Open a dataset")
        open_button.setObjectName("primaryButton")
        open_button.setMinimumHeight(42)
        open_button.clicked.connect(self._choose_dataset)

        copy_layout.addWidget(eyebrow)
        copy_layout.addWidget(title)
        copy_layout.addWidget(copy)
        copy_layout.addWidget(local_note)
        copy_layout.addSpacing(4)
        copy_layout.addWidget(open_button, 0, Qt.AlignmentFlag.AlignLeft)
        copy_layout.addStretch(1)

        self.welcome_illustration = DataFlowIllustration()
        layout.addWidget(copy_panel, 1)
        layout.addWidget(self.welcome_illustration, 1)
        return page

    def _build_column_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.dataset_info = QLabel("No dataset loaded")
        self.dataset_info.setObjectName("datasetInfo")
        self.dataset_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.column_selector = ColumnSelector()
        layout.addWidget(self.dataset_info)
        layout.addWidget(self.column_selector, 1)
        return page

    def _set_style(self) -> None:
        self.setStyleSheet(
            """
            QMessageBox, QInputDialog, QFileDialog {
                background-color: #ffffff; color: #24364b;
            }
            QMessageBox QLabel, QInputDialog QLabel, QFileDialog QLabel {
                background-color: transparent; color: #24364b;
            }
            QDialog QPushButton, QMessageBox QPushButton, QInputDialog QPushButton,
            QFileDialog QPushButton, QDialogButtonBox QPushButton {
                background: #ffffff; color: #334a64; border: 1px solid #cbd7e4;
                border-radius: 6px; padding: 7px 12px; min-height: 22px;
            }
            QDialog QPushButton:hover, QMessageBox QPushButton:hover,
            QInputDialog QPushButton:hover, QFileDialog QPushButton:hover,
            QDialogButtonBox QPushButton:hover {
                background: #eef5fb; border-color: #9db8d3;
            }
            QDialog QLineEdit, QDialog QPlainTextEdit, QDialog QComboBox,
            QFileDialog QLineEdit, QFileDialog QComboBox {
                background: #ffffff; color: #1b2a3e; border: 1px solid #d4deea;
                border-radius: 6px; selection-background-color: #2864a5;
                selection-color: #ffffff;
            }
            QDialog QComboBox QAbstractItemView, QFileDialog QAbstractItemView {
                background: #ffffff; color: #24364b; selection-background-color: #e4effa;
                selection-color: #172b45;
            }
            QMenu {
                background: #ffffff; color: #24364b; border: 1px solid #cbd7e4;
                padding: 4px;
            }
            QMenu::item { background: transparent; color: #24364b; padding: 6px 20px; }
            QMenu::item:selected { background: #e4effa; color: #172b45; }
            QMainWindow, QWidget#appSurface, QWidget#mainArea { background: #f3f6fa; }
            QFrame#sidebar { background: #14263e; border: none; }
            QLabel#brandMark {
                background: #06143c; border-radius: 8px;
            }
            QLabel#sidebarTitle { color: #f4f7fb; font-size: 17px; font-weight: 700; }
            QLabel#sidebarSubtitle { color: #aebdd0; font-size: 11px; line-height: 1.3; }
            QFrame#sidebarDivider { background: #30445e; border: none; }
            QLabel#railHeading { color: #91a3ba; font-size: 10px; font-weight: 700; padding: 5px 3px; }
            QPushButton#stepButton {
                text-align: left; color: #bdc9d8; background: transparent; border: none;
                border-left: 3px solid transparent; border-radius: 6px;
                padding: 9px 10px; font-size: 13px; font-weight: 600;
            }
            QPushButton#stepButton:hover { color: #ffffff; background: #1d334e; }
            QPushButton#stepButton[current="true"] {
                color: #ffffff; background: #223b59; border-left: 3px solid #61a5f5;
            }
            QPushButton#stepButton[completed="true"] { color: #d5e3f2; }
            QPushButton#stepButton:disabled { color: #718198; }
            QFrame#privacyCard { background: #1b304b; border: 1px solid #30445e; border-radius: 9px; }
            QLabel#privacyTitle { color: #9fc9f1; font-size: 9px; font-weight: 800; }
            QLabel#privacyCopy { color: #c0ccda; font-size: 11px; }

            QFrame#topbar { background: transparent; border: none; border-bottom: 1px solid #dfe6ee; }
            QLabel#datasetContext { color: #53667e; font-size: 12px; font-weight: 600; }
            QLabel#stepKicker { color: #3979bd; font-size: 10px; font-weight: 800; letter-spacing: 1px; }
            QLabel#workspaceHeading { color: #172b45; font-size: 25px; font-weight: 750; }
            QLabel#workspaceMessage { color: #687b91; font-size: 13px; }
            QStackedWidget#workSurface {
                background: #ffffff; border: 1px solid #dfe6ee; border-radius: 12px;
            }
            QWidget#welcomePage { background: #ffffff; }
            QLabel#welcomeEyebrow { color: #3979bd; font-size: 10px; font-weight: 800; letter-spacing: 1px; }
            QLabel#welcomeTitle { color: #172b45; font-size: 25px; font-weight: 700; }
            QLabel#welcomeCopy { color: #687b91; font-size: 14px; }
            QLabel#welcomeLocalNote { color: #8a9aae; font-size: 11px; }
            QLabel#datasetInfo {
                color: #334a64; font-size: 12px; font-weight: 600;
                background: #f4f8fc; border: 1px solid #e1e9f2;
                border-radius: 8px; padding: 5px 10px;
            }
            QFrame#columnCommentPanel {
                background: #f5f8fc; border: 1px solid #e2eaf3; border-radius: 8px;
            }
            QLabel#commentColumnLabel { color: #304862; font-size: 12px; font-weight: 700; }
            QLabel#commentPreview, QLabel#commentCounter { color: #718198; font-size: 11px; }
            QLabel { color: #27364b; font-size: 13px; }
            QLabel#sectionLabel { color: #425872; font-size: 12px; font-weight: 700; }
            QLabel#selectionSummary { color: #718198; font-size: 11px; }
            QLabel#status { color: #65778d; font-size: 11px; }

            QLineEdit, QComboBox, QPlainTextEdit {
                background: #ffffff; color: #1b2a3e; border: 1px solid #d4deea;
                border-radius: 7px; padding: 7px 10px; min-height: 22px;
                selection-background-color: #2864a5; selection-color: #ffffff;
            }
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border: 1px solid #3979bd; }
            QComboBox QAbstractItemView {
                background: #ffffff; color: #1b2a3e; border: 1px solid #d4deea;
                selection-background-color: #2864a5; selection-color: #ffffff; outline: 0;
            }
            QTableWidget {
                background: #ffffff; alternate-background-color: #f7f9fc;
                color: #26364b; gridline-color: #edf1f6; border: 1px solid #e0e7ef;
                border-radius: 8px; selection-background-color: #e4effa; selection-color: #172b45;
            }
            QLineEdit#mappingDestination {
                background: transparent; border: none; border-radius: 0;
                padding: 0 10px; min-height: 30px;
            }
            QLineEdit#mappingDestination:focus { border: none; background: #ffffff; }
            QPushButton#mappingFillHandle {
                background: #eef3f8; color: #77899e; border: none; border-left: 1px solid #e0e7ef;
                border-radius: 0; padding: 0; min-height: 0;
            }
            QPushButton#mappingFillHandle:hover { background: #dfeaf5; color: #2864a5; }
            QFrame#mappingFillPreview {
                background: rgba(62, 153, 235, 55);
                border: 1px dashed #3986c8; border-radius: 3px;
            }
            QListWidget, QListView {
                background: #ffffff; alternate-background-color: #f8fafc; color: #26364b;
                border: 1px solid #e0e7ef; border-radius: 8px; padding: 4px;
                outline: none;
            }
            QListView:focus { border: 1px solid #e0e7ef; outline: none; }
            QListView::item:focus { outline: none; border: none; }
            QListWidget#mappingColumnList::item { padding: 0px; margin: 0px; }
            QListWidget::item, QListView::item { padding: 7px 9px; border-radius: 5px; }
            QListView#columnList::item { padding-top: 3px; padding-bottom: 3px; }
            QListWidget::item:selected, QListView::item:selected { background: #e6f0fb; color: #174d83; }
            QHeaderView::section {
                background: #f2f6fa; color: #425872; border: none;
                border-bottom: 1px solid #e0e7ef; padding: 9px 8px;
                font-weight: 650; text-align: left;
            }
            QCheckBox { color: #334a64; spacing: 7px; }
            QLineEdit#columnSearch { padding: 4px 9px; }
            QPushButton#compactColumnAction { padding: 4px 9px; min-height: 18px; }
            QPushButton#removeMappedColumn {
                background: transparent; color: #728197; border: 1px solid #dfe6ee;
                border-radius: 5px; padding: 2px 6px; min-height: 16px; font-size: 10px;
            }
            QPushButton#removeMappedColumn:hover { color: #9c3434; background: #fff2f1; border-color: #edc9c6; }
            QSplitter::handle { background: #e8edf3; }

            QPushButton {
                background: #ffffff; border: 1px solid #d5dfeb; border-radius: 7px;
                color: #334a64; font-weight: 600; padding: 7px 12px; min-height: 22px;
            }
            QPushButton:hover { background: #f3f7fb; border-color: #b9c9da; }
            QPushButton:pressed { background: #eaf0f7; }
            QPushButton#primaryButton {
                background: #2864a5; border: 1px solid #2864a5; color: #ffffff;
                padding: 8px 16px;
            }
            QPushButton#primaryButton:hover { background: #20578f; border-color: #20578f; }
            QPushButton:disabled { background: #e5eaf0; color: #98a5b4; border-color: #e5eaf0; }

            QFrame#footer { background: #ffffff; border: none; border-top: 1px solid #dfe6ee; }
            QScrollBar#workspaceScrollTracker:vertical {
                background: #e3eaf2; width: 8px; margin: 0px; border: none;
            }
            QScrollBar#workspaceScrollTracker::handle:vertical {
                background: #4a89c5; min-height: 28px; border-radius: 4px;
            }
            QScrollBar#workspaceScrollTracker::handle:vertical:hover { background: #2864a5; }
            QScrollBar#workspaceScrollTracker::add-line:vertical,
            QScrollBar#workspaceScrollTracker::sub-line:vertical { height: 0px; border: none; }
            QScrollBar#workspaceScrollTracker::add-page:vertical,
            QScrollBar#workspaceScrollTracker::sub-page:vertical { background: transparent; }
            """
        )

    def _set_step_buttons(self) -> None:
        for step, button in enumerate(self.step_buttons):
            completed = step < self._current_step
            available = step == 0 or step <= self._max_reached_step
            button.setEnabled(available)
            button.setChecked(step == self._current_step)
            button.setProperty("current", step == self._current_step)
            button.setProperty("completed", completed)
            prefix = "✓" if completed else f"{step + 1:02d}"
            button.setText(f"{prefix}   {self.STEP_NAMES[step]}")
            button.style().unpolish(button)
            button.style().polish(button)

    def _activate_step(self, step: int) -> None:
        self._current_step = step
        heading, message = self.STEP_TITLES[step]
        self.step_kicker.setText(f"STEP {step + 1} OF {len(self.STEP_NAMES)}")
        self.workspace_heading.setText(heading)
        self.workspace_message.setText(message)
        self.inspection_stack.setCurrentIndex(step)
        self._sync_scroll_tracker(step)
        self._sync_welcome_animation()

        self.footer_back.setEnabled(step > 0)
        self.footer_back.setVisible(step > 0)
        self.footer_back.setText("Change dataset" if step == 1 else "Back")
        self.footer_primary.setVisible(step > 0)
        primary_labels = (
            "Open dataset",
            "Inspect selected columns",
            "Create mappings",
            "Review mappings",
            "Save processed dataset",
        )
        self.footer_primary.setText(primary_labels[step])
        if step == 3:
            self.footer_primary.setEnabled(self.mapping_editor.continue_button.isEnabled())
        else:
            self.footer_primary.setEnabled(True)
        if step == 1:
            self.content_layout.setContentsMargins(0, 12, 0, 8)
            self.content_layout.setSpacing(7)
        elif step == 3:
            self.content_layout.setContentsMargins(0, 8, 0, 6)
            self.content_layout.setSpacing(7)
            self.mapping_editor.splitter.setSizes(
                [160, max(500, self.inspection_stack.width() - 180)]
            )
        else:
            self.content_layout.setContentsMargins(0, 24, 0, 16)
            self.content_layout.setSpacing(12)
        self._set_step_buttons()

    def _navigate_to_step(self, step: int) -> None:
        if step == 0:
            self._choose_dataset()
            self._set_step_buttons()
            return
        if step > self._max_reached_step:
            return
        if step == 1:
            self._show_column_selection()
        elif step == 2:
            self._show_value_viewer()
        elif step == 3:
            self._show_mapping_editor()
        elif step == 4:
            self._show_mapping_preview()

    def _continue_from_footer(self) -> None:
        if self._current_step == 0:
            self._choose_dataset()
        elif self._current_step == 1:
            self._inspect_selected_columns()
        elif self._current_step == 2:
            self._show_mapping_editor()
        elif self._current_step == 3:
            self.mapping_editor._validate()
            self.footer_primary.setEnabled(self.mapping_editor.continue_button.isEnabled())
            if self.mapping_editor.continue_button.isEnabled():
                self._show_mapping_preview()
        elif self._current_step == 4:
            self._save_processed_dataset()

    def _go_back(self) -> None:
        previous_step = self._current_step - 1
        if previous_step == 0:
            self._choose_dataset()
        elif previous_step == 1:
            self._show_column_selection()
        elif previous_step == 2:
            self._show_value_viewer()
        elif previous_step == 3:
            self._show_mapping_editor()

    def _sync_mapping_footer(self) -> None:
        if self._current_step == 3:
            self.footer_primary.setEnabled(self.mapping_editor.continue_button.isEnabled())

    def _run_processing(
        self,
        title: str,
        operation: Callable[[Callable[[int, str], None]], object],
        on_success: Callable[[object], None],
    ) -> None:
        """Run a dataset operation in a worker and keep the UI responsive."""
        if self._processing_worker is not None and self._processing_worker.isRunning():
            return

        dialog = ProcessingDialog(title, self)
        worker = ProcessingWorker(operation, self)
        self._processing_dialog = dialog
        self._processing_worker = worker
        worker.progress_changed.connect(dialog.set_progress)
        worker.succeeded.connect(
            lambda result: self._finish_processing(dialog, on_success, result)
        )
        worker.failed.connect(lambda error: self._fail_processing(dialog, error))
        worker.finished.connect(self._on_processing_worker_finished)
        # Let the modal progress view paint and its spinner tick before a worker
        # can finish and close the dialog, even for very small datasets.
        QTimer.singleShot(80, worker.start)
        dialog.exec()
        if self._processing_dialog is dialog:
            self._processing_dialog = None

    def _finish_processing(
        self,
        dialog: ProcessingDialog,
        on_success: Callable[[object], None],
        result: object,
    ) -> None:
        dialog.set_progress(100, "Complete")
        dialog.accept()
        on_success(result)

    def _fail_processing(self, dialog: ProcessingDialog, error: Exception) -> None:
        self.status.setText(str(error))
        dialog.reject()

    @Slot()
    def _on_processing_worker_finished(self) -> None:
        worker = self.sender()
        if not isinstance(worker, ProcessingWorker):
            return
        if self._processing_worker is worker:
            self._processing_worker = None
        worker.deleteLater()

    def _choose_dataset(self) -> None:
        """Open a supported local dataset and move to column selection."""
        initial_location = ""
        saved_path = str(self.settings.value("last_dataset_path", ""))
        if saved_path:
            previous_path = Path(saved_path)
            if previous_path.is_file():
                initial_location = str(previous_path)
            elif previous_path.parent.is_dir():
                initial_location = str(previous_path.parent)
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Open Dataset",
            initial_location,
            "Datasets (*.csv *.xlsx);;CSV files (*.csv);;Excel files (*.xlsx)",
        )
        if not file_name:
            return

        def load_operation(report: Callable[[int, str], None]) -> LoadedDataset:
            report(8, "Opening dataset…")
            dataset = load_dataset(file_name)
            report(92, "Preparing columns…")
            return dataset

        def finish_load(dataset: LoadedDataset) -> None:
            self.dataset = dataset
            self.settings.setValue("last_dataset_path", str(dataset.path))
            self.settings.sync()
            self._mapping_initialized = False
            self._max_reached_step = 1
            self.dataset_context.setText(
                f"{dataset.path.name}   ·   {dataset.row_count:,} rows × "
                f"{dataset.column_count:,} columns   ·   Local dataset"
            )
            self.dataset_info.setText(
                f"File: {dataset.path.name}\n"
                f"Rows: {dataset.row_count:,}\n"
                f"Columns: {dataset.column_count:,}"
            )
            self.column_selector.set_columns(dataset.frame.columns.tolist())
            self._show_column_selection()

        self._run_processing("Loading dataset", load_operation, finish_load)

    def _inspect_selected_columns(self) -> None:
        """Inspect only selected columns without altering the loaded frame."""
        if self.dataset is None:
            return
        selected_columns = self.column_selector.selected_columns()
        if not selected_columns:
            self.status.setText("Select at least one column before inspecting values.")
            return

        frame = self.dataset.frame

        def inspect_operation(
            report: Callable[[int, str], None],
        ) -> dict[str, list[ValueFrequency]]:
            values_by_column: dict[str, list[ValueFrequency]] = {}
            total = len(selected_columns)
            report(0, "Preparing selected columns…")
            for index, column in enumerate(selected_columns, start=1):
                values_by_column[column] = inspect_unique_values(frame[column])
                percent = round(index * 95 / total)
                report(percent, f"Inspecting column {index} of {total}…")
            return values_by_column

        def finish_inspection(values_by_column: dict[str, list[ValueFrequency]]) -> None:
            self.value_viewer.set_values(values_by_column)
            self._mapping_initialized = False
            self._max_reached_step = 2
            self.status.setText("Values and frequencies were calculated locally.")
            self._activate_step(2)

        self._run_processing("Inspecting values", inspect_operation, finish_inspection)

    def _show_column_selection(self) -> None:
        self.status.setText("Select columns to inspect locally.")
        self._activate_step(1)

    def _show_mapping_editor(self) -> None:
        if not self._mapping_initialized:
            self.mapping_editor.set_values(self.value_viewer._values_by_column)
            self._mapping_initialized = True
        self._max_reached_step = max(self._max_reached_step, 3)
        self.status.setText("Create and validate mappings locally before previewing.")
        self._activate_step(3)

    def _show_value_viewer(self) -> None:
        self.status.setText("Review values before creating mappings.")
        self._activate_step(2)

    def _show_mapping_preview(self) -> None:
        self.mapping_preview.set_mappings(
            self.mapping_editor.mappings(),
            source_file=self.dataset.path.name if self.dataset else "dataset",
            comments=self.mapping_editor.comments(),
        )
        self._max_reached_step = max(self._max_reached_step, 4)
        self.status.setText("Mappings are ready to review before processing.")
        self._activate_step(4)

    def _show_mapping_editor_from_preview(self) -> None:
        self._show_mapping_editor()

    def _save_processed_dataset(self) -> None:
        """Apply validated rules to a copy and ask where to save that copy."""
        if self.dataset is None:
            return
        warning = QMessageBox(self)
        warning.setIcon(QMessageBox.Icon.Warning)
        warning.setWindowTitle("Save processed dataset")
        warning.setText("The processed dataset will be saved without its mapping rules.")
        warning.setInformativeText(
            "To keep a reproducible record of your recoding, save or copy the mapping rules as JSON or Markdown from the review screen before continuing."
        )
        warning.setStandardButtons(
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes
        )
        warning.button(QMessageBox.StandardButton.Yes).setText("Continue")
        warning.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if warning.exec() != QMessageBox.StandardButton.Yes:
            return
        source = self.dataset.path
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Save Processed Dataset",
            str(source.with_name(f"{source.stem}_recoded{source.suffix}")),
            "CSV files (*.csv);;Excel files (*.xlsx)",
        )
        if not file_name:
            return
        output_path = Path(file_name)
        if not output_path.suffix:
            output_path = output_path.with_suffix(source.suffix)
        frame = self.dataset.frame
        mappings = self.mapping_editor.mappings()

        def save_operation(report: Callable[[int, str], None]) -> tuple[Path, int, int]:
            report(2, "Preparing a processed copy…")

            def mapping_progress(percent: int) -> None:
                report(5 + round(percent * 0.74), "Applying recoding rules…")

            result = apply_mappings(
                frame,
                mappings,
                progress_callback=mapping_progress,
            )
            report(82, "Writing processed dataset…")
            saved_path = export_processed_dataset(result.frame, source, output_path)
            return saved_path, result.affected_cells, len(result.affected_columns)

        def finish_save(result: tuple[Path, int, int]) -> None:
            saved_path, affected_cells, affected_columns = result
            self.status.setText(
                f"Saved {affected_cells:,} changed cell(s) across "
                f"{affected_columns:,} column(s) to {saved_path.name}."
            )

        self._run_processing("Saving processed dataset", save_operation, finish_save)

