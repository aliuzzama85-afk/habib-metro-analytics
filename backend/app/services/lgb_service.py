"""
LightGBM-based footfall prediction service.

Models loaded at startup:
  lgb_model.pkl  — point prediction (LGBMRegressor, R²=0.918, MAE=2.533)
  lgb_lo.pkl     — quantile 0.10  (lower bound of 80% CI)
  lgb_hi.pkl     — quantile 0.90  (upper bound of 80% CI)

Historical anchor:
  real_hourly_footfall_features.csv — seed lag/rolling features at runtime
"""

from __future__ import annotations

import json
import logging
import math
import os
from datetime import date, timedelta
from typing import Dict, Optional, Tuple

import httpx
import joblib
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# ── paths ─────────────────────────────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR  = os.path.normpath(os.path.join(_THIS_DIR, "..", "..", "models"))

# ── global model state ────────────────────────────────────────────────────────
lgb_model: object  = None
lgb_lo:    object  = None
lgb_hi:    object  = None
hist_data: Optional[pd.DataFrame] = None
models_ok: bool    = False   # exposed so API can set "using_dummy" flag

_city_region_map: Dict[str, str] = {}

# ── label encodings (must match training) ────────────────────────────────────
BRANCH_ENC: Dict[str, int] = {
    "Abbottabad": 0, "Bahawalpur": 1, "Faisalabad": 2,
    "Gujranwala": 3, "Gwadar": 4, "Hub": 5, "Hyderabad": 6,
    "Islamabad": 7, "Karachi": 8, "Khuzdar": 9, "Lahore": 10,
    "Larkana": 11, "Mardan": 12, "Mirpur Khas": 13, "Multan": 14,
    "Okara": 15, "Peshawar": 16, "Quetta": 17,
    "Rahim Yar Khan": 18, "Rawalpindi": 19, "Sahiwal": 20,
    "Sialkot": 21, "Sukkur": 22, "Turbat": 23, "Vehari": 24,
}

REGION_ENC: Dict[str, int] = {
    "Central": 0, "East": 1, "North": 2, "South": 3, "West": 4,
}

FEATURE_ORDER = [
    "HourOfDay", "DayOfWeek", "DayOfMonth", "WeekOfMonth", "Month", "Quarter", "WeekOfYear",
    "IsWeekend", "IsFriday", "IsMonthStart", "IsMonthEnd", "IsSalaryWeek", "IsHoliday",
    "DayBeforeHoliday", "DayAfterHoliday", "IsBankHour", "IsPeakHour", "IsLunchHour",
    "IsMorning", "IsAfternoon",
    "HourSin", "HourCos", "DowSin", "DowCos", "MonthSin", "MonthCos", "WeekSin", "WeekCos",
    "Lag1H", "Lag2H", "Lag3H", "Lag6H", "Lag12H", "Lag24H", "Lag48H",
    "Lag168H", "Lag336H", "Lag720H",
    "Rolling6H", "Rolling12H", "Rolling24H", "Rolling48H", "Rolling168H", "Rolling336H",
    "RollingStd24H", "RollingStd168H",
    "EWM12H", "EWM24H", "EWM168H",
    "WeekendXHour", "HolidayXBankHr", "SalaryXPeakHr", "FridayXLunch",
    "BranchEnc", "RegionEnc",
]

_LAG_ROLLING_COLS = [c for c in FEATURE_ORDER if c.startswith(("Lag", "Rolling", "EWM"))]

# ── public holiday calendar ───────────────────────────────────────────────────
_FIXED_HOLIDAYS = frozenset({(2, 5), (3, 23), (5, 1), (8, 14), (9, 6), (9, 11), (11, 9), (12, 25)})

