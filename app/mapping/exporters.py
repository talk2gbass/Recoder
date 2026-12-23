"""Portable exports of explicit recoding rules, never dataset records."""

from __future__ import annotations

from datetime import date, datetime
import json
import math
from collections.abc import Mapping, Sequence

from app.mapping.models import MappingEntry

BLANK_LABEL = "[BLANK]"


def _json_scalar(value: object) -> str | int | float | bool | None:
    """Convert common pandas/NumPy scalars to portable JSON scalar values."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    scalar_item = getattr(value, "item", None)
    if callable(scalar_item):
        try:
            native_value = scalar_item()
        except (TypeError, ValueError):
            native_value = value
        if native_value is not value:
            return _json_scalar(native_value)
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    return str(value)


def mapping_to_json(
    mappings: Mapping[str, Sequence[MappingEntry]],
    *,
    source_file: str,
    comments: Mapping[str, str | None] | None = None,
) -> str:
    """Return column records with explicit values, comments, and recoding rules."""
    column_comments = comments or {}
    payload = {
        "source_file": source_file,
        "mappings": [
            {
                "column": column,
                "comment": column_comments.get(column),
                "unlisted_value_behavior": "keep_original",
                "rules": [
                    {
                        "original_value": (
                            None if entry.source_is_blank else _json_scalar(entry.source_value)
                        ),
                        "recoded_value": _json_scalar(entry.output_value),
                    }
                    for entry in entries
                    if not entry.is_keep_original
                ],
            }
            for column, entries in mappings.items()
            if any(not entry.is_keep_original for entry in entries)
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _markdown_cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "\n").replace("\n", "<br>")


def mapping_to_markdown(
    mappings: Mapping[str, Sequence[MappingEntry]],
    *,
    source_file: str,
    comments: Mapping[str, str | None] | None = None,
) -> str:
    """Return a readable, column-by-column mapping document."""
    column_comments = comments or {}
    mapped_columns = {
        column: [entry for entry in entries if not entry.is_keep_original]
        for column, entries in mappings.items()
        if any(not entry.is_keep_original for entry in entries)
    }
    lines = [
        "# Recoder Mapping",
        "",
        f"**Source file:** `{source_file}`",
        f"**Columns:** {len(mapped_columns):,}",
        "**Unlisted values:** Keep their original value.",
        "",
    ]
    for column, entries in mapped_columns.items():
        comment = column_comments.get(column)
        comment_text = "No comment provided." if comment is None else _markdown_cell(comment.strip())
        lines.extend(
            [
                f"## Column: `{_markdown_cell(column)}`",
                "",
                f"**Comment:** {comment_text or 'No comment provided.'}",
                "",
                "| Original value | Recoded value |",
                "| --- | --- |",
            ]
        )
        for entry in entries:
            destination = entry.output_value if entry.output_value is not None else BLANK_LABEL
            lines.append(
                f"| {_markdown_cell(entry.source_display)} | {_markdown_cell(str(destination))} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"

