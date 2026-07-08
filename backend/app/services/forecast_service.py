"""
forecast_service.py — ML forecasting: Auto-ARIMA, Prophet, LSTM, Ensemble.

Models
------
ARIMA   : pmdarima auto_arima, p/q 0-3, d 0-2, seasonal m=7
PROPHET : Pakistani public holidays + weekly/monthly seasonalities
LSTM    : Global model across all branches (city embedding), 30-day lookback,
          7-day output, trained once and cached on disk
ENSEMBLE: Prophet 40 %, ARIMA 30 %, LSTM 30 % by default; adaptive weights
          based on CV-MAE; graceful single-model fallback

Cross-validation
----------------
ARIMA & Prophet: last 14 days held out.
LSTM           : backtested on chronological test split (2017-01-01 → 2017-08-31);
                 per-branch MAE/RMSE/MAPE stored in forecast_results.
"""

from __future__ import annotations

# ── scipy ↔ statsmodels compatibility shim ───────────────────────────────────
# scipy 1.13+ removed _lazywhere; statsmodels ≤0.14.4 still imports it.
# Restore it before any statsmodels/pmdarima import runs.
try:
    from scipy._lib._util import _lazywhere  # noqa: F401
except ImportError:
    import numpy as _np
    import scipy._lib._util as _scipy_util

    def _lazywhere(cond, arrays, f, fillvalue=None, f2=None):  # type: ignore[misc]
        arrays = _np.broadcast_arrays(*arrays)
        if f2 is not None:
            return _np.where(cond, f(*arrays), f2(*arrays))
        return _np.where(cond, f(*arrays), fillvalue)

    _scipy_util._lazywhere = _lazywhere
# ─────────────────────────────────────────────────────────────────────────────

import asyncio
import logging
import os
import pickle
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.branch import Branch, FootfallRecord
from app.models.forecast import ForecastResult

logger = logging.getLogger(__name__)

# Prophet's CmdStan backend is not thread-safe during initialization.
# Serialize all Prophet fit+predict calls to one at a time.
_prophet_lock = threading.Lock()

# ─── Paths & constants ────────────────────────────────────────────────────────

_THIS_FILE   = Path(__file__).resolve()
# When running in Docker the backend tree lives at /app; on the host it lives
# at .../habib-metro-analytics/backend.  We reach the project root either way
# via DATA_DIR / MODELS_DIR env vars or sensible defaults.
_BACKEND_DIR = _THIS_FILE.parents[2]            # .../backend  (or /app)
_PROJECT_ROOT = _BACKEND_DIR.parent             # .../habib-metro-analytics (or /)

DATA_DIR     = Path(os.getenv("DATA_DIR",    str(_PROJECT_ROOT / "data")))
SPLITS_DIR   = DATA_DIR / "splits"
MODELS_DIR   = Path(os.getenv("MODELS_DIR",  str(_BACKEND_DIR / "models")))

FOOTFALL_CSV  = DATA_DIR / "habibmetro_footfall.csv"
BRANCHES_CSV  = DATA_DIR / "habibmetro_branches_meta.csv"

LSTM_MODEL_PATH = MODELS_DIR / "lstm_global.keras"
LSTM_META_PATH  = MODELS_DIR / "lstm_meta.pkl"

# Chronological split boundaries (inclusive)
TRAIN_END = date(2016, 6, 30)
VAL_START = date(2016, 7, 1)
VAL_END   = date(2016, 12, 31)
TEST_START = date(2017, 1, 1)
TEST_END   = date(2017, 8, 31)

LOOKBACK = 30   # days of history fed into LSTM
HORIZON  = 7    # days predicted per forward pass

CITY_TO_IDX = {"Karachi": 0, "Lahore": 1, "Islamabad": 2, "Peshawar": 3, "Quetta": 4}
N_CITIES    = len(CITY_TO_IDX)

# ─── Pakistani public holidays ────────────────────────────────────────────────

def _build_pakistan_holidays() -> pd.DataFrame:
    rows = []
    for year in range(2010, 2032):
        for ds, name in [
            (f"{year}-02-05", "Kashmir Day"),
            (f"{year}-03-23", "Pakistan Day"),
            (f"{year}-05-01", "Labour Day"),
            (f"{year}-08-14", "Independence Day"),
            (f"{year}-09-06", "Defence Day"),
            (f"{year}-09-11", "Death of Quaid"),
            (f"{year}-11-09", "Iqbal Day"),
            (f"{year}-12-25", "Quaid Birthday"),
        ]:
            rows.append({"holiday": name, "ds": pd.Timestamp(ds)})
    return pd.DataFrame(rows)


_PAKISTAN_HOLIDAYS = _build_pakistan_holidays()

# ─── Data helpers ─────────────────────────────────────────────────────────────

