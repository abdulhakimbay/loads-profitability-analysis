# loads-profitability-analysis

`loads-profitability-analysis` builds an interactive HTML report for hourly U.S. loadboard snapshots. The main output is `report.html`, which shows where load volume is concentrated, where profitability is above or below the overall median, how results differ by day, hour, load type, and which loads appear to stay visible longer on the platform.

## If you only need the final result

You do not need Python to view the finished report.

1. Unzip the project files.
2. Open `report.html` in any modern browser.
3. Scroll through the sections of the report and interact with the charts.

That is enough for a non-technical reviewer.

## What this project does

- Reads a large raw CSV file in chunks, so the source file does not need to fit fully into memory.
- Safely parses business fields from `raw_json`.
- Calculates:
  - `route_miles = distance_meters / 1609.344`
  - `profitability = price_load / route_miles`
- Builds two analytical layers:
  - `snapshot_loads.parquet`: one row = one load in one snapshot
  - `load_level.parquet`: one row = one unique `load_id`
- Uses `run_id` as the main snapshot identifier when available.
- Falls back to `captured_at_ct` rounded down to the hour if `run_id` is missing.
- Restricts the main U.S. analysis to valid U.S. state codes plus `DC` for both pickup and delivery.
- Generates a single interactive `report.html`.

## What questions the report answers

The report is designed to answer these business questions:

- Which pickup states and regions are more or less profitable.
- Where load volume is highest.
- Which weekdays and hours bring more new loads.
- How profitability changes by load type.
- Which lanes look strong or weak.
- Which loads seem to disappear quickly and which remain visible across many snapshots.

## Important methodology in simple terms

- The source file contains hourly platform snapshots.
- This means the same `load_id` can appear many times. That is expected.
- For profitability, maps, states, regions, lanes, and load types, the report uses one row per unique `load_id`.
- For visibility analysis, the report uses snapshot-level repetition and counts how many snapshots each load appeared in.
- Only loads with `vehicle_count` in `[1, 2, 3]` are included in the main analysis.
- All time-based features are calculated in `America/Chicago`.

## Expected input file

Default input path:

```text
data/raw/fullscan_loads.csv
```

Required columns:

```text
load_id
captured_at
raw_json
```

## Quick start for rebuilding the report

If you want to regenerate the report from the raw CSV:

1. Install Python dependencies:

```bash
pip install -r requirements.txt
```

2. Make sure the input CSV is placed at:

```text
data/raw/fullscan_loads.csv
```

3. Run the pipeline:

```bash
python run_pipeline.py
```

4. Open:

```text
report.html
```

## Rebuild using another CSV

1. Place the new CSV file in `data/raw/` or anywhere else on your machine.
2. Update `config.yaml`:

```yaml
input:
  raw_path: "data/raw/my_new_file.csv"
```

3. Run:

```bash
python run_pipeline.py --force
```

The first run can take several minutes because it parses the raw CSV and creates processed parquet files. Later runs are faster because the project can reuse the processed data.

## Optional commands

```bash
python run_pipeline.py --config config.yaml
python run_pipeline.py --force
```

## Files created by the pipeline

- `data/processed/snapshot_loads.parquet`
- `data/processed/load_level.parquet`
- `data/processed/data_quality_summary.json`
- `data/processed/snapshot_loads_sample.csv`
- `report.html`

## What each output file is for

- `report.html`: the final interactive report for reviewers and business users.
- `snapshot_loads.parquet`: cleaned snapshot-level data used for visibility analysis.
- `load_level.parquet`: one row per load, used for profitability and regional analysis.
- `data_quality_summary.json`: summary of filtering, duplicates, snapshot counts, and data quality diagnostics.
- `snapshot_loads_sample.csv`: small sample of processed rows for quick inspection.

## Notes for a reviewer

- The report is self-contained and is the main artifact to evaluate.
- The README is only here to explain how to open the report and how the pipeline works.
- If you are reviewing the submission, opening `report.html` is enough to inspect the analysis.

## Current headline findings from this dataset

- Analyzed `157,376` unique U.S.-scope loads from `2026-05-04` to `2026-05-25` in Central Time.
- Overall load-level median profitability was about `$1.02/mile`.
- Among states with at least `300` unique loads, `VT`, `WV`, `DE`, `NY`, and `IN` were the strongest by median profitability.
- `FL`, `TX`, `CA`, `AZ`, and `MA` were high-volume but below the overall median profitability.
- New loads most often first appeared around `11:00 CT`, followed by `06:00 CT` and `09:00 CT`.
- The `South` had the highest share of slow / very slow loads, suggesting weaker liquidity than other regions.

## Project structure

```text
loads_profitability_analysis/
+-- data/
|   +-- raw/
|   +-- processed/
+-- src/
+-- templates/
+-- config.yaml
+-- run_pipeline.py
+-- requirements.txt
+-- README.md
+-- report.html
```

Place the input CSV file at `data/raw/fullscan_loads.csv` or update `config.yaml` with your own CSV path.
