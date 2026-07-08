from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text
from datetime import datetime, date, timezone, timedelta
from typing import Dict, List, Any, Optional
import uuid
import logging

from app.models.branch import Branch, FootfallRecord, Transaction, StaffSchedule

logger = logging.getLogger(__name__)

TRANSACTION_TYPES = [
    "CASH_DEPOSIT", "CASH_WITHDRAWAL", "FUND_TRANSFER",
    "ACCOUNT_OPENING", "LOAN_INQUIRY", "UTILITY_PAYMENT", "OTHER"
]


async def _data_ceiling(db: AsyncSession) -> datetime:
    """Return the latest timestamp that has real footfall activity (visitor_count > 0).

    Filtering out zero-visitor records means nighttime simulator ticks
    (bank closed, visitor_count=0) don't shadow the rich CSV historical data.
    Falls back to MAX(timestamp) without the filter, then to now() if empty.
    """
    result = await db.execute(
        select(func.max(FootfallRecord.timestamp))
        .where(FootfallRecord.visitor_count > 0)
    )
    ceiling = result.scalar()
    if ceiling is not None:
        return ceiling
    # Fallback: any record at all
    result2 = await db.execute(select(func.max(FootfallRecord.timestamp)))
    ceiling2 = result2.scalar()
    return ceiling2 if ceiling2 is not None else datetime.now(timezone.utc)


async def _tx_ceiling(db: AsyncSession) -> datetime:
    """Return the latest timestamp in the transactions table.

    The simulator may write transactions 1-2 days behind footfall records
    (footfall is generated for every hour including nighttime ticks while
    transactions only exist for banking hours).  Using the footfall ceiling
    for transaction "today" queries would filter out all transactions for the
    gap period and return 0.  This function provides a transaction-specific
    reference point so KPI counts always reflect the most-recent transaction day.
    """
    result = await db.execute(select(func.max(Transaction.timestamp)))
    ceiling = result.scalar()
    return ceiling if ceiling is not None else await _data_ceiling(db)


def _today_range(ref: datetime = None):
    now = ref if ref is not None else datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    return start, end


def _yesterday_range(ref: datetime = None):
    now = (ref if ref is not None else datetime.now(timezone.utc)) - timedelta(days=1)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    return start, end


async def calculate_branch_kpis(
    branch_id: uuid.UUID,
    db: AsyncSession,
    ref: Optional[datetime] = None,
) -> Dict[str, Any]:
    if ref is None:
        ref = await _data_ceiling(db)
    today_start, today_end = _today_range(ref)
    today_date = ref.date()

    footfall_result = await db.execute(
        select(func.sum(FootfallRecord.visitor_count), func.avg(FootfallRecord.wait_time_minutes))
        .where(
            and_(
                FootfallRecord.branch_id == branch_id,
                FootfallRecord.timestamp >= today_start,
                FootfallRecord.timestamp <= today_end,
            )
        )
    )
    footfall_row = footfall_result.one()
    total_footfall = int(footfall_row[0] or 0)
    avg_wait = round(float(footfall_row[1] or 0), 2)

    # Use transaction-specific ceiling: simulator may lag footfall by 1-2 days
    tx_ref = await _tx_ceiling(db)
    tx_today_start, tx_today_end = _today_range(tx_ref)
    txn_count_result = await db.execute(
        select(func.count())
        .select_from(Transaction)
        .where(
            and_(
                Transaction.branch_id == branch_id,
                Transaction.timestamp >= tx_today_start,
                Transaction.timestamp <= tx_today_end,
            )
        )
    )
    transactions_today = txn_count_result.scalar() or 0

    staff_result = await db.execute(
        select(StaffSchedule)
        .where(
            and_(
                StaffSchedule.branch_id == branch_id,
                StaffSchedule.date == today_date,
            )
        )
        .limit(1)
    )
    schedule = staff_result.scalar_one_or_none()
    staff_utilization = 0.0
    if schedule and schedule.tellers_active > 0:
        visitors_per_teller = total_footfall / schedule.tellers_active
        staff_utilization = min(100.0, (visitors_per_teller / 30) * 100)

    yesterday_start, yesterday_end = _yesterday_range(ref)
    yesterday_footfall_result = await db.execute(
        select(func.sum(FootfallRecord.visitor_count))
        .where(
            and_(
                FootfallRecord.branch_id == branch_id,
                FootfallRecord.timestamp >= yesterday_start,
                FootfallRecord.timestamp <= yesterday_end,
            )
        )
    )
    yesterday_footfall = int(yesterday_footfall_result.scalar() or 0)

    footfall_change = 0.0
    if yesterday_footfall > 0:
        footfall_change = round(((total_footfall - yesterday_footfall) / yesterday_footfall) * 100, 2)

    return {
        "total_footfall_today": total_footfall,
        "avg_wait_time_minutes": avg_wait,
        "transactions_today": transactions_today,
        "staff_utilization_pct": round(staff_utilization, 2),
        "footfall_change_pct": footfall_change,
    }