async def _get_training_data(
    branch_id: uuid.UUID,
    db: AsyncSession,
    days: Optional[int] = None,
) -> pd.DataFrame:
    """Fetch hourly footfall for a branch and aggregate to daily.

    When `days` is None (default), ALL available history is returned —
    this is what ARIMA and Prophet want so they can see the full CSV dataset.

    When `days` is set (e.g. LOOKBACK+10 for the LSTM seed window), only the
    most recent `days` days relative to MAX(timestamp) are returned.
    The window is anchored to MAX(timestamp), not wall-clock time, so
    CSV-seeded historical data (ending 2017) is not hidden behind a
    'last N days from today' filter.
    """
    ceiling_result = await db.execute(
        select(func.max(FootfallRecord.timestamp)).where(
            and_(
                FootfallRecord.branch_id == branch_id,
                FootfallRecord.visitor_count > 0,
            )
        )
    )
    ceiling = ceiling_result.scalar()
    if ceiling is None:
        return pd.DataFrame(columns=["ds", "y"])

    filters = [
        FootfallRecord.branch_id == branch_id,
        FootfallRecord.timestamp <= ceiling,
    ]
    if days is not None:
        cutoff = ceiling - timedelta(days=days)
        filters.append(FootfallRecord.timestamp >= cutoff)

    result = await db.execute(
        select(FootfallRecord.timestamp, FootfallRecord.visitor_count)
        .where(and_(*filters))
        .order_by(FootfallRecord.timestamp)
    )
    rows = result.all()
    if not rows:
        return pd.DataFrame(columns=["ds", "y"])

    df = pd.DataFrame(rows, columns=["ds", "y"])
    df["ds"] = pd.to_datetime(df["ds"], utc=True).dt.tz_localize(None)
    df = df.groupby(df["ds"].dt.date)["y"].sum().reset_index()
    df.columns = ["ds", "y"]
    df["ds"] = pd.to_datetime(df["ds"])
    df = df.sort_values("ds").reset_index(drop=True)

    # ── Gap detection: truncate at large gaps (>30 days) ─────────────────────
    # The live simulator generates current-year ticks while historical CSV data
    # ends in 2017.  A 9-year gap would break ARIMA/Prophet.  Keep only the
    # longest contiguous historical block (the part before the first gap ≥ 30 d).
    if len(df) > 1:
        gap_days = df["ds"].diff().dt.days.fillna(1)
        big_gap = gap_days[gap_days > 30]
        if not big_gap.empty:
            cutoff = big_gap.index[0]  # first row AFTER the gap
            if cutoff > 28:            # enough history before the gap
                df = df.iloc[:cutoff].reset_index(drop=True)

    return df


async def _get_branch_city(branch_id: uuid.UUID, db: AsyncSession) -> str:
    result = await db.execute(
        select(Branch.city).where(Branch.id == branch_id)
    )
    city = result.scalar_one_or_none()
    return city or "Karachi"


async def _get_branch_code(branch_id: uuid.UUID, db: AsyncSession) -> str:
    result = await db.execute(
        select(Branch.code).where(Branch.id == branch_id)
    )
    return result.scalar_one_or_none() or ""


_csv_code_to_id: Optional[Dict[str, str]] = None


def _load_csv_code_to_id() -> Dict[str, str]:
    """Return {branch_code → CSV branch_id} from BRANCHES_CSV (cached)."""
    global _csv_code_to_id
    if _csv_code_to_id is not None:
        return _csv_code_to_id
    mapping: Dict[str, str] = {}
    if BRANCHES_CSV.exists():
        try:
            df = pd.read_csv(BRANCHES_CSV, usecols=["branch_id", "branch_code"])
            for _, row in df.iterrows():
                mapping[str(row["branch_code"]).strip()] = str(row["branch_id"]).strip()
        except Exception as e:
            logger.warning(f"Could not load branch CSV mapping: {e}")
    _csv_code_to_id = mapping
    return mapping


# ─── Metric helpers ───────────────────────────────────────────────────────────

