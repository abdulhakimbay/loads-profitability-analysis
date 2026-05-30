from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.offline import get_plotlyjs

from .charts import (
    figure_to_html,
    load_volume_by_state,
    new_loads_by_hour,
    profitability_by_load_type,
    profitability_map,
    top_lanes_chart,
    visible_snapshots_box,
    visibility_bucket_chart,
    weak_states_chart,
    weekday_profitability,
)
from .utils import ensure_parent, format_currency, format_metric, format_miles, format_percentage, format_profitability


def _render_table(df: pd.DataFrame, columns: list[str], rows: int = 10) -> str:
    if df.empty:
        return "<p class='muted'>Not enough data.</p>"
    table = df.loc[:, columns].head(rows).copy()
    for column in table.columns:
        if column in {"median_profitability", "avg_profitability", "profitability_vs_overall_median"}:
            if column == "profitability_vs_overall_median":
                table[column] = table[column].map(
                    lambda value: f"{float(value):+,.2f}/mile" if pd.notna(value) else "n/a"
                )
            else:
                table[column] = table[column].map(format_profitability)
        elif column in {"median_price"}:
            table[column] = table[column].map(format_currency)
        elif column in {"median_miles"}:
            table[column] = table[column].map(format_miles)
        elif column in {"slow_load_share"}:
            table[column] = table[column].map(format_percentage)
        elif column in {"unique_loads"}:
            table[column] = table[column].map(lambda value: format_metric(int(value), 0) if pd.notna(value) else "n/a")
    return table.to_html(index=False, classes="data-table", border=0)


def _build_key_metrics(snapshot_df: pd.DataFrame, load_df: pd.DataFrame, summary: dict) -> list[dict[str, str]]:
    overall_profitability = load_df["profitability"].median() if not load_df.empty else None
    slow_share = load_df["slow_load"].mean() if not load_df.empty else None
    return [
        {"label": "Snapshot rows", "value": format_metric(summary.get("processed_rows_total"), 0)},
        {"label": "Unique loads", "value": format_metric(summary.get("unique_loads_total"), 0)},
        {"label": "Median profitability", "value": format_profitability(overall_profitability)},
        {"label": "Median price", "value": format_currency(load_df["price_load"].median() if not load_df.empty else None)},
        {"label": "Median miles", "value": format_miles(load_df["route_miles"].median() if not load_df.empty else None)},
        {"label": "Slow / very slow share", "value": format_percentage(slow_share)},
    ]


def _format_date_label(value: str | None) -> str:
    if not value:
        return "n/a"
    timestamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(timestamp):
        return str(value)
    return timestamp.strftime("%Y-%m-%d")


def _join_top_labels(series: pd.Series, limit: int = 5) -> str:
    values = [str(value) for value in series.dropna().tolist()[:limit]]
    return ", ".join(values) if values else "n/a"


def _build_executive_summary(
    load_df: pd.DataFrame,
    state_agg_high_volume: pd.DataFrame,
    hour_agg: pd.DataFrame,
    summary: dict,
    min_state_volume: int,
) -> list[str]:
    if load_df.empty:
        return ["No valid U.S.-scope loads remained after cleaning, so the report could not build business conclusions."]

    lines: list[str] = []
    date_min = _format_date_label(summary.get("date_min"))
    date_max = _format_date_label(summary.get("date_max"))
    lines.append(
        f"Analyzed {format_metric(summary.get('unique_loads_total'), 0)} unique U.S.-scope loads from {date_min} to {date_max} CT."
    )

    overall_profitability = load_df["profitability"].median()
    lines.append(f"Overall load-level median profitability was {format_profitability(overall_profitability)}.")

    if not state_agg_high_volume.empty:
        top_states = state_agg_high_volume.sort_values(
            ["median_profitability", "unique_loads"],
            ascending=[False, False],
        ).head(5)
        leader = top_states.iloc[0]
        lines.append(
            "Among states with at least "
            f"{format_metric(min_state_volume, 0)} unique loads, "
            f"{_join_top_labels(top_states['pickup_state'])} showed the strongest median profitability, "
            f"with {leader['pickup_state']} leading at {format_profitability(leader['median_profitability'])} "
            f"across {format_metric(int(leader['unique_loads']), 0)} unique loads."
        )

    weak_states = state_agg_high_volume[state_agg_high_volume["median_profitability"] < overall_profitability].sort_values(
        ["unique_loads", "median_profitability"],
        ascending=[False, True],
    )
    if not weak_states.empty:
        lines.append(
            f"{_join_top_labels(weak_states['pickup_state'])} were high-volume but below-median profitability states."
        )

    if not hour_agg.empty:
        best_hours = hour_agg.sort_values(["new_loads", "median_profitability"], ascending=[False, False]).head(3)
        hours_text = ", ".join(f"{int(hour):02d}:00 CT" for hour in best_hours["first_seen_hour"].tolist())
        lines.append(f"New loads most often first appeared around {hours_text}.")

    slow_by_region = load_df.groupby("pickup_region")["slow_load"].mean().sort_values(ascending=False).dropna()
    if not slow_by_region.empty:
        lines.append(
            f"{slow_by_region.index[0]} had the highest share of slow / very slow loads at "
            f"{format_percentage(slow_by_region.iloc[0])}, suggesting weaker liquidity in that region."
        )

    return lines[:6]


