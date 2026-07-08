from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import uuid

from app.core.database import get_db
from app.api.deps import get_current_user
from app.models.user import User, UserRole
from app.models.branch import Branch, FootfallRecord, Transaction, StaffSchedule
from app.schemas.dashboard import (
    KPISummary,
    HourlyFootfall,
    Alert,
    BranchBenchmark,
    TransactionSummary,
    StaffUtilization,
)
from app.services.analytics_service import (
    calculate_network_kpis,
    calculate_branch_kpis,
    detect_anomalies,
    get_benchmark_rankings,
    _data_ceiling,
    _tx_ceiling,
)
from app.services.audit_service import log_action

router = APIRouter()


def _scope_branch_filter(user: User):
    if user.role in (UserRole.ADMIN, UserRole.EXECUTIVE):
        return None
    if user.role == UserRole.REGIONAL_SUPERVISOR:
        return ("region", user.region)
    if user.role == UserRole.BRANCH_MANAGER:
        return ("branch_id", user.branch_id)
    return None


@router.get("/overview", response_model=KPISummary)
async def get_overview(
    branch_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if branch_id and current_user.role == UserRole.BRANCH_MANAGER:
        if str(branch_id) != str(current_user.branch_id):
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Access denied")

    if branch_id:
        kpis = await calculate_branch_kpis(branch_id, db)
        kpis["active_branches"] = 1
        kpis["active_alerts"] = 0
        kpis["transaction_change_pct"] = 0.0
    else:
        kpis = await calculate_network_kpis(db)

    alerts = await detect_anomalies(db)

    return KPISummary(
        total_footfall_today=kpis.get("total_footfall_today", 0),
        avg_wait_time_minutes=kpis.get("avg_wait_time_minutes", 0.0),
        transactions_today=kpis.get("transactions_today", 0),
        staff_utilization_pct=kpis.get("staff_utilization_pct", 0.0),
        active_branches=kpis.get("active_branches", 1),
        active_alerts=len(alerts),
        footfall_change_pct=kpis.get("footfall_change_pct", 0.0),
        transaction_change_pct=kpis.get("transaction_change_pct", 0.0),
    )


@router.get("/footfall/realtime", response_model=List[HourlyFootfall])
async def get_realtime_footfall(
    branch_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ceiling = await _data_ceiling(db)
    cutoff = ceiling - timedelta(hours=24)
    filters = [FootfallRecord.timestamp >= cutoff]

    if branch_id:
        filters.append(FootfallRecord.branch_id == branch_id)
    elif current_user.role == UserRole.BRANCH_MANAGER and current_user.branch_id:
        filters.append(FootfallRecord.branch_id == current_user.branch_id)
    elif current_user.role == UserRole.REGIONAL_SUPERVISOR:
        region_branches = await db.execute(
            select(Branch.id).where(Branch.region == current_user.region)
        )
        branch_ids = [row[0] for row in region_branches.all()]
        if branch_ids:
            filters.append(FootfallRecord.branch_id.in_(branch_ids))

    result = await db.execute(
        select(
            FootfallRecord.timestamp,
            func.sum(FootfallRecord.visitor_count).label("visitor_count"),
            FootfallRecord.branch_id,
        )
        .where(and_(*filters))
        .group_by(
            func.date_trunc("hour", FootfallRecord.timestamp),
            FootfallRecord.branch_id,
            FootfallRecord.timestamp,
        )
        .order_by(FootfallRecord.timestamp)
        .limit(200)
    )
    rows = result.all()

    hourly = []
    for row in rows:
        hourly.append(
            HourlyFootfall(
                hour=row[0].hour,
                timestamp=row[0],
                visitor_count=int(row[1] or 0),
                branch_id=str(row[2]),
            )
        )
    return hourly


@router.get("/footfall/historical")
async def get_historical_footfall(
    branch_id: Optional[uuid.UUID] = None,
    granularity: str = Query("daily", regex="^(daily|weekly|monthly)$"),
    days: int = Query(30, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ceiling = await _data_ceiling(db)
    cutoff = ceiling - timedelta(days=days)
    filters = [FootfallRecord.timestamp >= cutoff]

    if branch_id:
        filters.append(FootfallRecord.branch_id == branch_id)
    elif current_user.role == UserRole.BRANCH_MANAGER and current_user.branch_id:
        filters.append(FootfallRecord.branch_id == current_user.branch_id)

    if granularity == "daily":
        trunc = func.date_trunc("day", FootfallRecord.timestamp)
    elif granularity == "weekly":
        trunc = func.date_trunc("week", FootfallRecord.timestamp)
    else:
        trunc = func.date_trunc("month", FootfallRecord.timestamp)

    result = await db.execute(
        select(trunc.label("period"), func.sum(FootfallRecord.visitor_count).label("total"))
        .where(and_(*filters))
        .group_by("period")
        .order_by("period")
    )
    rows = result.all()
    return [{"period": str(r[0]), "visitor_count": int(r[1] or 0)} for r in rows]


@router.get("/transactions/summary", response_model=List[TransactionSummary])
async def get_transaction_summary(
    branch_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Use transaction-specific ceiling: footfall records may be 1-2 days ahead
    # of transactions (nighttime ticks inflate footfall ceiling while transactions
    # only exist during banking hours).  Using footfall ceiling returns 0 txns.
    tx_ref = await _tx_ceiling(db)
    today_start = tx_ref.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end   = tx_ref.replace(hour=23, minute=59, second=59, microsecond=999999)
    filters = [Transaction.timestamp >= today_start, Transaction.timestamp <= today_end]

    if branch_id:
        filters.append(Transaction.branch_id == branch_id)
    elif current_user.role == UserRole.BRANCH_MANAGER and current_user.branch_id:
        filters.append(Transaction.branch_id == current_user.branch_id)

    result = await db.execute(
        select(
            Transaction.transaction_type,
            func.count().label("count"),
            func.avg(Transaction.duration_minutes).label("avg_duration"),
        )
        .where(and_(*filters))
        .group_by(Transaction.transaction_type)
        .order_by(func.count().desc())
    )
    rows = result.all()

    total = sum(r[1] for r in rows)
    summaries = []
    for row in rows:
        summaries.append(
            TransactionSummary(
                transaction_type=row[0],
                count=row[1],
                percentage=round((row[1] / total * 100) if total > 0 else 0, 2),
                avg_duration_minutes=round(float(row[2] or 0), 2),
            )
        )
    return summaries


@router.get("/staff/utilization", response_model=List[StaffUtilization])
async def get_staff_utilization(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ceiling = await _data_ceiling(db)
    today = ceiling.date()
    today_start = ceiling.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = ceiling.replace(hour=23, minute=59, second=59, microsecond=999999)

    branch_query = select(Branch).where(Branch.is_active == True)
    if current_user.role == UserRole.REGIONAL_SUPERVISOR:
        branch_query = branch_query.where(Branch.region == current_user.region)
    elif current_user.role == UserRole.BRANCH_MANAGER:
        branch_query = branch_query.where(Branch.id == current_user.branch_id)

    branches_result = await db.execute(branch_query)
    branches = branches_result.scalars().all()

    utilizations = []
    for branch in branches:
        footfall_result = await db.execute(
            select(func.sum(FootfallRecord.visitor_count))
            .where(
                and_(
                    FootfallRecord.branch_id == branch.id,
                    FootfallRecord.timestamp >= today_start,
                    FootfallRecord.timestamp <= today_end,
                )
            )
        )
        total_footfall = int(footfall_result.scalar() or 0)

        staff_result = await db.execute(
            select(StaffSchedule).where(
                and_(StaffSchedule.branch_id == branch.id, StaffSchedule.date == today)
            ).limit(1)
        )
        schedule = staff_result.scalar_one_or_none()
        staff_on_duty = schedule.staff_on_duty if schedule else 0
        tellers_active = schedule.tellers_active if schedule else 3

        utilization = 0.0
        if tellers_active > 0:
            visitors_per_teller = total_footfall / tellers_active
            utilization = min(100.0, (visitors_per_teller / 30) * 100)

        visitors_per_teller_display = total_footfall / tellers_active if tellers_active > 0 else 0

        utilizations.append(
            StaffUtilization(
                branch_id=str(branch.id),
                branch_name=branch.name,
                staff_on_duty=staff_on_duty,
                tellers_active=tellers_active,
                utilization_pct=round(utilization, 2),
                visitors_per_teller=round(visitors_per_teller_display, 2),
            )
        )

    return sorted(utilizations, key=lambda x: x.utilization_pct, reverse=True)


@router.get("/benchmarks", response_model=List[BranchBenchmark])
async def get_benchmarks(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rankings = await get_benchmark_rankings(db)

    if current_user.role == UserRole.REGIONAL_SUPERVISOR:
        rankings = [r for r in rankings if r.get("region") == current_user.region]
    elif current_user.role == UserRole.BRANCH_MANAGER:
        rankings = [r for r in rankings if r["branch_id"] == str(current_user.branch_id)]

    return [BranchBenchmark(**r) for r in rankings]


@router.get("/alerts", response_model=List[Alert])
async def get_alerts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    alerts = await detect_anomalies(db)

    if current_user.role == UserRole.REGIONAL_SUPERVISOR:
        branch_result = await db.execute(
            select(Branch.id).where(Branch.region == current_user.region)
        )
        branch_ids = {str(row[0]) for row in branch_result.all()}
        alerts = [a for a in alerts if a["branch_id"] in branch_ids]
    elif current_user.role == UserRole.BRANCH_MANAGER:
        alerts = [a for a in alerts if a["branch_id"] == str(current_user.branch_id)]

    return [Alert(**a) for a in alerts]
