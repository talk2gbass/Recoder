"""Local CSV and XLSX dataset loading service."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.data.errors import DatasetLoadError

SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}


@dataclass(frozen=True)
class LoadedDataset:
    """A locally loaded dataset and the summary needed by the UI."""

    path: Path
    frame: pd.DataFrame

    @property
    def row_count(self) -> int:
        return len(self.frame.index)

    @property
    def column_count(self) -> int:
        return len(self.frame.columns)


def load_dataset(path: str | Path) -> LoadedDataset:
    """Load a CSV or XLSX file without altering its source file."""
    dataset_path = Path(path)

    if not dataset_path.is_file():
        raise DatasetLoadError("The selected file could not be found.")

    extension = dataset_path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DatasetLoadError("Choose a CSV or XLSX dataset.")

    try:
        if extension == ".csv":
            frame = _read_csv(dataset_path)
        else:
            frame = pd.read_excel(
                dataset_path, engine="openpyxl", keep_default_na=False
            )
    except UnicodeDecodeError as error:
        raise DatasetLoadError(
            "This CSV could not be decoded. Try saving it as UTF-8 or Windows-1252."
        ) from error
    except pd.errors.EmptyDataError as error:
        raise DatasetLoadError("This dataset is empty.") from error
    except (pd.errors.ParserError, ValueError) as error:
        raise DatasetLoadError(
            "This dataset could not be read. Check that it is a valid CSV or XLSX file."
        ) from error
    except OSError as error:
        raise DatasetLoadError("Unable to open this file.") from error

    if frame.columns.empty:
        raise DatasetLoadError("This dataset has no column headers.")

    return LoadedDataset(path=dataset_path, frame=frame)


def _read_csv(path: Path) -> pd.DataFrame:
    """Read common CSV encodings and let pandas infer the delimiter."""
    decoding_errors: list[UnicodeDecodeError] = []
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return pd.read_csv(
                path,
                encoding=encoding,
                sep=None,
                engine="python",
                keep_default_na=False,
            )
        except UnicodeDecodeError as error:
            decoding_errors.append(error)

    raise decoding_errors[-1]

