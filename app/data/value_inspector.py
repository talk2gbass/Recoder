"""Local inspection of distinct values without changing dataset contents."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

import pandas as pd

BLANK_DISPLAY = "[BLANK]"
_BLANK_KEY = object()


@dataclass(frozen=True)
class ValueFrequency:
    """One distinct original value and its occurrence count."""

    value: Any
    display_value: str
    count: int
    is_blank: bool


def inspect_unique_values(series: pd.Series, *, sort_by: str = "alphabetical") -> list[ValueFrequency]:
    """Return local unique values, preserving textual missing-value labels."""
    counts: Counter[object] = Counter()
    originals: dict[object, Any] = {}

    for value in series:
        key = _BLANK_KEY if _is_blank(value) else value
        counts[key] += 1
        originals.setdefault(key, value)

    values = [
        ValueFrequency(
            value=originals[key],
            display_value=BLANK_DISPLAY if key is _BLANK_KEY else str(originals[key]),
            count=count,
            is_blank=key is _BLANK_KEY,
        )
        for key, count in counts.items()
    ]

    if sort_by == "frequency":
        return sorted(values, key=lambda item: (-item.count, item.display_value.casefold()))
    return sorted(values, key=lambda item: item.display_value.casefold())


def _is_blank(value: Any) -> bool:
    """Identify actual empty/missing cells, never missing-looking text labels."""
    if value is None or (isinstance(value, str) and value == ""):
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False

