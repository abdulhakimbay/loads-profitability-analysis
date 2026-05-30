from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

from .cleaning import clean_snapshot_chunk, coerce_types, dedupe_snapshot_rows, drop_full_duplicates, merge_counters
from .features import add_feature_columns, flag_profitability_outliers
from .io_utils import build_usecols, iter_csv_chunks, read_csv_header, validate_input_file, validate_required_columns
from .json_parser import parse_raw_json
from .utils import ensure_parent, iso_or_none, log


def _build_required_columns(config: dict) -> list[str]:
    return [
        config["columns"]["load_id"],
        config["columns"]["captured_at"],
        config["columns"]["raw_json"],
    ]


def _standardize_external_columns(chunk: pd.DataFrame, config: dict) -> pd.DataFrame:
    rename_map = {
        config["columns"]["load_id"]: "load_id",
        config["columns"]["captured_at"]: "captured_at",
        config["columns"]["raw_json"]: "raw_json",
    }
    posted_at_column = config["columns"].get("posted_at")
    if posted_at_column and posted_at_column in chunk.columns:
        rename_map[posted_at_column] = "posted_at"
    return chunk.rename(columns=rename_map)


def _parse_chunk_json(chunk: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    parsed_rows = [parse_raw_json(value) for value in chunk["raw_json"]]
    valid_mask = [row is not None for row in parsed_rows]
    errors = len(valid_mask) - sum(valid_mask)
    if not any(valid_mask):
        return chunk.iloc[0:0].copy(), errors

    parsed_df = pd.DataFrame([row for row in parsed_rows if row is not None])
    kept_chunk = chunk.loc[valid_mask].reset_index(drop=True)
    kept_chunk = pd.concat([kept_chunk, parsed_df], axis=1)
    return kept_chunk, errors


def _save_chunk(df: pd.DataFrame, path: Path) -> None:
    ensure_parent(path)
    df.to_parquet(path, index=False)


def _finalize_summary(df: pd.DataFrame, counters: dict[str, int], quantiles: dict[str, float | None]) -> dict:
    summary = dict(counters)
    summary.update(quantiles)
    snapshot_key = "snapshot_id" if "snapshot_id" in df.columns else "captured_at_ct"
    run_id_unique_count = 0
    if "run_id" in df.columns:
        run_id_unique_count = int(df["run_id"].dropna().nunique())
    captured_hour_unique_count = 0
    if "snapshot_at_ct" in df.columns:
        captured_hour_unique_count = int(df["snapshot_at_ct"].nunique())
    snapshot_id_unique_count = int(df[snapshot_key].nunique()) if not df.empty else 0
    summary.update(
        {
            "processed_rows_total": int(len(df)),
            "removed_rows_total": int(summary["raw_rows_total"] - len(df)),
            "unique_loads_total": int(df["load_id"].nunique()) if not df.empty else 0,
            "date_min": iso_or_none(df["snapshot_at_ct"].min()) if not df.empty else None,
            "date_max": iso_or_none(df["snapshot_at_ct"].max()) if not df.empty else None,
            "snapshots_count": snapshot_id_unique_count,
            "run_id_unique_count": run_id_unique_count,
            "captured_hour_unique_count": captured_hour_unique_count,
            "snapshot_id_unique_count": snapshot_id_unique_count,
            "outliers_count": int(df["is_profitability_outlier"].sum()) if "is_profitability_outlier" in df.columns else 0,
        }
    )
    return summary


def prepare_data(config: dict) -> pd.DataFrame:
    raw_path = validate_input_file(config["paths"]["raw_path"])
    required_columns = _build_required_columns(config)
    header = read_csv_header(raw_path)
    validate_required_columns(header, required_columns)
    usecols = build_usecols(header, required_columns, extra_columns=[config["columns"].get("posted_at")])

    log(f"Project: {config['project']['name']}")
    log(f"Reading CSV: {config['input']['raw_path']}")
    log(f"Chunksize: {config['input']['chunksize']}")

    chunk_dir = Path(config["paths"]["processed_snapshot_path"]).parent / "_snapshot_chunks"
    if chunk_dir.exists():
        shutil.rmtree(chunk_dir)
    chunk_dir.mkdir(parents=True, exist_ok=True)

    counters = {
        "raw_rows_total": 0,
        "json_parse_errors": 0,
        "missing_load_id_count": 0,
        "missing_captured_at_count": 0,
        "missing_price_count": 0,
        "invalid_price_count": 0,
        "missing_distance_count": 0,
        "invalid_distance_count": 0,
        "missing_pickup_state_count": 0,
        "missing_delivery_state_count": 0,
        "invalid_pickup_state_count": 0,
        "non_us_pickup_state_count": 0,
        "invalid_delivery_state_count": 0,
        "non_us_delivery_state_count": 0,
        "invalid_vehicle_count_count": 0,
        "duplicates_removed_count": 0,
    }

    saved_chunks: list[Path] = []

    for chunk_number, raw_chunk in iter_csv_chunks(raw_path, config["input"]["chunksize"], usecols):
        chunk = _standardize_external_columns(raw_chunk, config)
        counters["raw_rows_total"] += len(chunk)
        log(f"Processing chunk {chunk_number}...")

        chunk, json_errors = _parse_chunk_json(chunk)
        counters["json_parse_errors"] += json_errors
        if chunk.empty:
            log(f"Raw rows: {len(raw_chunk)}, kept rows: 0")
            continue

        chunk = chunk.drop(columns=["raw_json"], errors="ignore")
        chunk = coerce_types(chunk)
        chunk = add_feature_columns(chunk, config["input"]["timezone"])

        chunk, full_duplicates_removed = drop_full_duplicates(chunk)
        counters["duplicates_removed_count"] += full_duplicates_removed

        chunk, quality_counters = clean_snapshot_chunk(
            chunk,
            min_vehicle_count=config["processing"]["min_vehicle_count"],
            max_vehicle_count=config["processing"]["max_vehicle_count"],
        )
        merge_counters(counters, quality_counters)

        chunk, technical_duplicates_removed = dedupe_snapshot_rows(chunk)
        counters["duplicates_removed_count"] += technical_duplicates_removed

        if chunk.empty:
            log(f"Raw rows: {len(raw_chunk)}, kept rows: 0")
            continue

        chunk_path = chunk_dir / f"snapshot_chunk_{chunk_number:05d}.parquet"
        _save_chunk(chunk, chunk_path)
        saved_chunks.append(chunk_path)
        log(f"Raw rows: {len(raw_chunk)}, kept rows: {len(chunk)}")

    if not saved_chunks:
        raise ValueError("No valid rows left after cleaning. Check input data and filters.")

    combined = pd.concat((pd.read_parquet(path) for path in saved_chunks), ignore_index=True)
    combined, global_full_duplicates_removed = drop_full_duplicates(combined)
    counters["duplicates_removed_count"] += global_full_duplicates_removed
    combined, global_technical_duplicates_removed = dedupe_snapshot_rows(combined)
    counters["duplicates_removed_count"] += global_technical_duplicates_removed

    combined = combined.sort_values(["snapshot_at_ct", "load_id"]).reset_index(drop=True)
    combined, quantiles = flag_profitability_outliers(
        combined,
        lower_quantile=config["processing"]["outlier_lower_quantile"],
        upper_quantile=config["processing"]["outlier_upper_quantile"],
    )

    if combined.empty:
        raise ValueError("No valid rows left after cleaning. Check input data and filters.")

    snapshot_path = ensure_parent(config["paths"]["processed_snapshot_path"])
    combined.to_parquet(snapshot_path, index=False)

    summary = _finalize_summary(combined, counters, quantiles)
    summary_path = ensure_parent(config["paths"]["data_quality_summary_path"])
    with summary_path.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    sample_path = ensure_parent(config["paths"]["sample_path"])
    combined.head(1000).to_csv(sample_path, index=False)

    shutil.rmtree(chunk_dir, ignore_errors=True)

    log(f"Total raw rows: {summary['raw_rows_total']}")
    log(f"Processed rows: {summary['processed_rows_total']}")
    log(f"Unique loads: {summary['unique_loads_total']}")
    log(f"JSON parse errors: {summary['json_parse_errors']}")
    log(f"Duplicates removed: {summary['duplicates_removed_count']}")
    log(f"Saved snapshot parquet: {config['input']['processed_snapshot_path']}")
    return combined