def _build_recommendations(
    load_df: pd.DataFrame,
    state_agg_high_volume: pd.DataFrame,
    hour_agg: pd.DataFrame,
    load_type_agg: pd.DataFrame,
    min_load_type_volume: int,
) -> list[str]:
    recommendations: list[str] = []
    if load_df.empty:
        return recommendations

    overall_median = load_df["profitability"].median()

    strong_states = state_agg_high_volume[state_agg_high_volume["median_profitability"] > overall_median].head(5)
    if not strong_states.empty:
        recommendations.append(
            "Strong states: focus sourcing in "
            + ", ".join(str(value) for value in strong_states["pickup_state"].tolist())
            + ", where high-volume profitability is above the overall median."
        )

    weak_states = state_agg_high_volume[state_agg_high_volume["median_profitability"] < overall_median].sort_values(
        ["unique_loads", "median_profitability"],
        ascending=[False, True],
    )
    if not weak_states.empty:
        recommendations.append(
            "Weak high-volume states: review pricing discipline in "
            + ", ".join(str(value) for value in weak_states.head(5)["pickup_state"].tolist())
            + ", because volume is strong but profitability trails the overall median."
        )

    if not hour_agg.empty:
        best_hours = hour_agg.sort_values("new_loads", ascending=False).head(3)["first_seen_hour"].tolist()
        formatted_hours = ", ".join(f"{int(hour):02d}:00 CT" for hour in best_hours)
        recommendations.append(f"Best hours: monitor the board most aggressively around {formatted_hours}.")

    meaningful_load_types = load_type_agg[load_type_agg["unique_loads"] >= min_load_type_volume].copy()
    if not meaningful_load_types.empty:
        best_type = meaningful_load_types.sort_values(
            ["median_profitability", "unique_loads"],
            ascending=[False, False],
        ).iloc[0]
        recommendations.append(
            f"Load type insight: {best_type['load_type']} / {best_type['transport_type']} shows the strongest "
            f"median profitability at {format_profitability(best_type['median_profitability'])} across "
            f"{format_metric(int(best_type['unique_loads']), 0)} unique loads."
        )

    slow_by_region = load_df.groupby("pickup_region")["slow_load"].mean().sort_values(ascending=False).dropna()
    if not slow_by_region.empty:
        region = slow_by_region.index[0]
        recommendations.append(
            f"Visibility insight: {region} has the highest share of slow or very slow loads at "
            f"{format_percentage(slow_by_region.iloc[0])}, which can indicate weaker market clearing or more selective booking behavior."
        )

    return recommendations


def _build_snapshot_diagnostic(summary: dict) -> str | None:
    run_count = summary.get("run_id_unique_count")
    captured_hour_count = summary.get("captured_hour_unique_count")
    if not run_count or not captured_hour_count:
        return None
    if run_count == captured_hour_count:
        return None
    return (
        f"The dataset contains {format_metric(run_count, 0)} unique run_id values and "
        f"{format_metric(captured_hour_count, 0)} unique captured hours after cleaning. "
        "Visibility uses run_id as the primary snapshot identifier."
    )