# (year) → list of (start, end, type)  where type ∈ {"ramadan", "holiday"}
_ISLAMIC: Dict[int, list] = {
    2025: [
        (date(2025, 3,  1), date(2025, 3, 29), "ramadan"),
        (date(2025, 3, 31), date(2025, 4,  2), "holiday"),
        (date(2025, 6,  7), date(2025, 6,  9), "holiday"),
        (date(2025, 7, 14), date(2025, 7, 15), "holiday"),
    ],
    2026: [
        (date(2026, 3,  1), date(2026, 3, 30), "ramadan"),
        (date(2026, 3, 30), date(2026, 4,  1), "holiday"),
        (date(2026, 6,  6), date(2026, 6,  8), "holiday"),
        (date(2026, 7,  4), date(2026, 7,  5), "holiday"),
        (date(2026, 9,  4), date(2026, 9,  4), "holiday"),
    ],
}


def _is_public_holiday(d: date) -> bool:
    if (d.month, d.day) in _FIXED_HOLIDAYS:
        return True
    for start, end, kind in _ISLAMIC.get(d.year, []):
        if kind == "holiday" and start <= d <= end:
            return True
    return False


def detect_holiday(d: date) -> Optional[str]:
    """Return a human-readable holiday name if the date is a holiday, else None."""
    if (d.month, d.day) in _FIXED_HOLIDAYS:
        return "Public Holiday"
    for start, end, kind in _ISLAMIC.get(d.year, []):
        if kind == "ramadan" and start <= d <= end:
            return "Ramadan"
        if kind == "holiday" and start <= d <= end:
            return "Islamic Holiday"
    return None


def _ramadan_multiplier(d: date) -> float:
    for start, end, kind in _ISLAMIC.get(d.year, []):
        if kind == "ramadan" and start <= d <= end:
            return 0.70
    return 1.0


def _juma_multiplier(hour: int, d: date) -> float:
    """Friday 12-13 prayer dip."""
    if d.weekday() == 4 and hour in (12, 13):
        return 0.85
    return 1.0


# ── weather helpers ───────────────────────────────────────────────────────────
def _weather_multiplier_from(condition: str, precip_mm: float, temp_c: Optional[float]) -> float:
    c = condition.lower()
    if "rain" in c or "drizzle" in c:
        if precip_mm < 2:   return 0.85
        if precip_mm <= 10: return 0.75
        return 0.55
    if "fog" in c or "mist" in c or "haze" in c:
        return 0.85
    if temp_c is not None and temp_c > 42:
        return 0.80
    if temp_c is not None and temp_c < 5:
        return 0.88
    return 1.0


def _weather_icon(condition: str) -> str:
    c = condition.lower()
    if "thunder" in c or "storm" in c: return "storm"
    if "rain" in c or "drizzle" in c:  return "rain"
    if "snow" in c:                    return "snow"
    if "fog" in c or "mist" in c:      return "fog"
    if "cloud" in c:                   return "cloudy"
    return "clear"


async def fetch_weather(city: str, api_key: str, redis_client=None) -> dict:
    """
    Fetch weather for a Pakistani city.
    Caches in Redis for 3 hours. Never raises — returns multiplier=1.0 on failure.
    """
    cache_key = f"wx_v1:{city.lower().replace(' ', '_')}"

    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            pass

    fallback = {
        "multiplier": 1.0, "condition": "Clear", "icon": "clear",
        "summary": "Weather unavailable", "temp_c": None, "precip_mm": 0.0, "api_ok": False,
    }

    if not api_key:
        return fallback

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://api.openweathermap.org/data/2.5/forecast",
                params={"q": f"{city},PK", "appid": api_key, "units": "metric"},
            )
        if resp.status_code != 200:
            logger.warning(f"OpenWeatherMap returned {resp.status_code} for {city}")
            return fallback

        data = resp.json()
        slot      = data.get("list", [{}])[0]
        w         = slot.get("weather", [{}])[0]
        main      = slot.get("main", {})
        precip_mm = slot.get("rain", {}).get("3h", 0.0)
        temp_c    = main.get("temp")
        condition = w.get("main", "Clear")
        mult      = _weather_multiplier_from(condition, precip_mm, temp_c)

        parts = [condition]
        if precip_mm > 0:
            parts.append(f"{precip_mm:.1f}mm")
        if temp_c is not None:
            parts.append(f"{temp_c:.0f}°C")

        result = {
            "multiplier": mult,
            "condition":  condition,
            "icon":       _weather_icon(condition),
            "summary":    " ".join(parts),
            "temp_c":     round(temp_c, 1) if temp_c is not None else None,
            "precip_mm":  precip_mm,
            "api_ok":     True,
        }

        if redis_client:
            try:
                await redis_client.setex(cache_key, 10800, json.dumps(result))
            except Exception:
                pass

        return result

    except Exception as exc:
        logger.warning(f"Weather fetch failed for {city}: {exc}")
        return fallback


