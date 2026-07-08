"""
POST /api/predict/footfall  — LightGBM-based staffing planner endpoint.

Supports:
  view="day"   — 9-hour banking-hours breakdown for a single date
  view="week"  — 7-day summary + heatmap
  view="month" — full-month daily totals with CI bands

Timezone: all date/time logic uses Pakistan Standard Time (PKT = UTC+5).
Banking hours are always 9 AM – 5 PM PKT (hours 9–17 inclusive).
Never uses datetime.now() without PKT conversion.
"""

from __future__ import annotations

import calendar
import logging
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User, UserRole
from app.models.branch import Branch
from app.services import lgb_service

logger = logging.getLogger(__name__)
router = APIRouter()

# ── Pakistan Standard Time (UTC+5, no DST) ───────────────────────────────────
try:
    from zoneinfo import ZoneInfo
    PKT = ZoneInfo("Asia/Karachi")
except (ImportError, KeyError):
    PKT = timezone(timedelta(hours=5))   # fallback if tzdata not installed

BANKING_END_HOUR = 17   # 5 PM — last banking hour


def _now_pkt() -> datetime:
    return datetime.now(PKT)


def _today_pkt() -> date:
    return _now_pkt().date()


# ── request / response models ─────────────────────────────────────────────────

class PredictRequest(BaseModel):
    branch:     str
    date:       Optional[str] = None   # YYYY-MM-DD  (day / week views)
    month:      Optional[str] = None   # YYYY-MM     (month view)
    is_holiday: bool = False
    view:       str  = "day"           # "day" | "week" | "month"

    @field_validator("view")
    @classmethod
    def _v_view(cls, v: str) -> str:
        if v not in ("day", "week", "month"):
            raise ValueError("view must be 'day', 'week', or 'month'")
        return v

    @field_validator("branch")
    @classmethod
    def _v_branch(cls, v: str) -> str:
        if v not in lgb_service.BRANCH_ENC:
            raise ValueError(f"Unknown branch city: {v}")
        return v


class HourResult(BaseModel):
    hour:                  int
    hour_label:            str
    base_footfall:         int
    adjusted_footfall:     int
    ci_lower:              int
    ci_upper:              int
    weather_multiplier:    float
    weather_condition:     str
    weather_icon:          str
    ramadan_multiplier:    float
    juma_multiplier:       float
    final_multiplier:      float
    multiplier_breakdown:  str
    recommended_tellers:   int
    tellers_worst_case:    int
    expected_wait_minutes: float
    traffic_intensity:     float
    queue_status:          str
    queue_color:           str


class DailySummary(BaseModel):
    total_footfall:     int
    peak_hour:          str
    peak_footfall:      int
    max_tellers_needed: int
    avg_wait_minutes:   float


class WeeklyDay(BaseModel):
    date:               str
    day_name:           str
    total_footfall:     int
    ci_lower:           int
    ci_upper:           int
    peak_hour:          str
    peak_footfall:      int
    max_tellers_needed: int
    avg_wait_minutes:   float
    weather_summary:    str
    is_friday:          bool
    is_holiday:         bool


class WeeklyHeatmap(BaseModel):
    hours:         List[int]
    day_labels:    List[str]
    teller_counts: List[List[int]]
    status_colors: List[List[str]]


class MonthlyDay(BaseModel):
    date:               str
    day_name:           str
    day_short:          str
    day_of_month:       int
    total_footfall:     int
    ci_lower:           int
    ci_upper:           int
    peak_hour:          str
    peak_footfall:      int
    max_tellers_needed: int
    avg_wait_minutes:   float
    is_friday:          bool
    is_holiday:         bool
    is_ramadan:         bool
    holiday_name:       Optional[str]
    notes:              str


class MonthlySummary(BaseModel):
    month_label:        str
    total_footfall:     int
    avg_daily_footfall: int
    busiest_day:        str
    busiest_footfall:   int
    quietest_day:       str
    quietest_footfall:  int
    max_tellers_needed: int


class PredictResponse(BaseModel):
    branch:           str
    date:             str
    weather_summary:  str
    holiday_detected: Optional[str]
    using_dummy:      bool
    pkt_now_hour:     int
    pkt_today:        str
    redirect_message: Optional[str]          = None
    # day view
    hours:            Optional[List[HourResult]] = None
    daily_summary:    Optional[DailySummary]     = None
    # week view
    weekly_days:      Optional[List[WeeklyDay]]  = None
    weekly_heatmap:   Optional[WeeklyHeatmap]    = None
    # month view
    monthly_days:     Optional[List[MonthlyDay]] = None
    monthly_summary:  Optional[MonthlySummary]   = None


