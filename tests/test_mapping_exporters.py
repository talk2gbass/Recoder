"""Tests for reproducible mapping exports."""

import json
import unittest

from app.mapping.exporters import mapping_to_json, mapping_to_markdown
from app.mapping.models import MappingEntry


class MappingExporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mappings = {
            "sex": [
                MappingEntry("Male", "Male", "M"),
                MappingEntry("", "[BLANK]", "", convert_to_blank=True, source_is_blank=True),
            ]
        }

    @staticmethod
    def _column(exported: dict, name: str) -> dict:
        return next(column for column in exported["mappings"] if column["column"] == name)

    def test_json_has_reproducible_column_rules(self) -> None:
        exported = json.loads(mapping_to_json(self.mappings, source_file="survey.csv"))
        self.assertEqual(exported["source_file"], "survey.csv")
        column = self._column(exported, "sex")
        self.assertEqual(column["rules"][0]["original_value"], "Male")
        self.assertEqual(column["rules"][0]["recoded_value"], "M")
        self.assertIsNone(column["rules"][1]["original_value"])
        self.assertIsNone(column["rules"][1]["recoded_value"])
        self.assertIsNone(column["comment"])
        self.assertNotIn("mapping_format_version", exported)
        self.assertNotIn("blank_sentinel", exported)

    def test_markdown_has_human_readable_mapping_table(self) -> None:
        exported = mapping_to_markdown(self.mappings, source_file="survey.csv")
        self.assertIn("## Column: `sex`", exported)
        self.assertIn("| Male | M |", exported)
        self.assertIn("| [BLANK] | [BLANK] |", exported)

    def test_numeric_recodes_are_exported_as_json_numbers(self) -> None:
        exported = json.loads(
            mapping_to_json({"sex": [MappingEntry("Male", "Male", "1")]}, source_file="survey.csv")
        )
        column = self._column(exported, "sex")
        self.assertEqual(column["rules"][0]["recoded_value"], 1)

