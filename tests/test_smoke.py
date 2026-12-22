"""Smoke tests for the Recoder application shell."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow


class MainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_window_has_expected_title(self) -> None:
        window = MainWindow()
        self.assertEqual(window.windowTitle(), "Recoder")
        self.assertGreaterEqual(window.minimumWidth(), 640)


if __name__ == "__main__":
    unittest.main()

