from __future__ import annotations

import argparse

from src.config import apply_force_flag, load_config
from src.prepare_data import prepare_data


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare snapshot parquet from the raw CSV.")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML file.")
    parser.add_argument("--force", action="store_true", help="Kept for CLI compatibility.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = apply_force_flag(load_config(args.config), force=args.force)
    prepare_data(config)


if __name__ == "__main__":
    main()
