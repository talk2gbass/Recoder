"""Tests for safe, deterministic processing and non-overwrite exports."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from app.mapping.models import MappingEntry
from app.mapping.processor import MappingProcessingError, apply_mappings, export_processed_dataset


class MappingProcessorTests(unittest.TestCase):
    def test_processing_preserves_source_and_unselected_columns(self) -> None:
        source = pd.DataFrame({"sex": ["male", "Female", ""], "age": [20, 30, 40]})
        result = apply_mappings(
            source,
            {"sex": [
                MappingEntry("male", "male", "Male"),
                MappingEntry("Female", "Female", "F"),
                MappingEntry("", "[BLANK]", "", convert_to_blank=True, source_is_blank=True),
            ]},
        )

        self.assertEqual(source["sex"].tolist(), ["male", "Female", ""])
        self.assertEqual(result.frame["sex"].tolist()[:2], ["Male", "F"])
        self.assertTrue(pd.isna(result.frame["sex"].iloc[2]))
        self.assertEqual(result.frame["age"].tolist(), [20, 30, 40])
        self.assertEqual(result.affected_cells, 3)

    def test_export_refuses_source_overwrite(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "survey.csv"
            source.write_text("sex\nmale\n", encoding="utf-8")
            with self.assertRaises(MappingProcessingError):
                export_processed_dataset(pd.DataFrame({"sex": ["Male"]}), source, source)

