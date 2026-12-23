"""Explicit user-authored mapping records and validation."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class MappingEntry:
    """One source value and its explicit mapping state."""

    source_value: Any
    source_display: str
    destination: str
    convert_to_blank: bool = False
    source_is_blank: bool = False

    @property
    def is_complete(self) -> bool:
        return self.is_keep_original or self.convert_to_blank or bool(self.destination.strip())

    @property
    def is_keep_original(self) -> bool:
        """An empty replacement with no blank conversion is a pass-through value."""
        return not self.convert_to_blank and not self.destination.strip()

    @property
    def output_value(self) -> str | int | float | None:
        if self.convert_to_blank:
            return None
        if self.is_keep_original:
            return self.source_value
        return coerce_recoded_value(self.destination)


_NUMBER_PATTERN = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$")


def coerce_recoded_value(value: str) -> str | int | float:
    """Convert ordinary numeric entries to numbers while preserving text/code labels."""
    stripped = value.strip()
    if not _NUMBER_PATTERN.fullmatch(stripped):
        return stripped
    if "." in stripped or "e" in stripped.lower():
        return float(stripped)
    return int(stripped)


@dataclass(frozen=True)
class MappingValidation:
    """Non-destructive validation results for a mapping draft."""

    unmapped: Mapping[str, tuple[str, ...]]

    @property
    def is_valid(self) -> bool:
        return not self.unmapped

    @property
    def unmapped_count(self) -> int:
        return sum(len(values) for values in self.unmapped.values())


def validate_mappings(
    entries_by_column: Mapping[str, Sequence[MappingEntry]],
) -> MappingValidation:
    """Report unfinished mappings without changing any user input."""
    unmapped = {
        column: tuple(entry.source_display for entry in entries if not entry.is_complete)
        for column, entries in entries_by_column.items()
    }
    return MappingValidation(
        unmapped={column: values for column, values in unmapped.items() if values}
    )

