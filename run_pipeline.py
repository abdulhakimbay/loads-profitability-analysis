from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src.aggregations import build_all_aggregations
from src.config import apply_force_flag, load_config
from src.load_level import build_load_level
from src.prepare_data import prepare_data
from src.report import render_report
from src.utils import log


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the loads profitability analysis pipeline.")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML file.")
    parser.add_argument("--force", action="store_true", help="Force rebuild of processed snapshot parquet.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = apply_force_flag(load_config(args.config), force=args.force)

    snapshot_path = Path(config["paths"]["processed_snapshot_path"])
    load_level_path = Path(config["paths"]["processed_load_level_path"])
    summary_path = Path(config["paths"]["data_quality_summary_path"])

    if config["processing"]["force_rebuild_processed"] or not snapshot_path.exists():
        snapshot_df = prepare_data(config)
    else:
        log(f"Using existing processed snapshot parquet: {config['input']['processed_snapshot_path']}")
        snapshot_df = pd.read_parquet(snapshot_path)

    log("Building load-level parquet...")
    load_df = build_load_level(snapshot_df, output_path=load_level_path)

    if summary_path.exists():
        with summary_path.open("r", encoding="utf-8") as fh:
            summary = json.load(fh)
    else:
        summary = {}

    log("Building aggregations...")
    aggregations = build_all_aggregations(
        load_df,
        min_lane_volume=config["report"]["min_lane_volume"],
        min_state_volume=config["report"]["min_state_volume"],
        min_high_volume_lane=config["report"]["min_high_volume_lane"],
    )
    log("Building report...")
    report_path = render_report(config, snapshot_df, load_df, aggregations, summary)
    log(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()
