"""
Multi-model ML pipeline for footfall prediction.

Key behaviours:
  1. Date-shift: training data (historic CSV, ~2017) is shifted to the
     present day so the model learns patterns anchored to today's date.
  2. Holiday recalculation: after shifting, is_holiday is re-derived
     from correct Pakistani public + Islamic lunar holidays for each
     shifted date's actual calendar year.
  3. Models: RF, GBM, XGBoost, Ridge, Lasso, SVR, LightGBM (optional).
     All tuned with RandomizedSearchCV cv=5.
  4. Metrics: RMSE, MAE, R², MAPE on a time-based 80/20 test split.
  5. Test predictions (up to 120 points) stored as JSON for UI chart.
  6. Best model (lowest RMSE) saved as best_model.joblib.
"""
from __future__ import annotations

import asyncio
import logging
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from functools import partial
from typing import Dict, List, Optional, Set

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import Ridge, Lasso
from sklearn.metrics import (
    mean_squared_error,
    mean_absolute_error,
    r2_score,
    mean_absolute_percentage_error,
)
from sklearn.model_selection import RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.branch import FootfallRecord
from app.models.analytics import MLModelResult

logger = logging.getLogger(__name__)

MODEL_DIR = "/app/ml_models"
FEATURES = [
    "hour_of_day", "day_of_week", "month", "day_of_month",
    "week_of_year", "is_holiday", "lag_1h", "lag_24h", "lag_168h", "roll_7d",
]
TARGET = "visitor_count"

try:
    import lightgbm as lgb
    _HAS_LGB = True
except ImportError:
    _HAS_LGB = False

try:
    import xgboost as xgb
    _HAS_XGB = True
except ImportError:
    _HAS_XGB = False


# ---------------------------------------------------------------------------
# Pakistani holiday calendar
# ---------------------------------------------------------------------------

def _fixed_holidays(year: int) -> Set[date]:
    fixed: Set[date] = set()
    for month, day in [(3, 23), (5, 1), (8, 14), (11, 9), (12, 25)]:
        try:
            fixed.add(date(year, month, day))
        except ValueError:
            pass
    return fixed


def _approx_ramadan_fallback(year: int, holidays: Set[date]) -> None:
    """Rough Ramadan approximation when hijri-converter is unavailable."""
    # Ramadan 2024 started ~10 Mar; shifts ~10.875 days earlier each year
    base_ord = date(2024, 3, 10).toordinal()
    start_ord = base_ord - int((year - 2024) * 10.875)
    start = date.fromordinal(max(start_ord, date(year, 1, 1).toordinal()))
    for i in range(30):
        d = start + timedelta(days=i)
        if d.year == year:
            holidays.add(d)


def _islamic_holidays(year: int) -> Set[date]:
    holidays: Set[date] = set()
    try:
        from hijri_converter import Hijri  # type: ignore
        approx_hy = int((year - 622) * 33 / 32)
        for hy in [approx_hy - 1, approx_hy, approx_hy + 1]:
            if hy <= 0:
                continue
            # Eid ul-Fitr: 1–3 Shawwal (month 10)
            for d in [1, 2, 3]:
                try:
                    g = Hijri(hy, 10, d).to_gregorian()
                    if g.year == year:
                        holidays.add(date(g.year, g.month, g.day))
                except Exception:
                    pass
            # Eid ul-Adha: 10–12 Dhul Hijja (month 12)
            for d in [10, 11, 12]:
                try:
                    g = Hijri(hy, 12, d).to_gregorian()
                    if g.year == year:
                        holidays.add(date(g.year, g.month, g.day))
                except Exception:
                    pass
            # Ashura: 9–10 Muharram (month 1)
            for d in [9, 10]:
                try:
                    g = Hijri(hy, 1, d).to_gregorian()
                    if g.year == year:
                        holidays.add(date(g.year, g.month, g.day))
                except Exception:
                    pass
            # Ramadan: entire month 9
            for d in range(1, 31):
                try:
                    g = Hijri(hy, 9, d).to_gregorian()
                    if g.year == year:
                        holidays.add(date(g.year, g.month, g.day))
                except Exception:
                    pass
    except ImportError:
        _approx_ramadan_fallback(year, holidays)
    return holidays


_holiday_cache: Dict[int, Set[date]] = {}


def _get_pakistan_holidays(year: int) -> Set[date]:
    if year not in _holiday_cache:
        _holiday_cache[year] = _fixed_holidays(year) | _islamic_holidays(year)
    return _holiday_cache[year]


# ---------------------------------------------------------------------------
# Date-shift + holiday recalculation
# ---------------------------------------------------------------------------

