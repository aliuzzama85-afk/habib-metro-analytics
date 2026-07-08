"""
generate_splits.py — Produce chronological train/val/test CSVs from habibmetro_footfall.csv.

Outputs (daily aggregates, never shuffled):
  data/splits/train.csv  — 2013-01-01 → 2016-06-30
  data/splits/val.csv    — 2016-07-01 → 2016-12-31
  data/splits/test.csv   — 2017-01-01 → 2017-08-31

Columns: branch_id, date, daily_footfall, is_holiday, day_of_week, month

Usage:
    python backend/scripts/generate_splits.py
"""

import os
import logging
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("generate_splits")

_SCRIPT_DIR  = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parent.parent
DATA_DIR     = Path(os.getenv("DATA_DIR", str(_PROJECT_ROOT / "data")))
SPLITS_DIR   = DATA_DIR / "splits"

FOOTFALL_CSV = DATA_DIR / "habibmetro_footfall.csv"

TRAIN_START, TRAIN_END = "2013-01-01", "2016-06-30"
VAL_START,   VAL_END   = "2016-07-01", "2016-12-31"
TEST_START,  TEST_END  = "2017-01-01", "2017-08-31"


def build_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate hourly footfall → daily per branch."""
    df["date"] = df["timestamp"].dt.normalize()
    daily = (
        df.groupby(["branch_id", "date"])
        .agg(
            daily_footfall=("visitor_count", "sum"),
            is_holiday=("is_holiday", "max"),
        )
        .reset_index()
    )
    daily["day_of_week"] = daily["date"].dt.dayofweek
    daily["month"]       = daily["date"].dt.month
    daily["date"]        = daily["date"].dt.date.astype(str)
    return daily.sort_values(["branch_id", "date"]).reset_index(drop=True)


def main() -> None:
    if not FOOTFALL_CSV.exists():
        log.error(f"Not found: {FOOTFALL_CSV}")
        raise SystemExit(1)

    SPLITS_DIR.mkdir(parents=True, exist_ok=True)

    log.info(f"Reading {FOOTFALL_CSV} …")
    df = pd.read_csv(FOOTFALL_CSV, parse_dates=["timestamp"])
    df["is_holiday"] = df["is_holiday"].astype(str).str.lower() == "true"
    log.info(f"  Loaded {len(df):,} hourly rows  ({df['branch_id'].nunique()} branches)")

    daily = build_daily(df)
    log.info(f"  Aggregated to {len(daily):,} daily rows")

    splits = {
        "train": (TRAIN_START, TRAIN_END),
        "val":   (VAL_START,   VAL_END),
        "test":  (TEST_START,  TEST_END),
    }

    for name, (start, end) in splits.items():
        mask   = (daily["date"] >= start) & (daily["date"] <= end)
        subset = daily[mask].copy()
        out    = SPLITS_DIR / f"{name}.csv"
        subset.to_csv(out, index=False)
        log.info(
            f"  {name:5s}: {len(subset):>8,} rows  "
            f"({subset['date'].min()} → {subset['date'].max()})  → {out}"
        )

    log.info("Splits written.")


if __name__ == "__main__":
    main()
