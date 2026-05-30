from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _empty_figure(title: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text="Not enough data to render this chart", showarrow=False)
    fig.update_layout(title=title, template="plotly_white", height=420)
    return fig


def _map_color_range(state_agg: pd.DataFrame, min_state_volume: int) -> tuple[float, float]:
    reference_states = state_agg[state_agg["unique_loads"] >= min_state_volume].copy()
    if reference_states.empty:
        reference_states = state_agg.copy()

    deltas = reference_states["profitability_vs_overall_median"].dropna()
    if deltas.empty:
        return (-1.0, 1.0)

    q05 = float(deltas.quantile(0.05))
    q95 = float(deltas.quantile(0.95))
    max_abs = max(abs(q05), abs(q95))
    if not math.isfinite(max_abs) or max_abs <= 0:
        max_abs = float(deltas.abs().max()) if not deltas.empty else 1.0
    if not math.isfinite(max_abs) or max_abs <= 0:
        max_abs = 1.0
    return (-max_abs, max_abs)


def profitability_map(
    state_agg: pd.DataFrame,
    min_state_volume: int,
    color_metric: str = "profitability_vs_overall_median",
    color_scale: str = "RdYlGn",
    robust_color_range: bool = True,
) -> go.Figure:
    title = "Profitability vs Overall Median by Pickup State"
    if state_agg.empty:
        return _empty_figure(title)

    range_color = _map_color_range(state_agg, min_state_volume=min_state_volume) if robust_color_range else None
    fig = px.choropleth(
        state_agg,
        locations="pickup_state",
        custom_data=[
            "pickup_state",
            "unique_loads",
            "median_profitability",
            "profitability_vs_overall_median",
            "median_price",
            "median_miles",
            "median_visible_snapshots",
            "slow_load_share",
        ],
        locationmode="USA-states",
        color=color_metric,
        scope="usa",
        color_continuous_scale=color_scale,
        color_continuous_midpoint=0,
        range_color=range_color,
        title=title,
    )
    fig.update_traces(
        hovertemplate=(
            "pickup_state=%{customdata[0]}"
            "<br>unique_loads=%{customdata[1]:,}"
            "<br>median_profitability=$%{customdata[2]:.2f}/mile"
            "<br>profitability_vs_overall_median=$%{customdata[3]:+.2f}/mile"
            "<br>median_price=$%{customdata[4]:,.0f}"
            "<br>median_miles=%{customdata[5]:,.0f} mi"
            "<br>median_visible_snapshots=%{customdata[6]:.1f}"
            "<br>slow_load_share=%{customdata[7]:.1%}<extra></extra>"
        )
    )
    fig.update_layout(template="plotly_white", margin=dict(l=0, r=0, t=60, b=0), height=520)
    return fig


def load_volume_by_state(state_agg: pd.DataFrame) -> go.Figure:
    if state_agg.empty:
        return _empty_figure("Load Volume by State")
    plot_df = state_agg.sort_values("unique_loads", ascending=False)
    fig = px.bar(
        plot_df,
        x="pickup_state",
        y="unique_loads",
        custom_data=["median_profitability"],
        title="Unique Loads by Pickup State",
    )
    fig.update_traces(marker_color="#5f7c8a")
    fig.update_traces(
        hovertemplate="pickup_state=%{x}<br>unique_loads=%{y:,}<br>median_profitability=$%{customdata[0]:.2f}/mile<extra></extra>"
    )
    fig.update_layout(template="plotly_white", height=420)
    return fig


def weekday_profitability(region_weekday_agg: pd.DataFrame) -> go.Figure:
    if region_weekday_agg.empty:
        return _empty_figure("Profitability by Weekday and Region")
    fig = px.line(
        region_weekday_agg.sort_values("weekday_num"),
        x="weekday",
        y="median_profitability",
        color="pickup_region",
        markers=True,
        hover_data={"unique_loads": ":,"},
        title="Median Profitability by Weekday and Pickup Region",
    )
    fig.update_layout(template="plotly_white", height=420)
    return fig


