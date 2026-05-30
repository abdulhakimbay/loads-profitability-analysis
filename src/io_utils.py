from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd


OPTIONAL_EXTERNAL_COLUMNS = [
    "id",
    "posted_at",
    "page_idx",
    "run_id",
    "source",
    "created_at",
    "pickup_scheduled_at",
    "pickup_scheduled_ends_at",
    "pickup_date_type",
    "delivery_scheduled_at",
    "delivery_scheduled_ends_at",
    "delivery_date_type",
]


def validate_input_file(path: str | Path) -> Path:
    input_path = Path(path)
    if not input_path.exists():
        raise FileNotFoundError(f"Input CSV file not found: {input_path}")
    return input_path


def read_csv_header(path: str | Path) -> list[str]:
    return list(pd.read_csv(path, nrows=0).columns)


def validate_required_columns(header: list[str], required_columns: list[str]) -> None:
    missing = [column for column in required_columns if column not in header]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")


def build_usecols(
    header: list[str],
    required_columns: list[str],
    extra_columns: list[str] | None = None,
) -> list[str]:
    requested = list(dict.fromkeys(required_columns + OPTIONAL_EXTERNAL_COLUMNS + (extra_columns or [])))
    return [column for column in requested if column in header]


def iter_csv_chunks(
    path: str | Path,
    chunksize: int,
    usecols: list[str],
) -> Iterable[tuple[int, pd.DataFrame]]:
    reader = pd.read_csv(
        path,
        chunksize=chunksize,
        usecols=usecols,
        low_memory=False,
    )
    for index, chunk in enumerate(reader, start=1):
        yield index, chunk
