"""Tests for copy/save exports that never include dataset records."""

import json
import unittest

from app.data.value_inspector import ValueFrequency
from app.utils.value_export import to_json, to_markdown


class ValueExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.values = {
            "sex": [
                ValueFrequency("Female", "Female", 12, False),
                ValueFrequency("", "[BLANK]", 2, True),
            ]
        }

    def test_markdown_contains_categories_not_dataset_rows(self) -> None:
        exported = to_markdown(self.values)
        self.assertIn("## sex", exported)
        self.assertIn("- Female (12)", exported)
        self.assertIn("- [BLANK] (2)", exported)

    def test_json_is_structured_and_excludes_rows(self) -> None:
        exported = json.loads(to_json(self.values))
        self.assertEqual(exported["sex"]["Female"], 12)
        self.assertEqual(exported["sex"]["[BLANK]"], 2)
        self.assertNotIn("is_blank", json.dumps(exported))

    def test_names_only_json_omits_unique_values(self) -> None:
        exported = json.loads(to_json(self.values, include_values=False))
        self.assertEqual(exported["columns"], ["sex"])

    def test_names_only_markdown_omits_categories(self) -> None:
        exported = to_markdown(self.values, include_values=False)
        self.assertIn("- `sex`", exported)
        self.assertNotIn("Female", exported)