# ── model loading ─────────────────────────────────────────────────────────────
def load_lgb_models() -> None:
    global lgb_model, lgb_lo, lgb_hi, hist_data, models_ok, _city_region_map
    try:
        # Try lgbm_gulshan.pkl first (spec-preferred), fall back to lgb_model.pkl
        point_path = os.path.join(MODEL_DIR, "lgbm_gulshan.pkl")
        if not os.path.exists(point_path):
            point_path = os.path.join(MODEL_DIR, "lgb_model.pkl")
        lgb_model = joblib.load(point_path)
        lgb_lo    = joblib.load(os.path.join(MODEL_DIR, "lgb_lo.pkl"))
        lgb_hi    = joblib.load(os.path.join(MODEL_DIR, "lgb_hi.pkl"))

        df = pd.read_csv(os.path.join(MODEL_DIR, "real_hourly_footfall_features.csv"))
        df["Hour"] = pd.to_datetime(df["Hour"])
        hist_data = df

        _city_region_map = (
            df.drop_duplicates("BranchCity")
              .set_index("BranchCity")["Region"]
              .to_dict()
        )

        n_branches = df["BranchCity"].nunique()
        logger.info(f"LightGBM models loaded. Branches in CSV: {n_branches}")
        models_ok = True

    except FileNotFoundError as exc:
        logger.warning(f"Model file missing — {exc}. Serving dummy predictions.")
        models_ok = False
    except Exception as exc:
        logger.warning(f"LightGBM load failed — {exc}. Serving dummy predictions.")
        models_ok = False


# ── feature engineering ───────────────────────────────────────────────────────
def _get_lag_features(branch: str) -> Dict[str, float]:
    """Most-recent lag/rolling/EWM features for a branch from the historical CSV."""
    if hist_data is None:
        return {col: 0.0 for col in _LAG_ROLLING_COLS}
    sub = hist_data[hist_data["BranchCity"] == branch].sort_values("Hour", ascending=False)
    if sub.empty:
        return {col: 0.0 for col in _LAG_ROLLING_COLS}
    row = sub.iloc[0]
    return {col: float(row.get(col, 0.0)) for col in _LAG_ROLLING_COLS}


