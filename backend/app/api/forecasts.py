from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from typing import List, Optional
import io
import math
import pandas as pd
import uuid
from datetime import date, datetime, timedelta

from app.core.database import get_db
from app.api.deps import get_current_user
from app.models.user import User, UserRole
from app.models.branch import Branch, FootfallRecord, Transaction
from app.models.forecast import ForecastResult
from app.schemas.forecast import (
    ForecastResultResponse,
    ForecastAccuracyResponse,
    ForecastComparisonResponse,
    ForecastRequest,
    ForecastChartPoint,
    StaffingRecommendation,
)
from app.schemas.analytics import (
    TokenUploadPreview, TokenHourSummary,
    TokenConfirmRequest, TokenConfirmResponse,
    MLModelResultResponse, MLRetrainResponse,
)
from app.services.forecast_service import (
    run_arima_forecast,
    run_prophet_forecast,
    run_ensemble_forecast,
    save_forecast_results,
    calculate_forecast_accuracy,
)
from app.services.ml_service import run_ml_training, get_ml_results
from app.models.branch import FootfallRecord
from app.models.analytics import MLModelResult


# ── M/M/c queuing helpers ───────────────────────────────────────────────────

def _erlang_c(c: int, a: float) -> float:
    """Erlang C formula — probability a customer must wait (a = λ/μ offered traffic)."""
    if c <= 0 or a <= 0:
        return 0.0
    if a >= c:
        return 1.0
    try:
        num = (a ** c / math.factorial(c)) * (c / (c - a))
        denom = sum(a ** k / math.factorial(k) for k in range(c)) + num
        return num / denom if denom > 0 else 1.0
    except (OverflowError, ZeroDivisionError):
        return 1.0


def _mmc_recommend(
    predicted_footfall: float,
    avg_service_minutes: float = 8.0,
    banking_hours: float = 8.0,
    target_wait_minutes: float = 15.0,
) -> dict:
    arrival_rate = predicted_footfall / banking_hours        # customers / hour
    service_rate = 60.0 / max(avg_service_minutes, 1.0)     # customers / teller / hour
    for c in range(1, 25):
        if arrival_rate < c * service_rate:
            ec = _erlang_c(c, arrival_rate / service_rate)
            wq_hours = ec / (c * service_rate - arrival_rate)
            wq_min = round(wq_hours * 60, 1)
            if wq_min <= target_wait_minutes:
                return {
                    "recommended_tellers": c,
                    "expected_wait_minutes": wq_min,
                    "arrival_rate_per_hour": round(arrival_rate, 1),
                }
    return {
        "recommended_tellers": 24,
        "expected_wait_minutes": None,
        "arrival_rate_per_hour": round(arrival_rate, 1),
    }

router = APIRouter()


def _check_branch_access(user: User, branch: Branch) -> bool:
    if user.role in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.ANALYST):
        return True
    if user.role == UserRole.REGIONAL_SUPERVISOR:
        return branch.region == user.region
    if user.role == UserRole.BRANCH_MANAGER:
        return str(branch.id) == str(user.branch_id)
    return False