def _build_map_note(min_state_volume: int) -> str:
    return (
        "Map colors show each state's median profitability relative to the overall load-level median. "
        "Green states are above the overall median, red states are below it. "
        f"The color scale is robustly calibrated using states with at least {min_state_volume} unique loads, "
        "so low-volume outliers do not distort the map."
    )


def _build_map_warning(state_agg: pd.DataFrame, min_state_volume: int) -> str | None:
    if state_agg.empty or "profitability_vs_overall_median" not in state_agg.columns:
        return None
    reference_states = state_agg[state_agg["unique_loads"] >= min_state_volume].copy()
    if reference_states.empty:
        reference_states = state_agg.copy()
    deltas = reference_states["profitability_vs_overall_median"].dropna()
    if deltas.empty:
        return None

    q05 = float(deltas.quantile(0.05))
    q95 = float(deltas.quantile(0.95))
    max_abs = max(abs(q05), abs(q95))
    if max_abs <= 0:
        return None

    lower_threshold = -max_abs + (0.2 * (2 * max_abs))
    share_in_lower_band = (state_agg["profitability_vs_overall_median"] <= lower_threshold).mean()
    if share_in_lower_band > 0.80:
        return "Map color scale may be distorted by outliers. Consider using profitability_vs_overall_median with robust range."
    return None


