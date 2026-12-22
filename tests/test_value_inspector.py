"""Tests for preserving distinct original value labels during inspection."""

import unittest

import pandas as pd

from app.data.value_inspector import BLANK_DISPLAY, inspect_unique_values


class ValueInspectorTests(unittest.TestCase):
    def test_blank_and_missing_looking_text_remain_distinct(self) -> None:
        values = pd.Series(["", None, "NA", "N/A", "Unknown", "NA"])

        inspection = inspect_unique_values(values)
        counts = {item.display_value: item.count for item in inspection}

        self.assertEqual(counts[BLANK_DISPLAY], 2)
        self.assertEqual(counts["NA"], 2)
        self.assertEqual(counts["N/A"], 1)
        self.assertEqual(counts["Unknown"], 1)

    def test_frequency_sort_places_highest_count_first(self) -> None:
        inspection = inspect_unique_values(pd.Series(["b", "a", "b"]), sort_by="frequency")

        self.assertEqual([item.display_value for item in inspection], ["b", "a"])