async def calculate_network_kpis(db: AsyncSession) -> Dict[str, Any]:
    ref = await _data_ceiling(db)
    today_start, today_end = _today_range(ref)
    yesterday_start, yesterday_end = _yesterday_range(ref)

    active_branches_result = await db.execute(
        select(func.count()).select_from(Branch).where(Branch.is_active == True)
    )
    active_branches = active_branches_result.scalar() or 0

    footfall_result = await db.execute(
        select(func.sum(FootfallRecord.visitor_count), func.avg(FootfallRecord.wait_time_minutes))
        .where(
            and_(
                FootfallRecord.timestamp >= today_start,
                FootfallRecord.timestamp <= today_end,
            )
        )
    )
    footfall_row = footfall_result.one()
    total_footfall = int(footfall_row[0] or 0)
    avg_wait = round(float(footfall_row[1] or 0), 2)

    # Use transaction-specific ceiling: simulator may lag footfall by 1-2 days
    tx_ref = await _tx_ceiling(db)
    tx_today_start, tx_today_end = _today_range(tx_ref)
    tx_yesterday_start, tx_yesterday_end = _yesterday_range(tx_ref)

    txn_result = await db.execute(
        select(func.count())
        .select_from(Transaction)
        .where(
            and_(
                Transaction.timestamp >= tx_today_start,
                Transaction.timestamp <= tx_today_end,
            )
        )
    )
    transactions_today = txn_result.scalar() or 0

    yesterday_footfall_result = await db.execute(
        select(func.sum(FootfallRecord.visitor_count))
        .where(
            and_(
                FootfallRecord.timestamp >= yesterday_start,
                FootfallRecord.timestamp <= yesterday_end,
            )
        )
    )
    yesterday_footfall = int(yesterday_footfall_result.scalar() or 0)

    yesterday_txn_result = await db.execute(
        select(func.count())
        .select_from(Transaction)
        .where(
            and_(
                Transaction.timestamp >= tx_yesterday_start,
                Transaction.timestamp <= tx_yesterday_end,
            )
        )
    )
    yesterday_txn = yesterday_txn_result.scalar() or 0

    footfall_change = 0.0
    if yesterday_footfall > 0:
        footfall_change = round(((total_footfall - yesterday_footfall) / yesterday_footfall) * 100, 2)

    txn_change = 0.0
    if yesterday_txn > 0:
        txn_change = round(((transactions_today - yesterday_txn) / yesterday_txn) * 100, 2)

    staff_result = await db.execute(
        select(
            func.sum(StaffSchedule.staff_on_duty),
            func.sum(StaffSchedule.tellers_active),
        ).where(StaffSchedule.date == ref.date())
    )
    staff_row = staff_result.one()
    total_staff = int(staff_row[0] or 0)
    total_tellers = int(staff_row[1] or 0)

    staff_utilization = 0.0
    if total_tellers > 0:
        visitors_per_teller = total_footfall / total_tellers
        staff_utilization = min(100.0, (visitors_per_teller / 30) * 100)

    return {
        "total_footfall_today": total_footfall,
        "avg_wait_time_minutes": avg_wait,
        "transactions_today": transactions_today,
        "staff_utilization_pct": round(staff_utilization, 2),
        "active_branches": active_branches,
        "footfall_change_pct": footfall_change,
        "transaction_change_pct": txn_change,
    }


