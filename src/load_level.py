from __future__ import annotations

from pathlib import Path

import pandas as pd

from .utils import ensure_parent, log


def _bucket_visibility(snapshots_seen: int) -> str:
    if snapshots_seen <= 1:
        return "Fast"
    if snapshots_seen <= 3:
        return "Medium"
    if snapshots_seen <= 8:
        return "Slow"
    return "Very slow"


def build_load_level(snapshot_df: pd.DataFrame, output_path: str | Path | None = None) -> pd.DataFrame:
    log(f"Building load-level table from {len(snapshot_df):,} snapshot rows...")
    working_df = snapshot_df.sort_values(["load_id", "snapshot_at_ct"]).copy()
    grouped = working_df.groupby("load_id", dropna=False, sort=False)

    metrics_df = grouped.agg(
        first_seen=("snapshot_at_ct", "min"),
        last_seen=("snapshot_at_ct", "max"),
        snapshots_seen=("snapshot_id", "nunique"),
        price_load=("price_load", "median"),
        route_miles=("route_miles", "median"),
        profitability=("profitability", "median"),
    )

    first_value_columns = [
        "pickup_state",
        "delivery_state",
        "pickup_city",
        "delivery_city",
        "pickup_metro_area",
        "delivery_metro_area",
        "pickup_region",
        "delivery_region",
        "vehicle_count",
        "load_type",
        "transport_type",
        "lane_state",
        "lane_metro",
        "lane_city",
    ]
    first_values_df = grouped[first_value_columns].first()
    load_df = metrics_df.join(first_values_df).reset_index()

    visible_hours = ((load_df["last_seen"] - load_df["first_seen"]).dt.total_seconds() / 3600.0).round()
    load_df["visible_snapshots"] = load_df["snapshots_seen"].astype(int)
    load_df["visible_hours"] = visible_hours.fillna(0).astype(int) + 1
    load_df["visibility_bucket"] = load_df["visible_snapshots"].map(_bucket_visibility)
    load_df["first_seen_hour"] = load_df["first_seen"].dt.hour
    load_df["weekday"] = load_df["first_seen"].dt.day_name()
    load_df["weekday_num"] = load_df["first_seen"].dt.weekday
    load_df["slow_load"] = load_df["visibility_bucket"].isin(["Slow", "Very slow"])

    if output_path is not None:
        target = ensure_parent(output_path)
        load_df.to_parquet(target, index=False)
        log(f"Saved load-level parquet: {target}")

    return load_df


def build_load_level_from_snapshot(snapshot_path: str | Path, output_path: str | Path) -> pd.DataFrame:
    snapshot_df = pd.read_parquet(snapshot_path)
    return build_load_level(snapshot_df, output_path=output_path)