def _shift_and_recalculate(records: List[dict]) -> List[dict]:
    """
    Shift all timestamps forward so the latest record aligns with today,
    then recalculate is_holiday for the new date using the correct year's
    Pakistani + Islamic holidays.
    """
    if not records:
        return records

    today = datetime.now(timezone.utc).date()
    max_ts = max(r["timestamp"] for r in records)
    max_date = max_ts.date() if hasattr(max_ts, "date") else max_ts

    shift_days = (today - max_date).days
    if shift_days <= 0:
        return records

    shift = timedelta(days=shift_days)
    year_cache: Dict[int, Set[date]] = {}

    shifted: List[dict] = []
    for r in records:
        new_r = dict(r)
        new_ts = r["timestamp"] + shift
        new_r["timestamp"] = new_ts
        new_date = new_ts.date() if hasattr(new_ts, "date") else new_ts
        yr = new_date.year
        if yr not in year_cache:
            year_cache[yr] = _get_pakistan_holidays(yr)
        new_r["is_holiday"] = int(new_date in year_cache[yr])
        shifted.append(new_r)

    logger.info(f"Date-shifted {len(shifted)} records forward by {shift_days} days")
    return shifted


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------

def _build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values("timestamp").reset_index(drop=True)
    df["month"] = df["timestamp"].dt.month
    df["day_of_month"] = df["timestamp"].dt.day
    df["week_of_year"] = df["timestamp"].dt.isocalendar().week.astype(int)
    df["lag_1h"] = df["visitor_count"].shift(1)
    df["lag_24h"] = df["visitor_count"].shift(24)
    df["lag_168h"] = df["visitor_count"].shift(168)
    df["roll_7d"] = df["visitor_count"].rolling(168, min_periods=24).mean()
    return df.dropna(subset=FEATURES + [TARGET])


# ---------------------------------------------------------------------------
# Model registry
# ---------------------------------------------------------------------------

def _build_model_registry() -> Dict:
    registry: Dict = {
        "RandomForest": {
            "estimator": RandomForestRegressor(random_state=42, n_jobs=-1),
            "params": {
                "n_estimators": [50, 100, 200],
                "max_depth": [None, 5, 10, 20],
                "min_samples_split": [2, 5, 10],
            },
        },
        "GradientBoosting": {
            "estimator": GradientBoostingRegressor(random_state=42),
            "params": {
                "learning_rate": [0.01, 0.05, 0.1, 0.2],
                "n_estimators": [50, 100, 200],
                "max_depth": [3, 5, 7],
                "subsample": [0.7, 0.85, 1.0],
            },
        },
        "Ridge": {
            "estimator": Pipeline([("scaler", StandardScaler()), ("model", Ridge())]),
            "params": {"model__alpha": [0.01, 0.1, 1.0, 10.0, 100.0]},
        },
        "Lasso": {
            "estimator": Pipeline([("scaler", StandardScaler()), ("model", Lasso(max_iter=5000))]),
            "params": {"model__alpha": [0.001, 0.01, 0.1, 1.0, 10.0]},
        },
        "SVR": {
            "estimator": Pipeline([("scaler", StandardScaler()), ("model", SVR())]),
            "params": {
                "model__C": [0.1, 1.0, 10.0, 50.0],
                "model__epsilon": [0.01, 0.1, 0.5],
                "model__kernel": ["rbf", "linear"],
            },
        },
    }

    if _HAS_XGB:
        registry["XGBoost"] = {
            "estimator": xgb.XGBRegressor(random_state=42, verbosity=0, n_jobs=-1),
            "params": {
                "learning_rate": [0.01, 0.05, 0.1, 0.2],
                "n_estimators": [50, 100, 200],
                "max_depth": [3, 5, 7],
                "subsample": [0.7, 0.85, 1.0],
                "colsample_bytree": [0.7, 0.85, 1.0],
            },
        }

    if _HAS_LGB:
        registry["LightGBM"] = {
            "estimator": lgb.LGBMRegressor(random_state=42, verbose=-1),
            "params": {
                "num_leaves": [20, 31, 50, 80],
                "learning_rate": [0.01, 0.05, 0.1],
                "n_estimators": [50, 100, 200],
            },
        }

    return registry


# ---------------------------------------------------------------------------
# Training (CPU-bound — runs in thread pool)
# ---------------------------------------------------------------------------

