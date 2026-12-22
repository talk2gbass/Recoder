"""Tests for fast, explicit column selection."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication

from app.ui.column_selector import ColumnSelector


class ColumnSelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_select_and_deselect_all_columns(self) -> None:
        selector = ColumnSelector()
        selector.set_columns(["sex", "education", "income"])

        selector.select_all()
        self.assertEqual(selector.selected_columns(), ["sex", "education", "income"])

        selector.deselect_all()
        self.assertEqual(selector.selected_columns(), [])

    def test_search_filters_the_visible_column_list(self) -> None:
        selector = ColumnSelector()
        selector.set_columns(["sex", "education", "income"])
        selector.search_input.setText("edu")

        self.assertEqual(selector.column_list.model().rowCount(), 1)

