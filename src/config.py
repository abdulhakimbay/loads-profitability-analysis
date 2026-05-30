from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG: dict[str, Any] = {
    "project": {
        "name": "loads-profitability-analysis",
    },
    "input": {
        "raw_path": "data/raw/fullscan_loads.csv",
        "processed_snapshot_path": "data/processed/snapshot_loads.parquet",
        "processed_load_level_path": "data/processed/load_level.parquet",
        "data_quality_summary_path": "data/processed/data_quality_summary.json",
        "sample_path": "data/processed/snapshot_loads_sample.csv",
        "chunksize": 25000,
        "timezone": "America/Chicago",
    },
    "columns": {
        "load_id": "load_id",
        "captured_at": "captured_at",
        "posted_at": "posted_at",
        "raw_json": "raw_json",
    },
    "processing": {
        "force_rebuild_processed": False,
        "min_vehicle_count": 1,
        "max_vehicle_count": 3,
        "outlier_lower_quantile": 0.01,
        "outlier_upper_quantile": 0.99,
    },
    "report": {
        "output_path": "report.html",
        "min_state_volume": 300,
        "min_lane_volume": 10,
        "min_high_volume_lane": 100,
        "min_load_type_volume": 100,
        "map_color_metric": "profitability_vs_overall_median",
        "map_color_scale": "RdYlGn",
        "map_robust_color_range": True,
        "include_plotlyjs": "cdn",
    },
}


def _deep_merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _resolve_path(base_dir: Path, value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str((base_dir / path).resolve())


def load_config(config_path: str | Path = "config.yaml") -> dict[str, Any]:
    config_file = Path(config_path).resolve()
    if not config_file.exists():
        raise FileNotFoundError(f"Config file not found: {config_file}")

    with config_file.open("r", encoding="utf-8") as fh:
        user_config = yaml.safe_load(fh) or {}

    config = _deep_merge(DEFAULT_CONFIG, user_config)
    base_dir = config_file.parent

    report_config = config.setdefault("report", {})
    if "min_high_volume_lane" not in report_config and "high_volume_lane_threshold" in report_config:
        report_config["min_high_volume_lane"] = report_config["high_volume_lane_threshold"]

    config["_meta"] = {
        "config_path": str(config_file),
        "project_root": str(base_dir),
    }
    config["paths"] = {
        "raw_path": _resolve_path(base_dir, config["input"]["raw_path"]),
        "processed_snapshot_path": _resolve_path(base_dir, config["input"]["processed_snapshot_path"]),
        "processed_load_level_path": _resolve_path(base_dir, config["input"]["processed_load_level_path"]),
        "data_quality_summary_path": _resolve_path(base_dir, config["input"]["data_quality_summary_path"]),
        "sample_path": _resolve_path(base_dir, config["input"]["sample_path"]),
        "report_output_path": _resolve_path(base_dir, config["report"]["output_path"]),
        "template_path": str((base_dir / "templates" / "report_template.html").resolve()),
    }

    ensure_directories(config)
    return config


def ensure_directories(config: dict[str, Any]) -> None:
    for key in (
        "processed_snapshot_path",
        "processed_load_level_path",
        "data_quality_summary_path",
        "sample_path",
        "report_output_path",
    ):
        Path(config["paths"][key]).parent.mkdir(parents=True, exist_ok=True)


def apply_force_flag(config: dict[str, Any], force: bool = False) -> dict[str, Any]:
    if force:
        config["processing"]["force_rebuild_processed"] = True
    return config
