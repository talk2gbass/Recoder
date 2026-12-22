"""Privacy-conscious exports of selected categorical values for external review."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from app.data.value_inspector import ValueFrequency


def to_markdown(
    values_by_column: Mapping[str, Sequence[ValueFrequency]], *, include_values: bool = True
) -> str:
    """Create a compact, paste-ready export of column names or categories."""
    if not include_values:
        lines = ["# Selected dataset columns", ""]
        lines.extend(f"- `{column}`" for column in values_by_column)
        return "\n".join(lines) + "\n"

    lines = [
        "# Selected dataset categories",
        "",
        "This export contains selected column names, unique values, and frequencies only.",
        "It does not contain dataset rows.",
    ]
    for column, values in values_by_column.items():
        lines.extend(["", f"## {column}"])
        lines.extend(f"- {item.display_value} ({item.count:,})" for item in values)
    return "\n".join(lines) + "\n"


def to_json(
    values_by_column: Mapping[str, Sequence[ValueFrequency]], *, include_values: bool = True
) -> str:
    """Create a portable export of column names or categories without dataset rows."""
    if not include_values:
        payload = {"columns": list(values_by_column)}
    else:
        payload = {
            column: {item.display_value: item.count for item in values}
            for column, values in values_by_column.items()
        }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

