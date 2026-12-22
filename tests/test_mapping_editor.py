"""Regression tests for saving drafts while changing mapping columns."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit

from app.data.value_inspector import ValueFrequency
from app.ui.mapping_editor import MappingEditor


class MappingEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_edits_remain_with_their_original_column(self) -> None:
        editor = MappingEditor()
        editor.set_values(
            {
                "sex": [ValueFrequency("Male", "Male", 3, False), ValueFrequency("Female", "Female", 2, False)],
                "education": [ValueFrequency("BSc", "BSc", 3, False), ValueFrequency("MSc", "MSc", 2, False)],
            }
        )

        first_field = editor.mapping_table.cellWidget(0, 2)
        self.assertIsInstance(first_field, QLineEdit)
        first_field.setText("M")
        editor.column_list.setCurrentRow(1)

        second_field = editor.mapping_table.cellWidget(0, 2)
        self.assertIsInstance(second_field, QLineEdit)
        self.assertEqual(second_field.text(), "")
        second_field.setText("1")
        editor.column_list.setCurrentRow(0)

        restored_field = editor.mapping_table.cellWidget(0, 2)
        self.assertIsInstance(restored_field, QLineEdit)
        self.assertEqual(restored_field.text(), "M")
        self.assertEqual(editor.mappings()["education"][0].destination, "1")

    def test_undo_and_redo_restore_mapping_edits(self) -> None:
        editor = MappingEditor()
        editor.set_values({"sex": [ValueFrequency("Male", "Male", 3, False)]})

        field = editor.mapping_table.cellWidget(0, 2)
        self.assertIsInstance(field, QLineEdit)
        field.setText("M")
        editor._change_destination(0, "M")
        self.assertEqual(editor.mappings()["sex"][0].destination, "M")
        self.assertTrue(editor.undo_button.isEnabled())

        editor._undo()
        self.assertEqual(editor.mappings()["sex"][0].destination, "")
        self.assertTrue(editor.redo_button.isEnabled())

        editor._redo()
        self.assertEqual(editor.mappings()["sex"][0].destination, "M")