def _train_sync(branch_id_str: str, records: List[dict]) -> List[Dict]:
    if len(records) < 50:
        raise ValueError(f"Insufficient data: {len(records)} rows (need ≥ 50)")

    df = pd.DataFrame(records)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["is_holiday"] = df["is_holiday"].astype(int)
    df = _build_features(df)

    if len(df) < 30:
        raise ValueError(f"After feature engineering: {len(df)} rows (need ≥ 30)")

    X = df[FEATURES].values
    y = df[TARGET].values

    # Time-based split — last 20% of chronological data = test set
    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]

    test_labels = (
        df["timestamp"].iloc[split:].dt.strftime("%Y-%m-%d %H:00").tolist()[:120]
    )

    os.makedirs(f"{MODEL_DIR}/{branch_id_str}", exist_ok=True)
    registry = _build_model_registry()
    results: List[Dict] = []

    for model_name, cfg in registry.items():
        try:
            search = RandomizedSearchCV(
                cfg["estimator"],
                cfg["params"],
                n_iter=10,
                cv=5,
                scoring="neg_root_mean_squared_error",
                random_state=42,
                n_jobs=-1,
                refit=True,
            )
            search.fit(X_train, y_train)
            best = search.best_estimator_

            y_pred = np.maximum(best.predict(X_test), 0)

            rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
            mae_val = float(mean_absolute_error(y_test, y_pred))
            r2_val = float(r2_score(y_test, y_pred))

            nonzero = y_test != 0
            mape_val = (
                float(mean_absolute_percentage_error(y_test[nonzero], y_pred[nonzero]) * 100)
                if nonzero.sum() > 0 else None
            )

            model_path = f"{MODEL_DIR}/{branch_id_str}/{model_name}.joblib"
            joblib.dump(best, model_path)

            fi = None
            base = best.steps[-1][1] if hasattr(best, "steps") else best
            if hasattr(base, "feature_importances_"):
                fi = {f: round(float(v), 4) for f, v in zip(FEATURES, base.feature_importances_)}

            n = min(120, len(test_labels))
            test_preds = {
                "dates": test_labels[:n],
                "actual": [round(float(v), 1) for v in y_test[:n].tolist()],
                "predicted": [round(float(v), 1) for v in y_pred[:n].tolist()],
            }

            results.append({
                "model_name": model_name,
                "rmse": rmse,
                "mae": mae_val,
                "r2_score": r2_val,
                "mape": mape_val,
                "model_path": model_path,
                "model_params": {str(k): str(v) for k, v in search.best_params_.items()},
                "feature_importance": fi,
                "test_predictions": test_preds,
                "data_points": len(df),
            })
            logger.info(
                f"  {model_name}: RMSE={rmse:.2f}  MAE={mae_val:.2f}  "
                f"R²={r2_val:.3f}" + (f"  MAPE={mape_val:.1f}%" if mape_val else "")
            )
        except Exception as exc:
            logger.warning(f"  {model_name} training failed: {exc}")

    return results


# ---------------------------------------------------------------------------
# Public async API
# ---------------------------------------------------------------------------

async def run_ml_training(branch_id: uuid.UUID, db: AsyncSession) -> List[Dict]:
    """Fetch footfall, shift dates to present, train all models, persist results."""
    result = await db.execute(
        select(
            FootfallRecord.timestamp,
            FootfallRecord.visitor_count,
            FootfallRecord.hour_of_day,
            FootfallRecord.day_of_week,
            FootfallRecord.is_holiday,
        )
        .where(FootfallRecord.branch_id == branch_id)
        .order_by(FootfallRecord.timestamp)
    )
    rows = result.all()

    if not rows:
        raise ValueError("No footfall records found for this branch.")

    records = [
        {
            "timestamp": r.timestamp,
            "visitor_count": r.visitor_count,
            "hour_of_day": r.hour_of_day,
            "day_of_week": r.day_of_week,
            "is_holiday": r.is_holiday,
        }
        for r in rows
    ]

    # Shift historic dates to present + recalculate holidays correctly
    records = _shift_and_recalculate(records)

    loop = asyncio.get_event_loop()
    train_fn = partial(_train_sync, str(branch_id), records)
    model_results = await loop.run_in_executor(None, train_fn)

    if not model_results:
        raise ValueError("All models failed to train.")

    best = min(model_results, key=lambda x: x["rmse"])

    await db.execute(delete(MLModelResult).where(MLModelResult.branch_id == branch_id))

    now = datetime.now(timezone.utc)
    for r in model_results:
        db.add(MLModelResult(
            branch_id=branch_id,
            model_name=r["model_name"],
            rmse=r["rmse"],
            mae=r["mae"],
            r2_score=r["r2_score"],
            mape=r.get("mape"),
            is_best=(r["model_name"] == best["model_name"]),
            model_path=r["model_path"],
            model_params=r.get("model_params"),
            feature_importance=r.get("feature_importance"),
            test_predictions=r.get("test_predictions"),
            data_points=r["data_points"],
            trained_at=now,
        ))

    best_src = best["model_path"]
    best_dst = f"{MODEL_DIR}/{branch_id}/best_model.joblib"
    if os.path.exists(best_src):
        import shutil
        shutil.copy2(best_src, best_dst)

    await db.commit()
    return model_results


async def get_ml_results(branch_id: uuid.UUID, db: AsyncSession) -> List[MLModelResult]:
    result = await db.execute(
        select(MLModelResult)
        .where(MLModelResult.branch_id == branch_id)
        .order_by(MLModelResult.rmse)
    )
    return result.scalars().all()