def _build_feature_row(
    branch: str,
    d: date,
    hour: int,
    is_holiday: bool,
    lag_feats: Dict[str, float],
) -> pd.DataFrame:
    """Return a single-row DataFrame with all 55 model features."""
    dow   = d.weekday()          # 0=Mon … 6=Sun
    dom   = d.day
    month = d.month
    woy   = int(d.isocalendar()[1])
    wom   = (dom - 1) // 7 + 1
    qtr   = (month - 1) // 3 + 1

    is_weekend     = int(dow >= 5)
    is_friday      = int(dow == 4)
    is_month_start = int(dom <= 3)
    is_month_end   = int(dom >= 25)
    is_salary_week = int(dom <= 3 or dom >= 25)

    day_before_hol = int(_is_public_holiday(d + timedelta(days=1)))
    day_after_hol  = int(_is_public_holiday(d - timedelta(days=1)))

    is_bank_hour  = int(9 <= hour <= 17)
    is_peak_hour  = int(hour in (10, 11, 12, 15, 16))
    is_lunch_hour = int(hour in (12, 13))
    is_morning    = int(9 <= hour < 12)
    is_afternoon  = int(12 <= hour < 17)

    hour_sin  = math.sin(2 * math.pi * hour / 24)
    hour_cos  = math.cos(2 * math.pi * hour / 24)
    dow_sin   = math.sin(2 * math.pi * dow  / 7)
    dow_cos   = math.cos(2 * math.pi * dow  / 7)
    month_sin = math.sin(2 * math.pi * month / 12)
    month_cos = math.cos(2 * math.pi * month / 12)
    week_sin  = math.sin(2 * math.pi * woy  / 52)
    week_cos  = math.cos(2 * math.pi * woy  / 52)

    region     = _city_region_map.get(branch, "Central")
    branch_enc = BRANCH_ENC.get(branch, 0)
    region_enc = REGION_ENC.get(region, 0)

    row = {
        "HourOfDay": hour, "DayOfWeek": dow, "DayOfMonth": dom,
        "WeekOfMonth": wom, "Month": month, "Quarter": qtr, "WeekOfYear": woy,
        "IsWeekend": is_weekend, "IsFriday": is_friday,
        "IsMonthStart": is_month_start, "IsMonthEnd": is_month_end,
        "IsSalaryWeek": is_salary_week, "IsHoliday": int(is_holiday),
        "DayBeforeHoliday": day_before_hol, "DayAfterHoliday": day_after_hol,
        "IsBankHour": is_bank_hour, "IsPeakHour": is_peak_hour,
        "IsLunchHour": is_lunch_hour, "IsMorning": is_morning, "IsAfternoon": is_afternoon,
        "HourSin": hour_sin,  "HourCos": hour_cos,
        "DowSin":  dow_sin,   "DowCos":  dow_cos,
        "MonthSin": month_sin, "MonthCos": month_cos,
        "WeekSin":  week_sin,  "WeekCos":  week_cos,
        **lag_feats,
        "WeekendXHour":   is_weekend * hour,
        "HolidayXBankHr": int(is_holiday) * is_bank_hour,
        "SalaryXPeakHr":  is_salary_week * is_peak_hour,
        "FridayXLunch":   is_friday * is_lunch_hour,
        "BranchEnc": branch_enc,
        "RegionEnc": region_enc,
    }
    return pd.DataFrame([row])[FEATURE_ORDER]


# ── M/M/c queue model ─────────────────────────────────────────────────────────
def _erlang_c(c: int, rho: float) -> float:
    a = c * rho
    try:
        sum_k = sum((a ** k) / math.factorial(k) for k in range(c))
        last  = (a ** c) / (math.factorial(c) * (1 - rho))
        total = sum_k + last
        return last / total if total > 0 else 1.0
    except (OverflowError, ZeroDivisionError):
        return 1.0


def recommend_tellers(
    footfall: float,
    avg_service_time: float = 60.0 / 6.5,   # μ=6.5 customers/teller/hr → ~9.23 min
) -> Tuple[int, int, float, float, str, str]:
    """
    M/M/c queue model.  Service rate μ=6.5 customers/teller/hour (spec).

    Returns (tellers, tellers_worst_case, wait_minutes, utilization, status, queue_color)
    """
    if footfall <= 0:
        return 1, 1, 0.0, 0.0, "low", "green"

    lambda_ = footfall / 60.0              # arrivals per minute
    mu      = 1.0 / max(avg_service_time, 1.0)  # service rate per teller per minute

    c = max(1, math.ceil(lambda_ / mu))
    for _ in range(60):                    # safety cap
        if lambda_ / (c * mu) < 0.80:
            break
        c += 1

    rho = lambda_ / (c * mu)
    if rho >= 1.0:
        return c, c + 2, 999.9, min(rho, 9.99), "critical", "red"

    ec      = _erlang_c(c, rho)
    wq_min  = ec / (c * mu - lambda_)      # minutes
    wq_min  = round(abs(wq_min), 2)

    # Worst-case: 25% more footfall
    lam_w   = (footfall * 1.25) / 60.0
    c_worst = c
    for _ in range(60):
        if lam_w / (c_worst * mu) < 0.80:
            break
        c_worst += 1

    if   rho <= 0.60: status, color = "low",      "green"
    elif rho <= 0.80: status, color = "optimal",  "blue"
    elif rho <= 0.95: status, color = "busy",      "yellow"
    else:             status, color = "critical",  "red"

    return c, c_worst, wq_min, round(rho, 3), status, color


