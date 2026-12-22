"""Tests for local dataset loading."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.data.dataset_loader import load_dataset
from app.data.errors import DatasetLoadError


class DatasetLoaderTests(unittest.TestCase):
    def test_loads_a_comma_separated_csv(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            file_path = Path(temporary_directory) / "survey.csv"
            file_path.write_text("sex,education\nFemale,BSc\nMale,MSc\n", encoding="utf-8")

            dataset = load_dataset(file_path)

        self.assertEqual(dataset.row_count, 2)
        self.assertEqual(dataset.column_count, 2)
        self.assertEqual(dataset.frame.columns.tolist(), ["sex", "education"])
        self.assertEqual(dataset.frame.iloc[0, 0], "Female")

    def test_rejects_an_unsupported_file_type(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            file_path = Path(temporary_directory) / "notes.txt"
            file_path.write_text("not a dataset", encoding="utf-8")

            with self.assertRaises(DatasetLoadError):
                load_dataset(file_path)


if __name__ == "__main__":
    unittest.main()

