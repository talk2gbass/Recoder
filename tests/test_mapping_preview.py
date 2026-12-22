"""Tests for displaying typed mapping values without changing their type elsewhere."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.mapping.models import MappingEntry
from app.ui.mapping_preview import MappingPreview


class MappingPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_numeric_recoded_value_is_visible_in_preview(self) -> None:
        preview = MappingPreview()
        preview.set_mappings(
            {"sex": [MappingEntry("Male", "Male", "1")]},
            source_file="survey.csv",
        )
        self.assertEqual(preview.table.item(0, 2).text(), "1")