@router.get("/{branch_id}/footfall", response_model=List[ForecastResultResponse])
async def get_footfall_forecast(
    branch_id: uuid.UUID,
    days_ahead: int = Query(7, ge=1, le=30),
    model_type: Optional[str] = Query(None, regex="^(ARIMA|PROPHET|ENSEMBLE)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    # Use stored forecast dates as the anchor — avoids the live-simulator
    # pushing _data_ceiling to the current calendar year while forecasts
    # are anchored to the end of the CSV training data (2017).
    filters = [ForecastResult.branch_id == branch_id]
    if model_type:
        filters.append(ForecastResult.model_type == model_type)

    forecasts_result = await db.execute(
        select(ForecastResult)
        .where(and_(*filters))
        .order_by(ForecastResult.forecast_date, ForecastResult.model_type)
        .limit(days_ahead * 3)
    )
    forecasts = forecasts_result.scalars().all()

    if not forecasts:
        await _trigger_forecast_generation(branch_id, days_ahead, db)
        forecasts_result = await db.execute(
            select(ForecastResult)
            .where(and_(*filters))
            .order_by(ForecastResult.forecast_date, ForecastResult.model_type)
            .limit(days_ahead * 3)
        )
        forecasts = forecasts_result.scalars().all()

    return forecasts


@router.post("/{branch_id}/generate")
async def generate_forecast(
    branch_id: uuid.UUID,
    body: ForecastRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.REGIONAL_SUPERVISOR):
        raise HTTPException(status_code=403, detail="Insufficient permissions to generate forecasts")

    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    generated = []
    for model in body.models:
        if model == "ARIMA":
            df, cv, params = await run_arima_forecast(branch_id, body.days_ahead, db)
            await save_forecast_results(branch_id, "ARIMA", df, db, cv, params)
            generated.append("ARIMA")
        elif model == "PROPHET":
            df, cv = await run_prophet_forecast(branch_id, body.days_ahead, db)
            await save_forecast_results(branch_id, "PROPHET", df, db, cv)
            generated.append("PROPHET")
        elif model == "ENSEMBLE":
            df, cv = await run_ensemble_forecast(branch_id, body.days_ahead, db)
            await save_forecast_results(branch_id, "ENSEMBLE", df, db, cv)
            generated.append("ENSEMBLE")

    await db.commit()
    return {"message": f"Forecasts generated for models: {generated}", "branch_id": str(branch_id)}


@router.get("/accuracy", response_model=List[ForecastAccuracyResponse])
async def get_forecast_accuracy(
    branch_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if branch_id:
        branches = [branch_id]
    elif current_user.role == UserRole.BRANCH_MANAGER:
        branches = [current_user.branch_id]
    else:
        result = await db.execute(select(Branch.id).where(Branch.is_active == True))
        branches = [row[0] for row in result.all()]

    results = []
    for bid in branches:
        for model_type in ["ARIMA", "PROPHET", "LSTM", "ENSEMBLE"]:
            accuracy = await calculate_forecast_accuracy(bid, model_type, db)
            # Include records with real actuals OR stored cv metrics (mae > 0)
            if accuracy["data_points"] > 0 or accuracy["mae"] > 0:
                results.append(ForecastAccuracyResponse(**accuracy))

    return results


@router.get("/comparison", response_model=List[ForecastComparisonResponse])
async def get_forecast_comparison(
    branch_id: uuid.UUID,
    days_ahead: int = Query(7, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    forecasts_result = await db.execute(
        select(ForecastResult)
        .where(ForecastResult.branch_id == branch_id)
        .order_by(ForecastResult.forecast_date)
        .limit(days_ahead * 3)
    )
    forecasts = forecasts_result.scalars().all()

    by_date = {}
    for f in forecasts:
        d = str(f.forecast_date)
        if d not in by_date:
            by_date[d] = {"forecast_date": f.forecast_date}
        if f.model_type == "ARIMA":
            by_date[d]["arima_prediction"] = f.predicted_footfall
        elif f.model_type == "PROPHET":
            by_date[d]["prophet_prediction"] = f.predicted_footfall
        elif f.model_type == "ENSEMBLE":
            by_date[d]["ensemble_prediction"] = f.predicted_footfall
            by_date[d]["confidence_lower"] = f.confidence_lower
            by_date[d]["confidence_upper"] = f.confidence_upper
        by_date[d]["actual"] = f.actual_footfall

    return [ForecastComparisonResponse(**v) for v in sorted(by_date.values(), key=lambda x: x["forecast_date"])]


@router.get("/{branch_id}/chart-data", response_model=List[ForecastChartPoint])
async def get_chart_data(
    branch_id: uuid.UUID,
    days_ahead: int = Query(7, ge=1, le=30),
    history_days: int = Query(5, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Single unified actual+predicted series for the forecast chart.

    Returns `history_days` of historical actuals anchored to the data ceiling,
    then `days_ahead` of ENSEMBLE predictions.  The ceiling date appears in
    both halves so the two lines share a junction point.
    """
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    # ── ENSEMBLE predictions ──────────────────────────────────────────────────
    # Anchor to the stored forecast dates — _data_ceiling reflects the live
    # simulator (2026) whereas forecasts are anchored to end of CSV data (2017).
    fc_result = await db.execute(
        select(ForecastResult)
        .where(and_(
            ForecastResult.branch_id == branch_id,
            ForecastResult.model_type == "ENSEMBLE",
        ))
        .order_by(ForecastResult.forecast_date)
        .limit(days_ahead)
    )
    forecasts = fc_result.scalars().all()

    if not forecasts:
        return []

    # The day before the first forecast is our "ceiling" — the last historical day.
    first_fc_date = forecasts[0].forecast_date
    ceiling_date = first_fc_date - timedelta(days=1)
    history_start = ceiling_date - timedelta(days=history_days - 1)

    # ── historical actuals ────────────────────────────────────────────────────
    hist_result = await db.execute(
        select(
            func.date_trunc("day", FootfallRecord.timestamp).label("day"),
            func.sum(FootfallRecord.visitor_count).label("total"),
        )
        .where(and_(
            FootfallRecord.branch_id == branch_id,
            FootfallRecord.timestamp >= history_start,
            FootfallRecord.timestamp < datetime.combine(first_fc_date, datetime.min.time()),
        ))
        .group_by("day")
        .order_by("day")
    )
    hist_rows = hist_result.all()
    actual_by_date = {row[0].date(): float(row[1] or 0) for row in hist_rows}

    # ── Build unified timeline ────────────────────────────────────────────────
    points: List[ForecastChartPoint] = []

    # Historical days (before the junction)
    for d_date, actual_val in sorted(actual_by_date.items()):
        if d_date < ceiling_date:
            points.append(ForecastChartPoint(date=str(d_date), actual=actual_val))

    # Junction: last historical day with both actual and first predicted value
    junction_actual = actual_by_date.get(ceiling_date)
    junction_pred = forecasts[0].predicted_footfall
    points.append(ForecastChartPoint(
        date=str(ceiling_date),
        actual=junction_actual,
        predicted=junction_pred,
        lower=forecasts[0].confidence_lower,
        upper=forecasts[0].confidence_upper,
    ))

    # Forecast days
    for fc in forecasts[1:]:
        points.append(ForecastChartPoint(
            date=str(fc.forecast_date),
            predicted=fc.predicted_footfall,
            lower=fc.confidence_lower,
            upper=fc.confidence_upper,
        ))

    return points


@router.get("/{branch_id}/staffing", response_model=List[StaffingRecommendation])
async def get_staffing_recommendations(
    branch_id: uuid.UUID,
    days_ahead: int = Query(7, ge=1, le=30),
    target_wait_minutes: float = Query(15.0, ge=1.0, le=60.0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """M/M/c teller staffing recommendations derived from the ENSEMBLE forecast."""
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    fc_result = await db.execute(
        select(ForecastResult)
        .where(and_(
            ForecastResult.branch_id == branch_id,
            ForecastResult.model_type == "ENSEMBLE",
        ))
        .order_by(ForecastResult.forecast_date)
        .limit(days_ahead)
    )
    forecasts = fc_result.scalars().all()

    # Average service time from historical transaction data
    svc_result = await db.execute(
        select(func.avg(Transaction.duration_minutes))
        .where(Transaction.branch_id == branch_id)
    )
    avg_service = float(svc_result.scalar() or 8.0)
    avg_service = max(avg_service, 1.0)

    recommendations = []
    for fc in forecasts:
        rec = _mmc_recommend(
            predicted_footfall=fc.predicted_footfall,
            avg_service_minutes=avg_service,
            target_wait_minutes=target_wait_minutes,
        )
        recommendations.append(StaffingRecommendation(
            date=str(fc.forecast_date),
            predicted_footfall=round(fc.predicted_footfall, 0),
            **rec,
        ))

    return recommendations


async def _trigger_forecast_generation(branch_id: uuid.UUID, days_ahead: int, db: AsyncSession):
    arima_df,   arima_cv,   arima_params = await run_arima_forecast(branch_id, days_ahead, db)
    prophet_df, prophet_cv               = await run_prophet_forecast(branch_id, days_ahead, db)
    ensemble_df, ensemble_cv             = await run_ensemble_forecast(branch_id, days_ahead, db)

    await save_forecast_results(branch_id, "ARIMA",    arima_df,    db, arima_cv,   arima_params)
    await save_forecast_results(branch_id, "PROPHET",  prophet_df,  db, prophet_cv)
    await save_forecast_results(branch_id, "ENSEMBLE", ensemble_df, db, ensemble_cv)
    await db.commit()


# ── Token CSV upload ─────────────────────────────────────────────────────────

TOKEN_CSV_SAMPLE = (
    "token_number,issued_time,called_time,teller_number\n"
    "1,2026-04-01 09:05:00,2026-04-01 09:22:00,1\n"
    "2,2026-04-01 09:08:00,2026-04-01 09:31:00,2\n"
    "3,2026-04-01 09:12:00,2026-04-01 09:45:00,1\n"
    "4,2026-04-01 10:03:00,2026-04-01 10:18:00,3\n"
    "5,2026-04-01 10:15:00,2026-04-01 10:29:00,2\n"
)


def _parse_token_csv(content: bytes):
    """Parse token queue CSV → (TokenUploadPreview | None, error_str | None)."""
    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        return None, f"Could not parse CSV: {exc}"

    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = {"token_number", "issued_time", "called_time"} - set(df.columns)
    if missing:
        return None, f"Missing columns: {', '.join(sorted(missing))}"

    try:
        df["issued_dt"] = pd.to_datetime(df["issued_time"])
        df["called_dt"] = pd.to_datetime(df["called_time"])
    except Exception as exc:
        return None, f"Datetime parse error: {exc}"

    df["wait_minutes"] = (df["called_dt"] - df["issued_dt"]).dt.total_seconds() / 60
    df = df[df["wait_minutes"] >= 0].copy()
    df["hour"] = df["issued_dt"].dt.hour
    df["date"] = df["issued_dt"].dt.date

    if df.empty:
        return None, "No valid rows after parsing."

    target_date = df["date"].mode()[0]
    df = df[df["date"] == target_date]

    hourly = []
    for hour, grp in df.groupby("hour"):
        hourly.append(TokenHourSummary(
            hour=int(hour),
            timestamp=f"{target_date} {int(hour):02d}:00",
            visitor_count=len(grp),
            avg_wait_minutes=round(float(grp["wait_minutes"].mean()), 1),
            token_count=len(grp),
        ))

    hourly.sort(key=lambda x: x.hour)

    return TokenUploadPreview(
        date=str(target_date),
        total_tokens=len(df),
        hours_covered=len(hourly),
        hourly_breakdown=hourly,
    ), None


@router.get("/token-csv-template")
async def download_token_template(current_user: User = Depends(get_current_user)):
    return StreamingResponse(
        io.BytesIO(TOKEN_CSV_SAMPLE.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=token_data_template.csv"},
    )


@router.post("/{branch_id}/upload-token-csv", response_model=TokenUploadPreview)
async def upload_token_csv(
    branch_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    content = await file.read()
    preview, error = _parse_token_csv(content)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return preview


@router.post("/{branch_id}/confirm-token-data", response_model=TokenConfirmResponse)
async def confirm_token_data(
    branch_id: uuid.UUID,
    body: TokenConfirmRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    target_date = datetime.strptime(body.date, "%Y-%m-%d").date()
    inserted = 0

    for h in body.hourly_data:
        ts = datetime.combine(target_date, datetime.min.time()).replace(hour=h.hour)
        db.add(FootfallRecord(
            id=uuid.uuid4(),
            branch_id=branch_id,
            timestamp=ts,
            visitor_count=h.visitor_count,
            hour_of_day=h.hour,
            day_of_week=ts.weekday(),
            is_holiday=body.is_holiday,
            wait_time_minutes=h.avg_wait_minutes,
        ))
        inserted += h.visitor_count

    await db.commit()
    background_tasks.add_task(_bg_retrain, branch_id)

    return TokenConfirmResponse(
        inserted=inserted,
        message=f"Inserted footfall records for {body.date}.",
        retrain_triggered=True,
    )


async def _bg_retrain(branch_id: uuid.UUID):
    from app.core.database import AsyncSessionLocal
    import logging
    async with AsyncSessionLocal() as db:
        try:
            await run_ml_training(branch_id, db)
        except Exception as exc:
            logging.getLogger(__name__).warning(f"Background ML retrain failed: {exc}")


@router.get("/{branch_id}/ml-comparison", response_model=List[MLModelResultResponse])
async def get_ml_comparison(
    branch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    return await get_ml_results(branch_id, db)


@router.post("/{branch_id}/ml-retrain")
async def retrain_ml_models(
    branch_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.REGIONAL_SUPERVISOR):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    background_tasks.add_task(_bg_retrain, branch_id)
    return {"message": "ML retraining started in background", "branch_id": str(branch_id)}