def render_report(
    config: dict,
    snapshot_df: pd.DataFrame,
    load_df: pd.DataFrame,
    aggregations: dict[str, pd.DataFrame | float],
    summary: dict,
) -> Path:
    state_agg = aggregations["state_agg"]
    state_agg_high_volume = aggregations["state_agg_high_volume"]
    state_low_volume_outliers = aggregations["state_low_volume_outliers"]
    region_weekday_agg = aggregations["region_weekday_agg"]
    hour_agg = aggregations["hour_agg"]
    load_type_agg = aggregations["load_type_agg"]
    lane_agg = aggregations["lane_agg"]
    lane_agg_high_volume = aggregations["lane_agg_high_volume"]
    overall_median = float(aggregations["overall_median_profitability"]) if aggregations else 0.0

    min_state_volume = config["report"]["min_state_volume"]
    min_lane_volume = config["report"]["min_lane_volume"]
    min_high_volume_lane = config["report"]["min_high_volume_lane"]
    min_load_type_volume = config["report"]["min_load_type_volume"]

    charts = {
        "profitability_map": figure_to_html(
            profitability_map(
                state_agg,
                min_state_volume=min_state_volume,
                color_metric=config["report"]["map_color_metric"],
                color_scale=config["report"]["map_color_scale"],
                robust_color_range=config["report"]["map_robust_color_range"],
            )
        ),
        "state_volume": figure_to_html(load_volume_by_state(state_agg)),
        "weekday_profitability": figure_to_html(weekday_profitability(region_weekday_agg)),
        "hour_new_loads": figure_to_html(new_loads_by_hour(hour_agg)),
        "load_type_profitability": figure_to_html(profitability_by_load_type(load_type_agg)),
        "visibility_buckets": figure_to_html(visibility_bucket_chart(load_df)),
        "visibility_box": figure_to_html(visible_snapshots_box(load_df)),
        "top_lanes": figure_to_html(top_lanes_chart(lane_agg_high_volume)),
        "weak_states": figure_to_html(weak_states_chart(state_agg_high_volume, overall_median)),
    }

    quality_notes = [
        "Only loads with vehicle_count in [1, 2, 3] were included in the main analysis, according to the task scope. Rows outside this range were treated as out-of-scope and reported in the data quality summary.",
        "All time-based features are calculated in Central Time, America/Chicago.",
        "Main U.S. analysis includes only valid U.S. state codes plus DC for both pickup_state and delivery_state. Non-U.S. or invalid state codes are excluded from the U.S. map and reported in data quality.",
        "Pickup state was selected as the primary regional dimension because it reflects where the load starts. This is the most actionable location for carriers deciding where to look for loads.",
    ]
    snapshot_diagnostic = _build_snapshot_diagnostic(summary)
    if snapshot_diagnostic:
        quality_notes.append(snapshot_diagnostic)

    methodology_notes = [
        "The source dataset contains hourly platform snapshots. Therefore, repeated appearances of the same load_id across different captured_at timestamps are expected and are not treated as duplicate orders.",
        "For profitability, regional maps, load types, and lanes, the report uses a load-level table where each unique load_id appears once.",
        "For visibility analysis, the report counts how many platform snapshots each load appeared in, using snapshot_id as the visibility key.",
        "Visibility is calculated using snapshot_id. When run_id is available, it is used as the snapshot identifier. If run_id is missing, captured_at rounded down to the hour is used as a fallback.",
        "visible_snapshots is an approximate visibility metric based on hourly platform snapshots. A load visible in many snapshots is interpreted as long-visible, not necessarily guaranteed to be unbooked.",
    ]

    weak_lanes = lane_agg_high_volume[lane_agg_high_volume["median_profitability"] < overall_median].sort_values(
        ["unique_loads", "median_profitability"],
        ascending=[False, True],
    )

    context = {
        "project_name": config["project"]["name"],
        "generated_at": pd.Timestamp.now(tz=config["input"]["timezone"]).strftime("%Y-%m-%d %H:%M %Z"),
        "key_metrics": _build_key_metrics(snapshot_df, load_df, summary),
        "executive_summary": _build_executive_summary(
            load_df,
            state_agg_high_volume,
            hour_agg,
            summary,
            min_state_volume=min_state_volume,
        ),
        "recommendations": _build_recommendations(
            load_df,
            state_agg_high_volume,
            hour_agg,
            load_type_agg,
            min_load_type_volume=min_load_type_volume,
        ),
        "quality_summary_json": json.dumps(summary, indent=2, ensure_ascii=False),
        "min_state_volume": min_state_volume,
        "min_lane_volume": min_lane_volume,
        "min_high_volume_lane": min_high_volume_lane,
        "min_load_type_volume": min_load_type_volume,
        "quality_notes": quality_notes,
        "methodology_notes": methodology_notes,
        "map_note": _build_map_note(min_state_volume=min_state_volume),
        "map_warning": _build_map_warning(state_agg, min_state_volume=min_state_volume),
        "top_states_table": _render_table(
            state_agg_high_volume.sort_values(["median_profitability", "unique_loads"], ascending=[False, False]),
            [
                "pickup_state",
                "unique_loads",
                "median_profitability",
                "profitability_vs_overall_median",
                "median_price",
                "median_miles",
                "slow_load_share",
            ],
            rows=12,
        ),
        "low_volume_outliers_table": _render_table(
            state_low_volume_outliers,
            [
                "pickup_state",
                "unique_loads",
                "median_profitability",
                "median_price",
                "median_miles",
            ],
            rows=12,
        ),
        "top_lanes_table": _render_table(
            lane_agg,
            [
                "lane_state",
                "unique_loads",
                "median_profitability",
                "median_price",
                "median_miles",
                "slow_load_share",
            ],
            rows=15,
        ),
        "high_volume_top_lanes_table": _render_table(
            lane_agg_high_volume,
            [
                "lane_state",
                "unique_loads",
                "median_profitability",
                "median_price",
                "median_miles",
                "slow_load_share",
            ],
            rows=15,
        ),
        "weak_lanes_table": _render_table(
            weak_lanes,
            [
                "lane_state",
                "unique_loads",
                "median_profitability",
                "median_price",
                "median_miles",
                "slow_load_share",
            ],
            rows=15,
        ),
        "charts": charts,
        "plotly_js_mode": config["report"]["include_plotlyjs"],
        "plotly_inline_js": get_plotlyjs() if config["report"]["include_plotlyjs"] == "inline" else "",
    }

    template_path = Path(config["paths"]["template_path"])
    env = Environment(
        loader=FileSystemLoader(template_path.parent),
        autoescape=select_autoescape(["html"]),
    )
    template = env.get_template(template_path.name)
    html = template.render(**context)

    output_path = ensure_parent(config["paths"]["report_output_path"])
    output_path.write_text(html, encoding="utf-8")
    return output_path