def new_loads_by_hour(hour_agg: pd.DataFrame) -> go.Figure:
    if hour_agg.empty:
        return _empty_figure("New Loads by Hour")
    fig = px.bar(
        hour_agg,
        x="first_seen_hour",
        y="new_loads",
        color="median_profitability",
        custom_data=["median_profitability"],
        color_continuous_scale="Bluered",
        title="New Loads by First Seen Hour (Central Time)",
        labels={"first_seen_hour": "Hour (CT)", "new_loads": "New Loads"},
    )
    fig.update_traces(
        hovertemplate=(
            "first_seen_hour=%{x}:00 CT"
            "<br>new_loads=%{y:,}"
            "<br>median_profitability=$%{customdata[0]:.2f}/mile<extra></extra>"
        )
    )
    fig.update_layout(template="plotly_white", height=420)
    return fig


def profitability_by_load_type(load_type_agg: pd.DataFrame) -> go.Figure:
    if load_type_agg.empty:
        return _empty_figure("Profitability by Load Type")
    fig = px.bar(
        load_type_agg,
        x="load_type",
        y="median_profitability",
        color="transport_type",
        barmode="group",
        hover_data={"unique_loads": ":,", "median_visible_snapshots": ":.1f"},
        title="Median Profitability by Load Type",
    )
    fig.update_layout(template="plotly_white", height=420)
    return fig


def visibility_bucket_chart(load_df: pd.DataFrame) -> go.Figure:
    if load_df.empty:
        return _empty_figure("Visibility Analysis")
    order = ["Fast", "Medium", "Slow", "Very slow"]
    plot_df = (
        load_df.groupby(["visibility_bucket", "pickup_region"], dropna=False)["load_id"]
        .nunique()
        .reset_index(name="unique_loads")
    )
    plot_df["visibility_bucket"] = pd.Categorical(plot_df["visibility_bucket"], categories=order, ordered=True)
    plot_df = plot_df.sort_values("visibility_bucket")
    fig = px.bar(
        plot_df,
        x="visibility_bucket",
        y="unique_loads",
        color="pickup_region",
        barmode="group",
        title="Visibility Buckets by Pickup Region",
    )
    fig.update_layout(template="plotly_white", height=420)
    return fig


def visible_snapshots_box(load_df: pd.DataFrame) -> go.Figure:
    if load_df.empty:
        return _empty_figure("Visible Snapshots by Load Type")
    fig = px.box(
        load_df,
        x="load_type",
        y="visible_snapshots",
        color="load_type",
        title="Visible Snapshots Distribution by Load Type",
    )
    fig.update_layout(template="plotly_white", height=420, showlegend=False)
    return fig


def top_lanes_chart(lane_agg: pd.DataFrame, top_n: int = 15) -> go.Figure:
    if lane_agg.empty:
        return _empty_figure("Top Lanes by Profitability")
    plot_df = lane_agg.head(top_n).sort_values("median_profitability", ascending=True)
    fig = px.bar(
        plot_df,
        x="median_profitability",
        y="lane_state",
        orientation="h",
        color="unique_loads",
        custom_data=["median_price", "median_miles", "slow_load_share"],
        color_continuous_scale="Viridis",
        title="Top Lanes by Median Profitability",
    )
    fig.update_traces(
        hovertemplate=(
            "lane_state=%{y}"
            "<br>median_profitability=$%{x:.2f}/mile"
            "<br>unique_loads=%{marker.color:,}"
            "<br>median_price=$%{customdata[0]:,.0f}"
            "<br>median_miles=%{customdata[1]:,.0f} mi"
            "<br>slow_load_share=%{customdata[2]:.1%}<extra></extra>"
        )
    )
    fig.update_layout(template="plotly_white", height=520)
    return fig


def weak_states_chart(state_agg: pd.DataFrame, overall_median: float) -> go.Figure:
    if state_agg.empty:
        return _empty_figure("High-Volume Weak States")
    plot_df = state_agg.copy()
    plot_df["segment"] = "Strong / Balanced"
    plot_df.loc[plot_df["median_profitability"] < overall_median, "segment"] = "High-volume, below-median profitability"
    fig = px.scatter(
        plot_df,
        x="unique_loads",
        y="median_profitability",
        color="segment",
        text="pickup_state",
        size="median_price",
        title="State Opportunity Map: Volume vs Profitability",
    )
    fig.add_hline(y=overall_median, line_dash="dash", line_color="#8c564b")
    fig.update_traces(textposition="top center")
    fig.update_layout(template="plotly_white", height=460)
    return fig


def figure_to_html(fig: go.Figure) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displayModeBar": False, "responsive": True})
