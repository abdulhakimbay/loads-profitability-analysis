from __future__ import annotations

from typing import Any

import pandas as pd

from .features import VALID_US_STATE_CODES


NUMERIC_COLUMNS = [
    "id",
    "page_idx",
    "price_load",
    "distance_meters",
    "price_per_km",
    "vehicle_count",
    "carrier_opened_count",
    "vehicle_year",
    "vehicles_count_in_json",
]

BOOLEAN_COLUMNS = [
    "is_inoperable",
    "requires_enclosed_trailer",
    "has_inoperable_vehicle",
    "requires_enclosed_any",
    "can_book",
    "can_request",
    "is_approved_by_shipper",
    "is_ach_payment_required",
    "is_certificate_required",
    "is_search_along_route",
    "hide_vehicle_info",
    "is_posted_to_private_loadboard",
    "is_restricted",
]


def coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    for column in NUMERIC_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    for column in BOOLEAN_COLUMNS:
        if column in df.columns:
            df[column] = df[column].astype("boolean")

    for column in df.select_dtypes(include="object").columns:
        df[column] = df[column].replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    return df


def drop_full_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    before = len(df)
    df = df.drop_duplicates()
    return df, before - len(df)


def _add_completeness_score(df: pd.DataFrame) -> pd.DataFrame:
    df["_completeness"] = df.notna().sum(axis=1)
    return df


def _snapshot_key_column(df: pd.DataFrame) -> str:
    return "snapshot_id" if "snapshot_id" in df.columns else "captured_at_ct"


def dedupe_snapshot_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    if df.empty:
        return df, 0

    before = len(df)
    df = _add_completeness_score(df)
    snapshot_key = _snapshot_key_column(df)
    sort_columns = ["load_id", snapshot_key, "_completeness"]
    if "id" in df.columns:
        sort_columns.append("id")
    df = df.sort_values(sort_columns)
    df = df.drop_duplicates(subset=["load_id", snapshot_key], keep="last")
    df = df.drop(columns="_completeness")
    return df, before - len(df)


def _state_quality_masks(series: pd.Series) -> dict[str, pd.Series]:
    normalized = series.astype("string").str.strip().str.upper()
    missing = series.isna() | normalized.isin(["", "<NA>"])
    two_letter = normalized.str.fullmatch(r"[A-Z]{2}", na=False)
    valid_us = normalized.isin(VALID_US_STATE_CODES)
    invalid = ~missing & ~two_letter
    non_us = ~missing & two_letter & ~valid_us
    return {
        "missing": missing,
        "invalid": invalid,
        "non_us": non_us,
        "valid_us": valid_us,
    }


def clean_snapshot_chunk(
    df: pd.DataFrame,
    min_vehicle_count: int,
    max_vehicle_count: int,
) -> tuple[pd.DataFrame, dict[str, int]]:
    blank_load_id = df["load_id"].astype("string").str.strip().isin(["", "<NA>"])
    missing_load_id = df["load_id"].isna() | blank_load_id
    missing_captured_at = df["captured_at"].isna()
    missing_price = df["price_load"].isna()
    invalid_price = df["price_load"].notna() & (df["price_load"] <= 0)
    missing_distance = df["distance_meters"].isna()
    invalid_distance = df["distance_meters"].notna() & (df["distance_meters"] <= 0)
    pickup_state_masks = _state_quality_masks(df["pickup_state"])
    delivery_state_masks = _state_quality_masks(df["delivery_state"])
    missing_pickup_state = pickup_state_masks["missing"]
    missing_delivery_state = delivery_state_masks["missing"]
    invalid_pickup_state = pickup_state_masks["invalid"]
    invalid_delivery_state = delivery_state_masks["invalid"]
    non_us_pickup_state = pickup_state_masks["non_us"]
    non_us_delivery_state = delivery_state_masks["non_us"]
    invalid_vehicle_count = df["vehicle_count"].isna() | ~df["vehicle_count"].isin(
        list(range(min_vehicle_count, max_vehicle_count + 1))
    )

    invalid_mask = (
        missing_load_id
        | missing_captured_at
        | missing_price
        | invalid_price
        | missing_distance
        | invalid_distance
        | missing_pickup_state
        | missing_delivery_state
        | invalid_pickup_state
        | invalid_delivery_state
        | non_us_pickup_state
        | non_us_delivery_state
        | invalid_vehicle_count
    )

    counters = {
        "missing_load_id_count": int(missing_load_id.sum()),
        "missing_captured_at_count": int(missing_captured_at.sum()),
        "missing_price_count": int(missing_price.sum()),
        "invalid_price_count": int(invalid_price.sum()),
        "missing_distance_count": int(missing_distance.sum()),
        "invalid_distance_count": int(invalid_distance.sum()),
        "missing_pickup_state_count": int(missing_pickup_state.sum()),
        "missing_delivery_state_count": int(missing_delivery_state.sum()),
        "invalid_pickup_state_count": int(invalid_pickup_state.sum()),
        "non_us_pickup_state_count": int(non_us_pickup_state.sum()),
        "invalid_delivery_state_count": int(invalid_delivery_state.sum()),
        "non_us_delivery_state_count": int(non_us_delivery_state.sum()),
        "invalid_vehicle_count_count": int(invalid_vehicle_count.sum()),
    }
    return df.loc[~invalid_mask].copy(), counters


def merge_counters(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        base[key] = base.get(key, 0) + value
    return base