# ── endpoint ──────────────────────────────────────────────────────────────────
@router.post("/footfall", response_model=PredictResponse)
async def predict_footfall(
    body:         PredictRequest,
    request:      Request,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
):
    """
    Predict footfall + staffing plan for a branch.

    Banking hours 9 AM–5 PM PKT are always used — never current system time.
    If today in PKT and banking has ended, day-view auto-redirects to tomorrow.
    Branch Managers may only forecast their own branch city.
    """
    # ── Branch Manager restriction ────────────────────────────────────────────
    if current_user.role == UserRole.BRANCH_MANAGER:
        if current_user.branch_id is None:
            raise HTTPException(status_code=403, detail="Branch Manager has no assigned branch")
        result = await db.execute(select(Branch).where(Branch.id == current_user.branch_id))
        bm_branch = result.scalar_one_or_none()
        if bm_branch is None or bm_branch.city != body.branch:
            allowed = bm_branch.city if bm_branch else "unknown"
            raise HTTPException(
                status_code=403,
                detail=f"Branch Managers may only forecast their own branch. Your branch: {allowed}",
            )

    now_pkt   = _now_pkt()
    today_pkt = now_pkt.date()
    pkt_hour  = now_pkt.hour

    redis_client  = getattr(request.app.state, "redis", None)
    using_dummy   = not lgb_service.models_ok
    redirect_msg: Optional[str] = None

    # ── MONTH VIEW ────────────────────────────────────────────────────────────
    if body.view == "month":
        month_str = body.month or today_pkt.strftime("%Y-%m")
        try:
            year, mon = int(month_str[:4]), int(month_str[5:7])
            if not (1 <= mon <= 12):
                raise ValueError
        except (ValueError, IndexError):
            raise HTTPException(status_code=422, detail="Invalid month. Use YYYY-MM.")

        _, days_in_month = calendar.monthrange(year, mon)
        month_label = date(year, mon, 1).strftime("%B %Y")

        # Weather fetched once (cached 3 h in Redis)
        weather = await lgb_service.fetch_weather(
            city=body.branch,
            api_key=getattr(settings, "OPENWEATHER_API_KEY", ""),
            redis_client=redis_client,
        )

        monthly_days: List[MonthlyDay] = []
        for day_num in range(1, days_in_month + 1):
            d            = date(year, mon, day_num)
            holiday_name = lgb_service.detect_holiday(d)
            day_is_hol   = holiday_name is not None and holiday_name != "Ramadan"
            day_is_ram   = holiday_name == "Ramadan"

            notes_parts: List[str] = []
            if day_is_hol:
                notes_parts.append(holiday_name or "Holiday")
            if day_is_ram:
                notes_parts.append("Ramadan")
            if d.weekday() == 4:
                notes_parts.append("Juma -15%")

            hours = lgb_service.predict_hours(
                branch=body.branch,
                d=d,
                is_holiday=day_is_hol,
                weather_mult=weather["multiplier"],
                weather_condition=weather["condition"],
                weather_icon=weather["icon"],
            )
            summary = lgb_service.build_daily_summary(hours)
            peak    = max(hours, key=lambda h: h["adjusted_footfall"])
            ci_lo   = sum(h["ci_lower"]  for h in hours)
            ci_hi   = sum(h["ci_upper"]  for h in hours)

            monthly_days.append(MonthlyDay(
                date=str(d),
                day_name=d.strftime("%A"),
                day_short=d.strftime("%a"),
                day_of_month=day_num,
                total_footfall=summary["total_footfall"],
                ci_lower=ci_lo,
                ci_upper=ci_hi,
                peak_hour=peak["hour_label"],
                peak_footfall=peak["adjusted_footfall"],
                max_tellers_needed=summary["max_tellers_needed"],
                avg_wait_minutes=summary["avg_wait_minutes"],
                is_friday=(d.weekday() == 4),
                is_holiday=day_is_hol,
                is_ramadan=day_is_ram,
                holiday_name=holiday_name if day_is_hol else None,
                notes=" · ".join(notes_parts),
            ))

        # Exclude holidays from busiest/quietest to get meaningful workday stats
        workdays = [d for d in monthly_days if not d.is_holiday] or monthly_days
        busiest  = max(workdays, key=lambda d: d.total_footfall)
        quietest = min(workdays, key=lambda d: d.total_footfall)
        total_ff = sum(d.total_footfall for d in monthly_days)
        avg_ff   = round(total_ff / len(monthly_days)) if monthly_days else 0
        max_tel  = max((d.max_tellers_needed for d in monthly_days), default=0)

        return PredictResponse(
            branch=body.branch,
            date=month_str,
            weather_summary=weather["summary"],
            holiday_detected=None,
            using_dummy=using_dummy,
            pkt_now_hour=pkt_hour,
            pkt_today=str(today_pkt),
            monthly_days=monthly_days,
            monthly_summary=MonthlySummary(
                month_label=month_label,
                total_footfall=total_ff,
                avg_daily_footfall=avg_ff,
                busiest_day=busiest.date,
                busiest_footfall=busiest.total_footfall,
                quietest_day=quietest.date,
                quietest_footfall=quietest.total_footfall,
                max_tellers_needed=max_tel,
            ),
        )

    # ── parse date for day / week views ───────────────────────────────────────
    date_str = body.date or str(today_pkt)
    try:
        pred_date = date.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format. Use YYYY-MM-DD.")

    # ── today outside-banking-hours redirect (day view only) ─────────────────
    # Redirect to tomorrow when:
    #   • after 5 PM  (pkt_hour >= 17) — banking day is over
    #   • before 9 AM (pkt_hour <  9 ) — banking hasn't opened; show next day
    if body.view == "day" and pred_date == today_pkt and (
        pkt_hour >= BANKING_END_HOUR or pkt_hour < 9
    ):
        pred_date    = today_pkt + timedelta(days=1)
        date_str     = str(pred_date)
        redirect_msg = (
            "Outside banking hours (9 AM–5 PM PKT). "
            "Showing forecast for tomorrow instead."
        )

    # ── weather ───────────────────────────────────────────────────────────────
    weather = await lgb_service.fetch_weather(
        city=body.branch,
        api_key=getattr(settings, "OPENWEATHER_API_KEY", ""),
        redis_client=redis_client,
    )

    # ── holiday auto-detect ───────────────────────────────────────────────────
    auto_holiday = lgb_service.detect_holiday(pred_date)
    is_holiday   = body.is_holiday or (auto_holiday is not None and auto_holiday != "Ramadan")

    # ── DAY VIEW ──────────────────────────────────────────────────────────────
    if body.view == "day":
        # predict_hours always returns banking hours 9–17 (never uses current time)
        hours   = lgb_service.predict_hours(
            branch=body.branch,
            d=pred_date,
            is_holiday=is_holiday,
            weather_mult=weather["multiplier"],
            weather_condition=weather["condition"],
            weather_icon=weather["icon"],
        )
        summary = lgb_service.build_daily_summary(hours)

        return PredictResponse(
            branch=body.branch,
            date=date_str,
            weather_summary=weather["summary"],
            holiday_detected=auto_holiday,
            using_dummy=using_dummy,
            pkt_now_hour=pkt_hour,
            pkt_today=str(today_pkt),
            redirect_message=redirect_msg,
            hours=[HourResult(**h) for h in hours],
            daily_summary=DailySummary(**summary),
        )

    # ── WEEK VIEW ─────────────────────────────────────────────────────────────
    weekly_days:     List[WeeklyDay]   = []
    heatmap_tellers: List[List[int]]   = [[] for _ in range(9)]
    heatmap_colors:  List[List[str]]   = [[] for _ in range(9)]
    day_labels:      List[str]         = []

    for offset in range(7):
        d = pred_date + timedelta(days=offset)

        day_weather      = await lgb_service.fetch_weather(
            city=body.branch,
            api_key=getattr(settings, "OPENWEATHER_API_KEY", ""),
            redis_client=redis_client,
        )
        day_auto_holiday = lgb_service.detect_holiday(d)
        day_is_holiday   = day_auto_holiday is not None and day_auto_holiday != "Ramadan"

        day_hours   = lgb_service.predict_hours(
            branch=body.branch,
            d=d,
            is_holiday=day_is_holiday,
            weather_mult=day_weather["multiplier"],
            weather_condition=day_weather["condition"],
            weather_icon=day_weather["icon"],
        )
        day_summary = lgb_service.build_daily_summary(day_hours)
        peak        = max(day_hours, key=lambda h: h["adjusted_footfall"])
        ci_lo       = sum(h["ci_lower"] for h in day_hours)
        ci_hi       = sum(h["ci_upper"] for h in day_hours)

        day_labels.append(d.strftime("%a %b %d").replace(" 0", " "))

        weekly_days.append(WeeklyDay(
            date=str(d),
            day_name=d.strftime("%A"),
            total_footfall=day_summary["total_footfall"],
            ci_lower=ci_lo,
            ci_upper=ci_hi,
            peak_hour=peak["hour_label"],
            peak_footfall=peak["adjusted_footfall"],
            max_tellers_needed=day_summary["max_tellers_needed"],
            avg_wait_minutes=day_summary["avg_wait_minutes"],
            weather_summary=day_weather["summary"],
            is_friday=(d.weekday() == 4),
            is_holiday=day_is_holiday,
        ))

        for row_idx, h in enumerate(day_hours):
            heatmap_tellers[row_idx].append(h["recommended_tellers"])
            heatmap_colors[row_idx].append(h["queue_color"])

    return PredictResponse(
        branch=body.branch,
        date=date_str,
        weather_summary=weather["summary"],
        holiday_detected=auto_holiday,
        using_dummy=using_dummy,
        pkt_now_hour=pkt_hour,
        pkt_today=str(today_pkt),
        weekly_days=weekly_days,
        weekly_heatmap=WeeklyHeatmap(
            hours=list(range(9, 18)),
            day_labels=day_labels,
            teller_counts=heatmap_tellers,
            status_colors=heatmap_colors,
        ),
    )
