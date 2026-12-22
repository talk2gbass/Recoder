"""Tests for explicit, non-destructive mapping validation."""

import unittest

from app.mapping.models import MappingEntry, coerce_recoded_value, validate_mappings


class MappingModelTests(unittest.TestCase):
    def test_empty_destination_is_unfinished_not_blank(self) -> None:
        validation = validate_mappings(
            {"sex": [MappingEntry("Male", "Male", "")]}
        )

        self.assertFalse(validation.is_valid)
        self.assertEqual(validation.unmapped_count, 1)

    def test_explicit_blank_mapping_is_complete(self) -> None:
        entry = MappingEntry("Unknown", "Unknown", "", convert_to_blank=True)
        validation = validate_mappings({"response": [entry]})

        self.assertTrue(validation.is_valid)
        self.assertIsNone(entry.output_value)

    def test_recoded_numbers_keep_numeric_type_but_leading_zero_codes_remain_text(self) -> None:
        self.assertEqual(coerce_recoded_value("1"), 1)
        self.assertEqual(coerce_recoded_value("1.5"), 1.5)
        self.assertEqual(coerce_recoded_value("Male"), "Male")
        self.assertEqual(coerce_recoded_value("001"), "001")

