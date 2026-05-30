from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd


REGION_BY_STATE = {
    "CT": "Northeast",
    "ME": "Northeast",
    "MA": "Northeast",
    "NH": "Northeast",
    "RI": "Northeast",
    "VT": "Northeast",
    "NJ": "Northeast",
    "NY": "Northeast",
    "PA": "Northeast",
    "IL": "Midwest",
    "IN": "Midwest",
    "MI": "Midwest",
    "OH": "Midwest",
    "WI": "Midwest",
    "IA": "Midwest",
    "KS": "Midwest",
    "MN": "Midwest",
    "MO": "Midwest",
    "NE": "Midwest",
    "ND": "Midwest",
    "SD": "Midwest",
    "DE": "South",
    "FL": "South",
    "GA": "South",
    "MD": "South",
    "NC": "South",
    "SC": "South",
    "VA": "South",
    "DC": "South",
    "WV": "South",
    "AL": "South",
    "KY": "South",
    "MS": "South",
    "TN": "South",
    "AR": "South",
    "LA": "South",
    "OK": "South",
    "TX": "South",
    "AZ": "West",
    "CO": "West",
    "ID": "West",
    "MT": "West",
    "NV": "West",
    "NM": "West",
    "UT": "West",
    "WY": "West",
    "AK": "West",
    "CA": "West",
    "HI": "West",
    "OR": "West",
    "WA": "West",
}
VALID_US_STATES = set(REGION_BY_STATE)
VALID_US_STATE_CODES = VALID_US_STATES

TIME_COLUMNS = [
    "captured_at",
    "posted_at",
    "created_at",
    "pickup_scheduled_at",
    "pickup_scheduled_ends_at",
    "delivery_scheduled_at",
    "delivery_scheduled_ends_at",
    "load_created_at",
    "load_changed_at",
    "posted_to_loadboard_at",
    "unposted_at",
    "pickup_scheduled_at_json",
    "pickup_scheduled_ends_at_json",
    "delivery_scheduled_at_json",
    "delivery_scheduled_ends_at_json",
]


def to_datetime_utc(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", utc=True)


def _daypart_from_hour(hour: float) -> str | None:
    if pd.isna(hour):
        return None
    hour = int(hour)
    if 6 <= hour <= 11:
        return "Morning"
    if 12 <= hour <= 16:
        return "Afternoon"
    if 17 <= hour <= 21:
        return "Evening"
    return "Night"


def _join_lane(origin: pd.Series, destination: pd.Series) -> pd.Series:
    mask = origin.notna() & destination.notna()
    output = pd.Series(pd.NA, index=origin.index, dtype="object")
    output.loc[mask] = origin.loc[mask] + " -> " + destination.loc[mask]
    return output


def _normalize_state_columns(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    for column in columns:
        if column in df.columns:
            df[column] = (
                df[column]
                .astype("string")
                .str.strip()
                .str.upper()
                .replace({"<NA>": pd.NA, "": pd.NA})
            )
    return df


def add_feature_columns(df: pd.DataFrame, timezone_name: str) -> pd.DataFrame:
    for column in TIME_COLUMNS:
        if column in df.columns:
            df[column] = to_datetime_utc(df[column])

    df = _normalize_state_columns(df, ["pickup_state", "delivery_state"])
    df["is_valid_pickup_state"] = df["pickup_state"].isin(VALID_US_STATES)
    df["is_valid_delivery_state"] = df["delivery_state"].isin(VALID_US_STATES)
    df["is_us_scope"] = df["is_valid_pickup_state"] & df["is_valid_delivery_state"]

    df["distance_km"] = df["distance_meters"] / 1000.0
    df["route_miles"] = df["distance_meters"] / 1609.344
    df["profitability"] = df["price_load"] / df["route_miles"]
    df["price_per_km_calc"] = df["price_load"] / df["distance_km"]
    df["price_per_km_diff"] = df["price_per_km_calc"] - df["price_per_km"]

    df["captured_at_ct"] = df["captured_at"].dt.tz_convert(timezone_name)
    df["snapshot_at_ct"] = df["captured_at_ct"].dt.floor("h")
    df["captured_hour_ct"] = df["snapshot_at_ct"].dt.strftime("%Y-%m-%dT%H:00:00%z")

    if "run_id" in df.columns:
        df["run_id"] = (
            df["run_id"]
            .astype("string")
            .str.strip()
            .replace({"<NA>": pd.NA, "": pd.NA})
        )
        df["snapshot_id"] = df["run_id"].fillna(df["captured_hour_ct"])
        df["snapshot_id_source"] = np.where(df["run_id"].notna(), "run_id", "captured_at_hour")
    else:
        df["snapshot_id"] = df["captured_hour_ct"]
        df["snapshot_id_source"] = "captured_at_hour"

    df["snapshot_date"] = df["snapshot_at_ct"].dt.strftime("%Y-%m-%d")
    df["snapshot_hour"] = df["snapshot_at_ct"].dt.hour
    df["weekday"] = df["snapshot_at_ct"].dt.day_name()
    df["weekday_num"] = df["snapshot_at_ct"].dt.weekday
    df["daypart"] = df["snapshot_hour"].map(_daypart_from_hour)

    df["load_type"] = df["vehicle_count"].map({1: "1 car", 2: "2 cars", 3: "3 cars"})

    df["lane_state"] = _join_lane(df["pickup_state"], df["delivery_state"])
    df["lane_metro"] = _join_lane(df["pickup_metro_area"].astype("string"), df["delivery_metro_area"].astype("string"))
    pickup_city_state = df["pickup_city"].astype("string") + ", " + df["pickup_state"].astype("string")
    delivery_city_state = df["delivery_city"].astype("string") + ", " + df["delivery_state"].astype("string")
    df["lane_city"] = _join_lane(pickup_city_state, delivery_city_state)

    df["pickup_region"] = df["pickup_state"].map(REGION_BY_STATE)
    df["delivery_region"] = df["delivery_state"].map(REGION_BY_STATE)
    return df


def flag_profitability_outliers(
    df: pd.DataFrame,
    lower_quantile: float,
    upper_quantile: float,
) -> tuple[pd.DataFrame, dict[str, float | None]]:
    metrics = {
        "profitability_p01": None,
        "profitability_p50": None,
        "profitability_p99": None,
    }
    if df.empty or df["profitability"].dropna().empty:
        df["is_profitability_outlier"] = False
        return df, metrics

    profitability = df["profitability"].dropna()
    lower = float(profitability.quantile(lower_quantile))
    median = float(profitability.quantile(0.50))
    upper = float(profitability.quantile(upper_quantile))
    df["is_profitability_outlier"] = (df["profitability"] < lower) | (df["profitability"] > upper)
    metrics.update(
        {
            "profitability_p01": lower,
            "profitability_p50": median,
            "profitability_p99": upper,
        }
    )
    return df, metrics