# ── dummy fallback ─────────────────────────────────────────────────────────────
_DUMMY = {9: 25, 10: 45, 11: 60, 12: 55, 13: 40, 14: 50, 15: 55, 16: 45, 17: 30}


def _dummy_predict(hour: int) -> Tuple[float, float, float]:
    base = float(_DUMMY.get(hour, 30))
    return base, base * 0.70, base * 1.30


# ── core prediction ───────────────────────────────────────────────────────────
def predict_hours(
    branch: str,
    d: date,
    is_holiday: bool,
    weather_mult: float = 1.0,
    weather_condition: str = "Clear",
    weather_icon: str = "clear",
) -> list:
    """
    Predict footfall for banking hours 9 AM–5 PM PKT (hours 9–17).

    Always iterates range(9, 18) — never derives hours from current time.
    The caller (predict.py) is responsible for PKT-aware date selection.
    Returns a list of exactly 9 dicts, one per banking hour.
    """
    lag_feats = _get_lag_features(branch)
    ram_mult  = _ramadan_multiplier(d)
    results   = []

    for hour in range(9, 18):  # 9 AM to 5 PM — banking hours only, always fixed
        if models_ok:
            feat = _build_feature_row(branch, d, hour, is_holiday, lag_feats)
            base = max(0.0, float(lgb_model.predict(feat)[0]))
            lo   = max(0.0, float(lgb_lo.predict(feat)[0]))
            hi   = max(0.0, float(lgb_hi.predict(feat)[0]))
        else:
            base, lo, hi = _dummy_predict(hour)

        juma_mult  = _juma_multiplier(hour, d)
        final_mult = round(weather_mult * ram_mult * juma_mult, 4)

        adj  = max(0, round(base * final_mult))
        adj_lo = max(0, round(lo * final_mult))
        adj_hi = max(0, round(hi * final_mult))

        c, c_worst, wait, rho, status, color = recommend_tellers(adj)

        # Build human-readable multiplier breakdown
        parts = [f"Base:{round(base)}"]
        if weather_mult != 1.0:
            pct = int((1 - weather_mult) * 100)
            parts.append(f"{weather_condition}(-{pct}%)")
        if ram_mult != 1.0:
            parts.append("Ramadan(-30%)")
        if juma_mult != 1.0:
            parts.append("Juma(-15%)")
        parts.append(f"= {adj}")

        hour_label = f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"

        results.append({
            "hour":                 hour,
            "hour_label":           hour_label,
            "base_footfall":        round(base),
            "adjusted_footfall":    adj,
            "ci_lower":             adj_lo,
            "ci_upper":             adj_hi,
            "weather_multiplier":   weather_mult,
            "weather_condition":    weather_condition,
            "weather_icon":         weather_icon,
            "ramadan_multiplier":   ram_mult,
            "juma_multiplier":      juma_mult,
            "final_multiplier":     final_mult,
            "multiplier_breakdown": " × ".join(parts),
            "recommended_tellers":  c,
            "tellers_worst_case":   c_worst,
            "expected_wait_minutes": wait,
            "traffic_intensity":    rho,
            "queue_status":         status,
            "queue_color":          color,
        })

    return results


def build_daily_summary(hours: list) -> dict:
    total   = sum(h["adjusted_footfall"] for h in hours)
    peak    = max(hours, key=lambda h: h["adjusted_footfall"])
    max_tel = max(h["recommended_tellers"] for h in hours)
    avg_wait = round(
        sum(h["expected_wait_minutes"] for h in hours) / len(hours), 1
    ) if hours else 0.0

    return {
        "total_footfall":    total,
        "peak_hour":         peak["hour_label"],
        "peak_footfall":     peak["adjusted_footfall"],
        "max_tellers_needed": max_tel,
        "avg_wait_minutes":  avg_wait,
    }
