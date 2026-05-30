from __future__ import annotations

import pandas as pd


def _slow_share(series: pd.Series) -> float:
    return float(series.mean()) if not series.empty else 0.0


def build_state_agg(load_df: pd.DataFrame, min_state_volume: int) -> tuple[pd.DataFrame, float]:
    overall_median = float(load_df["profitability"].median()) if not load_df.empty else 0.0
    state_agg = (
        load_df.groupby("pickup_state", dropna=False)
        .agg(
            unique_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
            avg_profitability=("profitability", "mean"),
            median_price=("price_load", "median"),
            median_miles=("route_miles", "median"),
            median_vehicle_count=("vehicle_count", "median"),
            median_visible_snapshots=("visible_snapshots", "median"),
            slow_load_share=("slow_load", _slow_share),
        )
        .reset_index()
    )
    state_agg["profitability_vs_overall_median"] = state_agg["median_profitability"] - overall_median
    state_agg["is_high_volume_state"] = state_agg["unique_loads"] >= min_state_volume
    state_agg = state_agg.sort_values(["median_profitability", "unique_loads"], ascending=[False, False])
    return state_agg, overall_median


def filter_state_agg(state_agg: pd.DataFrame, min_state_volume: int) -> pd.DataFrame:
    return state_agg[state_agg["unique_loads"] >= min_state_volume].copy()


def build_low_volume_state_outliers(
    state_agg: pd.DataFrame,
    overall_median: float,
    min_state_volume: int,
) -> pd.DataFrame:
    outliers = state_agg[
        (state_agg["unique_loads"] < min_state_volume)
        & (state_agg["median_profitability"] > overall_median)
    ].copy()
    return outliers.sort_values(
        ["profitability_vs_overall_median", "unique_loads"],
        ascending=[False, False],
    )


def build_region_weekday_agg(load_df: pd.DataFrame) -> pd.DataFrame:
    return (
        load_df.groupby(["pickup_region", "weekday", "weekday_num"], dropna=False)
        .agg(
            unique_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
            median_price=("price_load", "median"),
            median_miles=("route_miles", "median"),
            median_visible_snapshots=("visible_snapshots", "median"),
        )
        .reset_index()
        .sort_values(["pickup_region", "weekday_num"])
    )


def build_hour_agg(load_df: pd.DataFrame) -> pd.DataFrame:
    return (
        load_df.groupby("first_seen_hour", dropna=False)
        .agg(
            new_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
        )
        .reset_index()
        .sort_values("first_seen_hour")
    )


def build_load_type_agg(load_df: pd.DataFrame) -> pd.DataFrame:
    return (
        load_df.groupby(["load_type", "transport_type"], dropna=False)
        .agg(
            unique_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
            avg_profitability=("profitability", "mean"),
            median_price=("price_load", "median"),
            median_miles=("route_miles", "median"),
            median_visible_snapshots=("visible_snapshots", "median"),
            slow_load_share=("slow_load", _slow_share),
        )
        .reset_index()
        .sort_values(["median_profitability", "unique_loads"], ascending=[False, False])
    )


def build_lane_agg(load_df: pd.DataFrame, min_lane_volume: int) -> pd.DataFrame:
    lane_agg = (
        load_df.groupby(["lane_state", "pickup_state", "delivery_state"], dropna=False)
        .agg(
            unique_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
            avg_profitability=("profitability", "mean"),
            median_price=("price_load", "median"),
            median_miles=("route_miles", "median"),
            median_visible_snapshots=("visible_snapshots", "median"),
            slow_load_share=("slow_load", _slow_share),
        )
        .reset_index()
    )
    lane_agg = lane_agg[lane_agg["unique_loads"] >= min_lane_volume].copy()
    return lane_agg.sort_values(["median_profitability", "unique_loads"], ascending=[False, False])


def build_visibility_agg(load_df: pd.DataFrame) -> pd.DataFrame:
    order = ["Fast", "Medium", "Slow", "Very slow"]
    visibility = (
        load_df.groupby(["visibility_bucket", "pickup_region", "load_type"], dropna=False)
        .agg(
            unique_loads=("load_id", "nunique"),
            median_profitability=("profitability", "median"),
            median_price=("price_load", "median"),
            median_miles=("route_miles", "median"),
        )
        .reset_index()
    )
    visibility["visibility_bucket"] = pd.Categorical(visibility["visibility_bucket"], categories=order, ordered=True)
    return visibility.sort_values(["visibility_bucket", "pickup_region", "load_type"])


def build_all_aggregations(
    load_df: pd.DataFrame,
    min_lane_volume: int,
    min_state_volume: int,
    min_high_volume_lane: int,
) -> dict[str, pd.DataFrame | float]:
    state_agg, overall_median = build_state_agg(load_df, min_state_volume=min_state_volume)
    lane_agg = build_lane_agg(load_df, min_lane_volume=min_lane_volume)
    high_volume_lane_agg = build_lane_agg(load_df, min_lane_volume=min_high_volume_lane)
    return {
        "overall_median_profitability": overall_median,
        "state_agg": state_agg,
        "state_agg_high_volume": filter_state_agg(state_agg, min_state_volume=min_state_volume),
        "state_low_volume_outliers": build_low_volume_state_outliers(
            state_agg,
            overall_median=overall_median,
            min_state_volume=min_state_volume,
        ),
        "region_weekday_agg": build_region_weekday_agg(load_df),
        "hour_agg": build_hour_agg(load_df),
        "load_type_agg": build_load_type_agg(load_df),
        "lane_agg": lane_agg,
        "lane_agg_high_volume": high_volume_lane_agg,
        "visibility_agg": build_visibility_agg(load_df),
    }