async def detect_anomalies(db: AsyncSession) -> List[Dict[str, Any]]:
    alerts = []
    ref = await _data_ceiling(db)
    today_start, today_end = _today_range(ref)
    today_date = ref.date()

    branches_result = await db.execute(select(Branch).where(Branch.is_active == True))
    branches = branches_result.scalars().all()

    for branch in branches:
        footfall_result = await db.execute(
            select(func.sum(FootfallRecord.visitor_count), func.avg(FootfallRecord.wait_time_minutes))
            .where(
                and_(
                    FootfallRecord.branch_id == branch.id,
                    FootfallRecord.timestamp >= today_start,
                    FootfallRecord.timestamp <= today_end,
                )
            )
        )
        row = footfall_result.one()
        total_footfall = int(row[0] or 0)
        avg_wait = float(row[1] or 0)

        staff_result = await db.execute(
            select(StaffSchedule).where(
                and_(StaffSchedule.branch_id == branch.id, StaffSchedule.date == today_date)
            ).limit(1)
        )
        schedule = staff_result.scalar_one_or_none()
        tellers = schedule.tellers_active if schedule else 3

        if tellers > 0:
            visitors_per_teller = total_footfall / tellers
            if visitors_per_teller > 40:
                alerts.append({
                    "id": f"understaffed-{branch.id}",
                    "branch_id": str(branch.id),
                    "branch_name": branch.name,
                    "alert_type": "UNDERSTAFFED",
                    "severity": "HIGH" if visitors_per_teller > 60 else "MEDIUM",
                    "message": f"High visitor-to-teller ratio: {visitors_per_teller:.1f} visitors/teller",
                    "value": visitors_per_teller,
                    "threshold": 40.0,
                    "timestamp": ref,
                })

        if avg_wait > 20:
            alerts.append({
                "id": f"highwait-{branch.id}",
                "branch_id": str(branch.id),
                "branch_name": branch.name,
                "alert_type": "HIGH_WAIT_TIME",
                "severity": "CRITICAL" if avg_wait > 35 else "HIGH",
                "message": f"Average wait time is {avg_wait:.1f} minutes",
                "value": avg_wait,
                "threshold": 20.0,
                "timestamp": ref,
            })

    return alerts


async def get_benchmark_rankings(db: AsyncSession) -> List[Dict[str, Any]]:
    ref = await _data_ceiling(db)

    branches_result = await db.execute(select(Branch).where(Branch.is_active == True))
    branches = branches_result.scalars().all()

    rankings = []
    for branch in branches:
        kpis = await calculate_branch_kpis(branch.id, db, ref=ref)
        score = (
            min(kpis["total_footfall_today"] / 200, 1.0) * 40
            + max(0, (30 - kpis["avg_wait_time_minutes"]) / 30) * 30
            + min(kpis["transactions_today"] / 100, 1.0) * 30
        )
        rankings.append({
            "branch_id": str(branch.id),
            "branch_name": branch.name,
            "city": branch.city,
            "region": branch.region,
            "footfall_today": kpis["total_footfall_today"],
            "avg_wait_time": kpis["avg_wait_time_minutes"],
            "transactions_today": kpis["transactions_today"],
            "staff_utilization_pct": kpis["staff_utilization_pct"],
            "performance_score": round(score, 2),
        })

    rankings.sort(key=lambda x: x["performance_score"], reverse=True)
    for i, r in enumerate(rankings):
        r["rank"] = i + 1

    return rankings


async def calculate_staff_utilization(branch_id: uuid.UUID, target_date: date, db: AsyncSession) -> float:
    today_start = datetime.combine(target_date, datetime.min.time()).replace(tzinfo=timezone.utc)
    today_end = datetime.combine(target_date, datetime.max.time()).replace(tzinfo=timezone.utc)

    footfall_result = await db.execute(
        select(func.sum(FootfallRecord.visitor_count))
        .where(
            and_(
                FootfallRecord.branch_id == branch_id,
                FootfallRecord.timestamp >= today_start,
                FootfallRecord.timestamp <= today_end,
            )
        )
    )
    total_footfall = int(footfall_result.scalar() or 0)

    staff_result = await db.execute(
        select(StaffSchedule).where(
            and_(StaffSchedule.branch_id == branch_id, StaffSchedule.date == target_date)
        ).limit(1)
    )
    schedule = staff_result.scalar_one_or_none()
    if not schedule or schedule.tellers_active == 0:
        return 0.0

    visitors_per_teller = total_footfall / schedule.tellers_active
    return min(100.0, round((visitors_per_teller / 30) * 100, 2))