def _compute_metrics(actual: np.ndarray, predicted: np.ndarray) -> Dict[str, float]:
    mae  = float(np.mean(np.abs(actual - predicted)))
    rmse = float(np.sqrt(np.mean((actual - predicted) ** 2)))
    nz   = actual != 0
    mape = float(np.mean(np.abs((actual[nz] - predicted[nz]) / actual[nz])) * 100) if nz.any() else 0.0
    return {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape": round(mape, 2)}

# ─── Naive fallback ───────────────────────────────────────────────────────────

def _generate_naive_forecast(
    days_ahead: int,
    base_value: float = 80.0,
    model_type: str = "ARIMA",
    base_date: Optional[date] = None,
) -> pd.DataFrame:
    anchor = base_date if base_date is not None else date.today()
    future_dates  = [anchor + timedelta(days=i + 1) for i in range(days_ahead)]
    day_mult      = {0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.4, 5: 1.6, 6: 0.0}
    predictions   = np.array([base_value * day_mult.get(d.weekday(), 1.0) for d in future_dates])
    return pd.DataFrame({
        "forecast_date":      future_dates,
        "predicted_footfall": predictions,
        "confidence_lower":   predictions * 0.8,
        "confidence_upper":   predictions * 1.2,
        "model_type":         model_type,
    })

# ─── ARIMA ────────────────────────────────────────────────────────────────────

def _fit_auto_arima(series: np.ndarray):
    from pmdarima import auto_arima
    # Non-seasonal ARIMA: Prophet + LSTM already capture seasonality.
    # Keeping the search space small (max_p/q=2) gives fast fits (~5-15s per
    # model) while still adapting to branch-specific autocorrelation structure.
    model = auto_arima(
        series, start_p=1, max_p=2, start_q=0, max_q=2,
        d=None, max_d=2, seasonal=False,
        information_criterion="aic", stepwise=True,
        error_action="ignore", suppress_warnings=True,
    )
    return model, f"ARIMA{model.order}"


def _arima_predict(model, steps: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    pred, conf = model.predict(n_periods=steps, return_conf_int=True, alpha=0.2)
    return np.maximum(pred, 0), np.maximum(conf[:, 0], 0), np.maximum(conf[:, 1], 0)


async def run_arima_forecast(
    branch_id: uuid.UUID, days_ahead: int, db: AsyncSession
) -> Tuple[pd.DataFrame, Dict[str, float], str]:
    base_date = None  # set early so except block can use it for naive anchor
    try:
        df = await _get_training_data(branch_id, db)
        base_date = df["ds"].max().date() if len(df) > 0 else None
        if len(df) < 28:
            return _generate_naive_forecast(days_ahead, model_type="ARIMA", base_date=base_date), \
                   {"mae": 0.0, "rmse": 0.0, "mape": 0.0}, "naive"

        test_size   = 14
        train_s     = df.iloc[:-test_size]["y"].values.astype(float)
        test_actual = df.iloc[-test_size:]["y"].values.astype(float)

        cv_model, _       = await asyncio.to_thread(_fit_auto_arima, train_s)
        cv_pred, _, _     = await asyncio.to_thread(_arima_predict, cv_model, test_size)
        cv_metrics        = _compute_metrics(test_actual, cv_pred)

        full_series       = df["y"].values.astype(float)
        prod_model, order = await asyncio.to_thread(_fit_auto_arima, full_series)
        pred, lo, hi      = await asyncio.to_thread(_arima_predict, prod_model, days_ahead)

        future_dates = [base_date + timedelta(days=i + 1) for i in range(days_ahead)]
        return pd.DataFrame({
            "forecast_date":      future_dates,
            "predicted_footfall": pred,
            "confidence_lower":   lo,
            "confidence_upper":   hi,
            "model_type":         "ARIMA",
        }), cv_metrics, order

    except Exception as e:
        logger.warning(f"ARIMA failed for branch {branch_id}: {e}")
        return _generate_naive_forecast(days_ahead, model_type="ARIMA", base_date=base_date), \
               {"mae": 0.0, "rmse": 0.0, "mape": 0.0}, "naive"

# ─── Prophet ──────────────────────────────────────────────────────────────────

def _fit_and_predict_prophet(train_df: pd.DataFrame, periods: int) -> pd.DataFrame:
    """Fit Prophet and run prediction in one synchronous call.

    Uses a module-level threading.Lock so that at most one Prophet fit runs
    at a time.  Prophet's CmdStan backend is not thread-safe during init;
    serialising fits prevents the 'no stan_backend' error without needing a
    process pool.
    """
    from prophet import Prophet
    with _prophet_lock:
        model = Prophet(
            holidays=_PAKISTAN_HOLIDAYS,
            changepoint_prior_scale=0.05,
            seasonality_prior_scale=10.0,
            interval_width=0.8,
            weekly_seasonality=False,
            yearly_seasonality=True,
        )
        model.add_seasonality(name="weekly",  period=7,    fourier_order=3)
        model.add_seasonality(name="monthly", period=30.5, fourier_order=5)
        model.fit(train_df)
        future = model.make_future_dataframe(periods=periods, freq="D")
        return model.predict(future)


async def run_prophet_forecast(
    branch_id: uuid.UUID, days_ahead: int, db: AsyncSession
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    base_date = None
    try:
        df = await _get_training_data(branch_id, db)
        base_date = df["ds"].max().date() if len(df) > 0 else None
        if len(df) < 28:
            return _generate_naive_forecast(days_ahead, model_type="PROPHET", base_date=base_date), \
                   {"mae": 0.0, "rmse": 0.0, "mape": 0.0}

        test_size   = 14
        train_df    = df.iloc[:-test_size].copy()
        test_actual = df.iloc[-test_size:]["y"].values.astype(float)

        # Run fit+predict in a single thread call to keep Stan objects on one thread
        cv_fc      = await asyncio.to_thread(_fit_and_predict_prophet, train_df, test_size)
        cv_pred    = np.maximum(cv_fc.tail(test_size)["yhat"].values.astype(float), 0)
        cv_metrics = _compute_metrics(test_actual, cv_pred)

        prod_fc    = await asyncio.to_thread(_fit_and_predict_prophet, df.copy(), days_ahead)
        future_rows = prod_fc.tail(days_ahead)

        future_dates = [base_date + timedelta(days=i + 1) for i in range(days_ahead)]
        return pd.DataFrame({
            "forecast_date":      future_dates,
            "predicted_footfall": np.maximum(future_rows["yhat"].values, 0),
            "confidence_lower":   np.maximum(future_rows["yhat_lower"].values, 0),
            "confidence_upper":   np.maximum(future_rows["yhat_upper"].values, 0),
            "model_type":         "PROPHET",
        }), cv_metrics

    except Exception as e:
        logger.warning(f"Prophet failed for branch {branch_id}: {e}")
        return _generate_naive_forecast(days_ahead, model_type="PROPHET", base_date=base_date), \
               {"mae": 0.0, "rmse": 0.0, "mape": 0.0}

# ─── LSTM ─────────────────────────────────────────────────────────────────────

def _make_features(daily_y: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    """
    Build per-day feature matrix: [y_norm, sin_dow, cos_dow, is_holiday, sin_month, cos_month]
    y_norm is NOT applied here — caller must normalise.
    """
    dow   = dates.dayofweek.values
    month = dates.month.values
    # Cyclical encodings
    sin_dow   = np.sin(2 * np.pi * dow   / 7)
    cos_dow   = np.cos(2 * np.pi * dow   / 7)
    sin_month = np.sin(2 * np.pi * month / 12)
    cos_month = np.cos(2 * np.pi * month / 12)
    # is_holiday proxy: Friday(4) or Saturday(5)
    is_holiday = ((dow == 4) | (dow == 5)).astype(float)
    return np.column_stack([daily_y, sin_dow, cos_dow, is_holiday, sin_month, cos_month])


def _make_sequences(
    features: np.ndarray, lookback: int, horizon: int
) -> Tuple[np.ndarray, np.ndarray]:
    """Sliding window → (X, y) arrays."""
    X, y = [], []
    for i in range(lookback, len(features) - horizon + 1):
        X.append(features[i - lookback: i])
        y.append(features[i: i + horizon, 0])   # col 0 = normalised footfall
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def _build_lstm_model(n_features: int = 6) -> "tf.keras.Model":
    from tensorflow import keras

    seq_in    = keras.Input(shape=(LOOKBACK, n_features), name="sequence")
    city_in   = keras.Input(shape=(1,), dtype="int32",    name="city")
    city_emb  = keras.layers.Embedding(N_CITIES, 8, name="city_emb")(city_in)
    city_flat = keras.layers.Flatten()(city_emb)

    x = keras.layers.LSTM(64, return_sequences=True, name="lstm1")(seq_in)
    x = keras.layers.Dropout(0.2)(x)
    x = keras.layers.LSTM(32, name="lstm2")(x)
    x = keras.layers.Dropout(0.2)(x)
    x = keras.layers.Concatenate()([x, city_flat])
    out = keras.layers.Dense(HORIZON, name="output")(x)

    model = keras.Model(inputs=[seq_in, city_in], outputs=out)
    model.compile(optimizer=keras.optimizers.Adam(learning_rate=0.001), loss="mae")
    return model


def _load_daily_from_csv(
    start_date: date, end_date: date
) -> Optional[pd.DataFrame]:
    """Load and daily-aggregate footfall CSV for LSTM training."""
    if not FOOTFALL_CSV.exists():
        return None
    logger.info(f"LSTM: reading {FOOTFALL_CSV} …")
    df = pd.read_csv(FOOTFALL_CSV, parse_dates=["timestamp"])
    df["date"] = df["timestamp"].dt.normalize()
    mask = (df["date"].dt.date >= start_date) & (df["date"].dt.date <= end_date)
    df   = df[mask]
    daily = (
        df.groupby(["branch_id", "date"])["visitor_count"]
        .sum()
        .reset_index()
        .rename(columns={"visitor_count": "y"})
    )
    daily["date"] = pd.to_datetime(daily["date"])
    return daily.sort_values(["branch_id", "date"]).reset_index(drop=True)


def _sync_train_global_lstm() -> None:
    """
    Synchronous: train the global LSTM on the train split, validate on val split,
    evaluate per-branch MAE/RMSE/MAPE on test split.  Saves model + scaler + meta.
    """
    import tensorflow as tf
    from sklearn.preprocessing import MinMaxScaler

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tf.get_logger().setLevel("ERROR")
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

    # ── Load data from CSV (covers full 2013-2017 range) ─────────────────────
    full_df = _load_daily_from_csv(date(2013, 1, 1), TEST_END)
    if full_df is None or full_df.empty:
        logger.error("LSTM: no footfall CSV found — skipping LSTM training.")
        return

    # ── Load branch city mapping ──────────────────────────────────────────────
    branch_city: Dict[str, int] = {}
    if BRANCHES_CSV.exists():
        bdf = pd.read_csv(BRANCHES_CSV)
        # branch_type A–E → derive city from mapping if city col absent
        for col in ("city", "region"):
            if col in bdf.columns:
                for _, row in bdf.iterrows():
                    city_val = str(row.get("city", "")).strip()
                    if city_val in CITY_TO_IDX:
                        branch_city[str(row["branch_id"])] = CITY_TO_IDX[city_val]
                break

    # ── Per-branch scaler + sequence builder ─────────────────────────────────
    scalers: Dict[str, MinMaxScaler] = {}
    X_train_list, y_train_list, city_train_list = [], [], []
    X_val_list,   y_val_list,   city_val_list   = [], [], []

    branches = full_df["branch_id"].unique()
    skipped  = 0

    for bid in branches:
        bdf_full = full_df[full_df["branch_id"] == bid].copy().reset_index(drop=True)

        # Trim to relevant window
        train_mask = bdf_full["date"].dt.date <= TRAIN_END
        val_mask   = (bdf_full["date"].dt.date >= VAL_START) & (bdf_full["date"].dt.date <= VAL_END)

        train_data = bdf_full[train_mask]
        val_data   = bdf_full[val_mask]

        if len(train_data) < LOOKBACK + HORIZON + 5:
            skipped += 1
            continue

        city_idx = branch_city.get(str(bid), 0)

        # Fit scaler on train y
        scaler = MinMaxScaler()
        y_train_raw = train_data["y"].values.reshape(-1, 1)
        scaler.fit(y_train_raw)
        scalers[str(bid)] = scaler

        def make_normed_features(data: pd.DataFrame) -> np.ndarray:
            y_norm = scaler.transform(data["y"].values.reshape(-1, 1)).ravel()
            return _make_features(y_norm, data["date"].dt)

        train_feat = make_normed_features(train_data)
        X_t, y_t   = _make_sequences(train_feat, LOOKBACK, HORIZON)
        X_train_list.append(X_t)
        y_train_list.append(y_t)
        city_train_list.extend([city_idx] * len(X_t))

        if len(val_data) >= LOOKBACK + HORIZON:
            # Prepend last LOOKBACK rows of train for continuity
            context = train_data.tail(LOOKBACK)
            val_context = pd.concat([context, val_data], ignore_index=True)
            val_feat = make_normed_features(val_context)
            X_v, y_v = _make_sequences(val_feat, LOOKBACK, HORIZON)
            X_val_list.append(X_v)
            y_val_list.append(y_v)
            city_val_list.extend([city_idx] * len(X_v))

    if not X_train_list:
        logger.error("LSTM: no training sequences could be built.")
        return

    X_train = np.concatenate(X_train_list).astype(np.float32)
    y_train = np.concatenate(y_train_list).astype(np.float32)
    c_train = np.array(city_train_list, dtype=np.int32)

    logger.info(f"LSTM: {len(X_train):,} train sequences from {len(branches) - skipped} branches")

    # ── Build & train model ───────────────────────────────────────────────────
    from tensorflow import keras

    model = _build_lstm_model(n_features=X_train.shape[2])

    callbacks = [
        keras.callbacks.EarlyStopping(
            monitor="val_loss", patience=10, restore_best_weights=True
        ),
        keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=5, min_lr=1e-5
        ),
    ]

    fit_kwargs: Dict[str, Any] = dict(
        x=[X_train, c_train],
        y=y_train,
        epochs=100,
        batch_size=256,
        verbose=0,
        callbacks=callbacks,
    )

    if X_val_list:
        X_val  = np.concatenate(X_val_list).astype(np.float32)
        y_val  = np.concatenate(y_val_list).astype(np.float32)
        c_val  = np.array(city_val_list,   dtype=np.int32)
        fit_kwargs["validation_data"] = ([X_val, c_val], y_val)

    logger.info("LSTM: training …")
    history = model.fit(**fit_kwargs)
    best_val = min(history.history.get("val_loss", [float("inf")]))
    logger.info(f"LSTM: training complete  (best val_loss={best_val:.4f})")

    # ── Per-branch test evaluation ────────────────────────────────────────────
    branch_metrics: Dict[str, Dict[str, float]] = {}

    for bid in branches:
        bdf_full = full_df[full_df["branch_id"] == bid].copy().reset_index(drop=True)
        test_mask = (bdf_full["date"].dt.date >= TEST_START) & \
                    (bdf_full["date"].dt.date <= TEST_END)
        test_data = bdf_full[test_mask]

        scaler = scalers.get(str(bid))
        if scaler is None or len(test_data) < LOOKBACK + HORIZON:
            continue

        city_idx = branch_city.get(str(bid), 0)

        # Need lookback days before TEST_START for context
        pre_test_mask = bdf_full["date"].dt.date < TEST_START
        pre_test      = bdf_full[pre_test_mask].tail(LOOKBACK)
        if len(pre_test) < LOOKBACK:
            continue

        context = pd.concat([pre_test, test_data], ignore_index=True)

        def norm_feat(data: pd.DataFrame) -> np.ndarray:
            y_norm = scaler.transform(data["y"].values.reshape(-1, 1)).ravel()
            return _make_features(y_norm, data["date"].dt)

        ctx_feat = norm_feat(context)
        X_ctx, _ = _make_sequences(ctx_feat, LOOKBACK, HORIZON)
        if len(X_ctx) == 0:
            continue

        c_ctx   = np.full(len(X_ctx), city_idx, dtype=np.int32)
        preds_n = model.predict([X_ctx, c_ctx], verbose=0)           # (N, HORIZON)
        # Inverse-transform (only the footfall column = col 0)
        preds_raw = scaler.inverse_transform(preds_n.reshape(-1, 1)).reshape(preds_n.shape)
        preds_raw = np.maximum(preds_raw, 0)

        # Flatten predictions and align with actuals
        flat_pred   = preds_raw.ravel()
        test_actuals = test_data["y"].values.astype(float)
        min_len      = min(len(flat_pred), len(test_actuals))

        if min_len < 7:
            continue

        branch_metrics[str(bid)] = _compute_metrics(
            test_actuals[:min_len], flat_pred[:min_len]
        )

    # ── Global fallback metrics (median across branches) ─────────────────────
    if branch_metrics:
        all_mae  = np.median([m["mae"]  for m in branch_metrics.values()])
        all_rmse = np.median([m["rmse"] for m in branch_metrics.values()])
        all_mape = np.median([m["mape"] for m in branch_metrics.values()])
        global_metrics = {
            "mae": round(float(all_mae),  2),
            "rmse": round(float(all_rmse), 2),
            "mape": round(float(all_mape), 2),
        }
        logger.info(
            f"LSTM: global test metrics — "
            f"MAE={global_metrics['mae']:.2f}, "
            f"RMSE={global_metrics['rmse']:.2f}, "
            f"MAPE={global_metrics['mape']:.2f}%"
        )
    else:
        global_metrics = {"mae": 0.0, "rmse": 0.0, "mape": 0.0}

    # ── Save model + metadata ─────────────────────────────────────────────────
    model.save(str(LSTM_MODEL_PATH))
    meta = {
        "scalers":        scalers,
        "branch_city":    branch_city,
        "branch_metrics": branch_metrics,
        "global_metrics": global_metrics,
    }
    with open(LSTM_META_PATH, "wb") as f:
        pickle.dump(meta, f)

    logger.info(f"LSTM: model saved to {LSTM_MODEL_PATH}")
    logger.info(f"LSTM: metrics for {len(branch_metrics)} branches saved to {LSTM_META_PATH}")


_lstm_model_cache: Optional[object] = None
_lstm_meta_cache:  Optional[Dict]   = None


def _load_lstm_artifacts() -> Tuple[Optional[object], Optional[Dict]]:
    global _lstm_model_cache, _lstm_meta_cache
    if _lstm_model_cache is not None:
        return _lstm_model_cache, _lstm_meta_cache
    if not LSTM_MODEL_PATH.exists() or not LSTM_META_PATH.exists():
        return None, None
    try:
        import tensorflow as tf
        _lstm_model_cache = tf.keras.models.load_model(str(LSTM_MODEL_PATH))
        with open(LSTM_META_PATH, "rb") as f:
            _lstm_meta_cache = pickle.load(f)
        logger.info("LSTM: model loaded from disk.")
        return _lstm_model_cache, _lstm_meta_cache
    except Exception as e:
        logger.warning(f"LSTM: failed to load model: {e}")
        return None, None


async def _ensure_lstm_ready() -> None:
    """Train the global LSTM if the model file doesn't exist yet."""
    if LSTM_MODEL_PATH.exists() and LSTM_META_PATH.exists():
        return
    logger.info("LSTM: model not found — starting training (this runs once) …")
    try:
        await asyncio.to_thread(_sync_train_global_lstm)
    except Exception as e:
        logger.error(f"LSTM: training failed: {e}", exc_info=True)


def _sync_lstm_predict_branch(
    recent_y: np.ndarray,
    recent_dates: pd.DatetimeIndex,
    city_idx: int,
    days_ahead: int,
    model: object,
    scaler: object,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Synchronous autoregressive prediction.
    Runs HORIZON days at a time until `days_ahead` is reached.
    Returns (pred, lower, upper) arrays of length days_ahead.
    """
    from sklearn.preprocessing import MinMaxScaler
    import numpy as np

    # Normalise seed sequence
    y_norm = scaler.transform(recent_y.reshape(-1, 1)).ravel()
    # Build feature window for the last LOOKBACK days
    window_y     = y_norm[-LOOKBACK:]
    window_dates = recent_dates[-LOOKBACK:]

    all_preds = []
    current_window_y     = window_y.copy()
    current_window_dates = window_dates

    while len(all_preds) < days_ahead:
        feat   = _make_features(current_window_y, current_window_dates)
        X_in   = feat[-LOOKBACK:][np.newaxis].astype(np.float32)   # (1, LOOKBACK, n_feat)
        c_in   = np.array([[city_idx]], dtype=np.int32)
        pred_n = model.predict([X_in, c_in], verbose=0)[0]          # (HORIZON,)
        pred_r = scaler.inverse_transform(pred_n.reshape(-1, 1)).ravel()
        pred_r = np.maximum(pred_r, 0)
        all_preds.extend(pred_r.tolist())

        # Slide window: append predicted values (normalised)
        next_n = scaler.transform(pred_r.reshape(-1, 1)).ravel()
        last_date = current_window_dates[-1]
        next_dates = pd.date_range(
            start=last_date + pd.Timedelta(days=1), periods=HORIZON, freq="D"
        )
        current_window_y     = np.concatenate([current_window_y, next_n])[-LOOKBACK:]
        current_window_dates = pd.DatetimeIndex(
            list(current_window_dates) + list(next_dates)
        )[-LOOKBACK:]

    pred   = np.array(all_preds[:days_ahead], dtype=float)
    lower  = pred * 0.80
    upper  = pred * 1.20
    return pred, lower, upper


async def run_lstm_forecast(
    branch_id: uuid.UUID, days_ahead: int, db: AsyncSession
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """
    Returns (forecast_df, cv_metrics).
    cv_metrics come from the test-split backtesting done during training.
    Falls back to naive forecast if model unavailable.
    """
    try:
        model, meta = _load_lstm_artifacts()
        if model is None or meta is None:
            raise ValueError("LSTM model not available")

        # Try DB UUID first, then fall back to CSV UUID via branch_code mapping
        bid_str = str(branch_id)
        scaler  = meta["scalers"].get(bid_str)
        if scaler is None:
            code        = await _get_branch_code(branch_id, db)
            csv_id      = _load_csv_code_to_id().get(code)
            if csv_id:
                scaler  = meta["scalers"].get(csv_id)
        if scaler is None:
            raise ValueError(f"No scaler for branch {bid_str}")

        city    = await _get_branch_city(branch_id, db)
        city_idx = CITY_TO_IDX.get(city, 0)

        # Fetch full history (gap detection truncates at last contiguous block,
        # i.e. 2017, not the live-simulator 2026 ceiling) then take tail as seed.
        df = await _get_training_data(branch_id, db)   # days=None → full history
        if len(df) < LOOKBACK:
            raise ValueError("Insufficient history for LSTM seed")

        recent_y     = df["y"].values.astype(float)[-LOOKBACK:]
        recent_dates = pd.DatetimeIndex(df["ds"].values)[-LOOKBACK:]
        base_date    = df["ds"].max().date()

        pred, lower, upper = await asyncio.to_thread(
            _sync_lstm_predict_branch,
            recent_y, recent_dates, city_idx, days_ahead, model, scaler,
        )

        future_dates = [base_date + timedelta(days=i + 1) for i in range(days_ahead)]
        result_df = pd.DataFrame({
            "forecast_date":      future_dates,
            "predicted_footfall": pred,
            "confidence_lower":   lower,
            "confidence_upper":   upper,
            "model_type":         "LSTM",
        })

        cv_metrics = meta["branch_metrics"].get(
            bid_str, meta.get("global_metrics", {"mae": 0.0, "rmse": 0.0, "mape": 0.0})
        )
        return result_df, cv_metrics

    except Exception as e:
        logger.warning(f"LSTM forecast failed for branch {branch_id}: {e}")
        return _generate_naive_forecast(days_ahead, model_type="LSTM"), \
               {"mae": 0.0, "rmse": 0.0, "mape": 0.0}

# ─── Ensemble ─────────────────────────────────────────────────────────────────

def _is_naive(cv: Dict[str, float]) -> bool:
    """True when a model produced no real CV metrics (fell back to naive)."""
    return cv["mae"] == 0.0 and cv["rmse"] == 0.0


def _build_ensemble(
    arima_df:   pd.DataFrame, arima_cv:   Dict[str, float],
    prophet_df: pd.DataFrame, prophet_cv: Dict[str, float],
    lstm_df:    pd.DataFrame, lstm_cv:    Dict[str, float],
    days_ahead: int,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """
    Default weights: Prophet 40 %, ARIMA 30 %, LSTM 30 %.
    Promote LSTM to 40 % (and demote Prophet to 30 %) when LSTM MAPE < Prophet MAPE.
    Falls back gracefully when one or more models are unavailable.
    """
    a_fail = _is_naive(arima_cv)
    p_fail = _is_naive(prophet_cv)
    l_fail = _is_naive(lstm_cv)

    if a_fail and p_fail and l_fail:
        # All failed — use naive
        return _generate_naive_forecast(days_ahead, model_type="ENSEMBLE"), \
               {"mae": 0.0, "rmse": 0.0, "mape": 0.0}

    # Determine raw weights (before fallback normalisation)
    if not a_fail and not p_fail and not l_fail:
        # All three available — adaptive promotion
        if lstm_cv["mape"] > 0 and lstm_cv["mape"] < prophet_cv["mape"]:
            p_w, a_w, l_w = 0.30, 0.30, 0.40   # LSTM wins
        else:
            p_w, a_w, l_w = 0.40, 0.30, 0.30   # Prophet default
    elif a_fail and not p_fail and not l_fail:
        p_w, a_w, l_w = 0.57, 0.0, 0.43
    elif p_fail and not a_fail and not l_fail:
        p_w, a_w, l_w = 0.0, 0.50, 0.50
    elif l_fail and not a_fail and not p_fail:
        # Original 2-model weights
        if arima_cv["mae"] < prophet_cv["mae"]:
            p_w, a_w, l_w = 0.45, 0.55, 0.0
        else:
            p_w, a_w, l_w = 0.55, 0.45, 0.0
    elif not a_fail:
        p_w, a_w, l_w = 0.0, 1.0, 0.0
    elif not p_fail:
        p_w, a_w, l_w = 1.0, 0.0, 0.0
    else:
        p_w, a_w, l_w = 0.0, 0.0, 1.0

    ens_pred = (
        a_w * arima_df["predicted_footfall"].values +
        p_w * prophet_df["predicted_footfall"].values +
        l_w * lstm_df["predicted_footfall"].values
    )
    ens_lo = (
        a_w * arima_df["confidence_lower"].values +
        p_w * prophet_df["confidence_lower"].values +
        l_w * lstm_df["confidence_lower"].values
    )
    ens_hi = (
        a_w * arima_df["confidence_upper"].values +
        p_w * prophet_df["confidence_upper"].values +
        l_w * lstm_df["confidence_upper"].values
    )

    future_dates = arima_df["forecast_date"].tolist()
    ens_df = pd.DataFrame({
        "forecast_date":      future_dates,
        "predicted_footfall": np.maximum(ens_pred, 0),
        "confidence_lower":   np.maximum(ens_lo,   0),
        "confidence_upper":   np.maximum(ens_hi,   0),
        "model_type":         "ENSEMBLE",
    })
    ens_cv = {
        "mae":  round(a_w * arima_cv["mae"]  + p_w * prophet_cv["mae"]  + l_w * lstm_cv["mae"],  2),
        "rmse": round(a_w * arima_cv["rmse"] + p_w * prophet_cv["rmse"] + l_w * lstm_cv["rmse"], 2),
        "mape": round(a_w * arima_cv["mape"] + p_w * prophet_cv["mape"] + l_w * lstm_cv["mape"], 2),
    }
    return ens_df, ens_cv


async def run_ensemble_forecast(
    branch_id: uuid.UUID, days_ahead: int, db: AsyncSession
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """Standalone ensemble — fits all three models then combines."""
    arima_df,   arima_cv,   _ = await run_arima_forecast(branch_id, days_ahead, db)
    prophet_df, prophet_cv    = await run_prophet_forecast(branch_id, days_ahead, db)
    lstm_df,    lstm_cv       = await run_lstm_forecast(branch_id, days_ahead, db)
    return _build_ensemble(
        arima_df, arima_cv, prophet_df, prophet_cv, lstm_df, lstm_cv, days_ahead
    )

# ─── Persistence ──────────────────────────────────────────────────────────────

async def save_forecast_results(
    branch_id:   uuid.UUID,
    model_type:  str,
    predictions: pd.DataFrame,
    db:          AsyncSession,
    cv_metrics:  Optional[Dict[str, float]] = None,
    model_params: Optional[str] = None,
) -> None:
    # Replace ALL existing forecasts for this branch+model — no date filtering —
    # so stale naive forecasts from a previous run never bleed through.
    await db.execute(
        delete(ForecastResult).where(and_(
            ForecastResult.branch_id  == branch_id,
            ForecastResult.model_type == model_type,
        ))
    )
    mae  = cv_metrics.get("mae")  if cv_metrics else None
    rmse = cv_metrics.get("rmse") if cv_metrics else None
    mape = cv_metrics.get("mape") if cv_metrics else None

    for _, row in predictions.iterrows():
        db.add(ForecastResult(
            branch_id          = branch_id,
            model_type         = model_type,
            forecast_date      = row["forecast_date"],
            predicted_footfall = float(row["predicted_footfall"]),
            confidence_lower   = float(row["confidence_lower"]),
            confidence_upper   = float(row["confidence_upper"]),
            mae                = mae,
            rmse               = rmse,
            mape               = mape,
            model_params       = model_params,
        ))
    await db.flush()

# ─── Accuracy ─────────────────────────────────────────────────────────────────

async def calculate_forecast_accuracy(
    branch_id: uuid.UUID, model_type: str, db: AsyncSession
) -> Dict[str, Any]:
    """
    Prefer records with actual_footfall back-filled; fall back to stored CV metrics.
    """
    result = await db.execute(
        select(ForecastResult).where(and_(
            ForecastResult.branch_id   == branch_id,
            ForecastResult.model_type  == model_type,
            ForecastResult.actual_footfall.isnot(None),
        ))
    )
    records = result.scalars().all()

    if records:
        actuals   = np.array([r.actual_footfall for r in records])
        predicted = np.array([r.predicted_footfall for r in records])
        return {
            "branch_id":   branch_id,
            "model_type":  model_type,
            **_compute_metrics(actuals, predicted),
            "data_points": len(records),
            "source":      "actuals",
        }

    recent = await db.execute(
        select(ForecastResult)
        .where(and_(
            ForecastResult.branch_id  == branch_id,
            ForecastResult.model_type == model_type,
            ForecastResult.mae.isnot(None),
        ))
        .order_by(ForecastResult.created_at.desc())
        .limit(1)
    )
    rec = recent.scalars().first()
    if rec:
        return {
            "branch_id":   branch_id,
            "model_type":  model_type,
            "mae":         rec.mae  or 0.0,
            "rmse":        rec.rmse or 0.0,
            "mape":        rec.mape or 0.0,
            "data_points": 0,
            "source":      "cross_validation",
        }

    return {
        "branch_id":   branch_id,
        "model_type":  model_type,
        "mae": 0.0, "rmse": 0.0, "mape": 0.0,
        "data_points": 0, "source": "none",
    }

# ─── Bulk forecast generation ─────────────────────────────────────────────────

async def forecast_single_branch(
    branch_id: uuid.UUID,
    days_ahead: int = 30,
    db: Optional[AsyncSession] = None,
) -> None:
    """Re-run ARIMA + Prophet + LSTM + Ensemble for one branch and persist results.

    If `db` is provided the caller is responsible for committing; otherwise this
    function opens its own session and commits internally.
    """
    from app.core.database import AsyncSessionLocal

    async def _run(session: AsyncSession) -> None:
        arima_df,   arima_cv,   arima_params = await run_arima_forecast(branch_id, days_ahead, session)
        prophet_df, prophet_cv               = await run_prophet_forecast(branch_id, days_ahead, session)
        lstm_df,    lstm_cv                  = await run_lstm_forecast(branch_id, days_ahead, session)
        ensemble_df, ensemble_cv             = _build_ensemble(
            arima_df, arima_cv, prophet_df, prophet_cv, lstm_df, lstm_cv, days_ahead
        )
        await save_forecast_results(branch_id, "ARIMA",    arima_df,    session, arima_cv,   arima_params)
        await save_forecast_results(branch_id, "PROPHET",  prophet_df,  session, prophet_cv)
        await save_forecast_results(branch_id, "LSTM",     lstm_df,     session, lstm_cv)
        await save_forecast_results(branch_id, "ENSEMBLE", ensemble_df, session, ensemble_cv)
        await session.commit()

    if db is not None:
        await _run(db)
    else:
        async with AsyncSessionLocal() as session:
            await _run(session)


async def generate_all_forecasts(days_ahead: int = 30) -> None:
    """
    Train LSTM once (if needed), then iterate all active branches running
    ARIMA + Prophet + LSTM + Ensemble.  Each branch commits independently.
    Max 5 branches run concurrently.
    """
    from app.core.database import AsyncSessionLocal

    # ── Ensure LSTM model exists (trains synchronously in a thread) ───────────
    await _ensure_lstm_ready()

    # ── Fetch branch list ─────────────────────────────────────────────────────
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Branch.id, Branch.code).where(Branch.is_active == True)
        )
        branches: List[Tuple[uuid.UUID, str]] = result.all()

    total = len(branches)
    logger.info(f"Forecast generation started — {total} branches, {days_ahead}-day horizon")

    semaphore = asyncio.Semaphore(3)  # 3 concurrent branches to limit CPU/memory pressure

    async def _forecast_branch(idx: int, branch_id: uuid.UUID, branch_code: str) -> None:
        async with semaphore:
            logger.info(f"Forecasting branch {idx}/{total} ({branch_code})")
            async with AsyncSessionLocal() as db:
                try:
                    arima_df,   arima_cv,   arima_params = await run_arima_forecast(
                        branch_id, days_ahead, db
                    )
                    prophet_df, prophet_cv = await run_prophet_forecast(
                        branch_id, days_ahead, db
                    )
                    lstm_df,    lstm_cv    = await run_lstm_forecast(
                        branch_id, days_ahead, db
                    )
                    ensemble_df, ensemble_cv = _build_ensemble(
                        arima_df, arima_cv,
                        prophet_df, prophet_cv,
                        lstm_df, lstm_cv,
                        days_ahead,
                    )

                    await save_forecast_results(branch_id, "ARIMA",    arima_df,    db, arima_cv,    arima_params)
                    await save_forecast_results(branch_id, "PROPHET",  prophet_df,  db, prophet_cv)
                    await save_forecast_results(branch_id, "LSTM",     lstm_df,     db, lstm_cv)
                    await save_forecast_results(branch_id, "ENSEMBLE", ensemble_df, db, ensemble_cv)

                    await db.commit()
                    logger.info(
                        f"Branch {branch_code} done — "
                        f"ARIMA MAE={arima_cv['mae']:.1f}  "
                        f"Prophet MAE={prophet_cv['mae']:.1f}  "
                        f"LSTM MAE={lstm_cv['mae']:.1f}"
                    )
                except Exception as exc:
                    await db.rollback()
                    logger.error(f"Forecast failed for {branch_code}: {exc}", exc_info=True)

    tasks = [
        _forecast_branch(idx + 1, bid, code)
        for idx, (bid, code) in enumerate(branches)
    ]
    await asyncio.gather(*tasks)
    logger.info("Forecast generation complete.")
