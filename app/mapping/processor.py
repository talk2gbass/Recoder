"""Deterministic local application and export of validated mapping rules."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.mapping.models import MappingEntry, validate_mappings


class MappingProcessingError(Exception):
    """Raised when a safe mapping operation cannot be completed."""


@dataclass(frozen=True)
class ProcessingResult:
    """A new dataframe plus a transparent record of what changed."""

    frame: pd.DataFrame
    affected_cells: int
    affected_columns: tuple[str, ...]


def apply_mappings(
    frame: pd.DataFrame,
    mappings: Mapping[str, Sequence[MappingEntry]],
    *,
    progress_callback: Callable[[int], None] | None = None,
) -> ProcessingResult:
    """Apply complete mappings to a copy, leaving the caller's frame untouched."""
    validation = validate_mappings(mappings)
    if not validation.is_valid:
        raise MappingProcessingError("Complete all mappings before processing the dataset.")

    processed = frame.copy(deep=True)
    affected_cells = 0
    affected_columns: list[str] = []
    total_rules = sum(len(entries) for entries in mappings.values())
    completed_rules = 0
    if progress_callback is not None:
        progress_callback(0)
    for column, entries in mappings.items():
        if column not in processed.columns:
            raise MappingProcessingError(f"Column '{column}' was not found in this dataset.")
        source = processed[column]
        output = source.copy()
        column_changes = 0
        for entry in entries:
            if entry.is_keep_original:
                completed_rules += 1
                if progress_callback is not None and total_rules:
                    progress_callback(round(completed_rules * 100 / total_rules))
                continue
            mask = _matching_mask(source, entry)
            count = int(mask.sum())
            if count:
                output.loc[mask] = pd.NA if entry.convert_to_blank else entry.output_value
                column_changes += count
            completed_rules += 1
            if progress_callback is not None and total_rules:
                progress_callback(round(completed_rules * 100 / total_rules))
        if column_changes:
            processed[column] = output
            affected_cells += column_changes
            affected_columns.append(column)

    if len(processed.index) != len(frame.index) or list(processed.columns) != list(frame.columns):
        raise MappingProcessingError("Processing changed dataset structure unexpectedly.")
    if progress_callback is not None:
        progress_callback(100)
    return ProcessingResult(processed, affected_cells, tuple(affected_columns))


def export_processed_dataset(frame: pd.DataFrame, source_path: str | Path, output_path: str | Path) -> Path:
    """Write a new CSV or XLSX and refuse to overwrite the original input."""
    source = Path(source_path).resolve()
    output = Path(output_path).resolve()
    if output == source:
        raise MappingProcessingError("Choose a new filename. The original dataset cannot be overwritten.")
    if output.suffix.lower() not in {".csv", ".xlsx"}:
        raise MappingProcessingError("Save the processed dataset as a CSV or XLSX file.")
    try:
        if output.suffix.lower() == ".csv":
            frame.to_csv(output, index=False)
        else:
            frame.to_excel(output, index=False, engine="openpyxl")
    except OSError as error:
        raise MappingProcessingError("Unable to save the processed dataset to that location.") from error
    return output


def _matching_mask(series: pd.Series, entry: MappingEntry) -> pd.Series:
    if entry.source_is_blank:
        equals_empty = series.eq("")
        return series.isna() | equals_empty.fillna(False)
    return series.eq(entry.source_value).fillna(False)

