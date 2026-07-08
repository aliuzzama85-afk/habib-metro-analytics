"""
Branch Analytics service — CSV upload, KPI aggregation, chart data, seed.
"""
from __future__ import annotations

import io
import logging
import random
import uuid as _uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import select, func, and_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.analytics import BranchAnalytics
from app.models.branch import Branch
from app.schemas.analytics import BranchAnalyticsRow, BranchAnalyticsKPIs, AnalyticsChartPoint

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {
    "date",
    "new_accounts_opened",
    "total_deposits_pkr",
    "total_withdrawals_pkr",
    "total_transactions",
}

ALL_COLUMNS = [
    "date", "new_accounts_opened", "total_deposits_pkr", "total_withdrawals_pkr",
    "loans_disbursed_count", "loans_disbursed_amount_pkr", "loan_recoveries_pkr",
    "total_transactions", "active_customers", "ntb_customers", "dormant_accounts",
    "complaints_received", "complaints_resolved", "credit_cards_issued",
    "mobile_banking_enrollments", "teller_count", "target_deposits_pkr",
    "target_loans_pkr", "fee_income_pkr", "cash_discrepancy_incidents",
    "kyc_complete_pct", "npl_ratio", "casa_ratio",
]

NUMERIC_COLS = [c for c in ALL_COLUMNS if c != "date"]


def parse_analytics_csv(content: bytes) -> Tuple[List[BranchAnalyticsRow], List[str]]:
    """Parse operations CSV. Returns (rows, errors)."""
    errors: List[str] = []

    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        return [], [f"Could not parse CSV: {exc}"]

    # Normalize column names
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        return [], [f"Missing required columns: {', '.join(sorted(missing))}"]

    # Add any missing optional columns as None
    for col in ALL_COLUMNS:
        if col not in df.columns:
            df[col] = None

    rows: List[BranchAnalyticsRow] = []
    for i, row in df.iterrows():
        line = i + 2  # 1-indexed + header
        try:
            parsed_date = pd.to_datetime(row["date"]).date()
        except Exception:
            errors.append(f"Row {line}: invalid date '{row['date']}'")
            continue

        def safe_num(val):
            try:
                v = float(val)
                return None if pd.isna(v) else v
            except Exception:
                return None

        rows.append(BranchAnalyticsRow(
            date=parsed_date,
            new_accounts_opened=safe_num(row.get("new_accounts_opened")),
            total_deposits_pkr=safe_num(row.get("total_deposits_pkr")),
            total_withdrawals_pkr=safe_num(row.get("total_withdrawals_pkr")),
            loans_disbursed_count=safe_num(row.get("loans_disbursed_count")),
            loans_disbursed_amount_pkr=safe_num(row.get("loans_disbursed_amount_pkr")),
            loan_recoveries_pkr=safe_num(row.get("loan_recoveries_pkr")),
            total_transactions=safe_num(row.get("total_transactions")),
            active_customers=safe_num(row.get("active_customers")),
            ntb_customers=safe_num(row.get("ntb_customers")),
            dormant_accounts=safe_num(row.get("dormant_accounts")),
            complaints_received=safe_num(row.get("complaints_received")),
            complaints_resolved=safe_num(row.get("complaints_resolved")),
            credit_cards_issued=safe_num(row.get("credit_cards_issued")),
            mobile_banking_enrollments=safe_num(row.get("mobile_banking_enrollments")),
            teller_count=safe_num(row.get("teller_count")),
            target_deposits_pkr=safe_num(row.get("target_deposits_pkr")),
            target_loans_pkr=safe_num(row.get("target_loans_pkr")),
            fee_income_pkr=safe_num(row.get("fee_income_pkr")),
            cash_discrepancy_incidents=safe_num(row.get("cash_discrepancy_incidents")),
            kyc_complete_pct=safe_num(row.get("kyc_complete_pct")),
            npl_ratio=safe_num(row.get("npl_ratio")),
            casa_ratio=safe_num(row.get("casa_ratio")),
        ))

    return rows, errors


async def save_analytics_rows(
    branch_id: str,
    rows: List[BranchAnalyticsRow],
    db: AsyncSession,
) -> Tuple[int, int]:
    """Upsert analytics rows. Returns (inserted, updated)."""
    from sqlalchemy import Table, MetaData
    import uuid as _uuid

    inserted = 0
    updated = 0
    now = datetime.now(timezone.utc)

    for row in rows:
        # Check if record exists for this branch+date
        existing = await db.execute(
            select(BranchAnalytics).where(
                and_(
                    BranchAnalytics.branch_id == branch_id,
                    BranchAnalytics.date == row.date,
                )
            )
        )
        record = existing.scalar_one_or_none()

        data = row.model_dump(exclude={"branch_id", "branch_name"})
        data.pop("date", None)

        if record:
            for k, v in data.items():
                if v is not None:
                    setattr(record, k, v)
            record.updated_at = now
            updated += 1
        else:
            obj = BranchAnalytics(
                id=_uuid.uuid4(),
                branch_id=branch_id,
                date=row.date,
                **{k: v for k, v in data.items() if v is not None},
                created_at=now,
                updated_at=now,
            )
            db.add(obj)
            inserted += 1

    await db.commit()
    return inserted, updated


async def get_analytics_kpis(
    branch_id: str,
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BranchAnalyticsKPIs:
    """Aggregate KPIs across a date range."""
    filters = [BranchAnalytics.branch_id == branch_id]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)

    result = await db.execute(
        select(
            func.coalesce(func.sum(BranchAnalytics.new_accounts_opened), 0),
            func.coalesce(func.sum(BranchAnalytics.total_deposits_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.total_withdrawals_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.loans_disbursed_count), 0),
            func.coalesce(func.sum(BranchAnalytics.loans_disbursed_amount_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.loan_recoveries_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.total_transactions), 0),
            func.coalesce(func.avg(BranchAnalytics.active_customers), 0),
            func.coalesce(func.sum(BranchAnalytics.complaints_received), 0),
            func.coalesce(func.sum(BranchAnalytics.complaints_resolved), 0),
            func.coalesce(func.sum(BranchAnalytics.target_deposits_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.target_loans_pkr), 0),
            func.coalesce(func.avg(BranchAnalytics.casa_ratio), None),
            func.coalesce(func.avg(BranchAnalytics.npl_ratio), None),
            func.count(BranchAnalytics.id),
        ).where(and_(*filters))
    )
    row = result.one()

    (
        new_accounts, deposits, withdrawals, loans_count, loans_amount, recoveries,
        transactions, active_customers, complaints_recv, complaints_res,
        target_dep, target_loans, casa, npl, record_count,
    ) = row

    loan_recovery_rate = (
        round(float(recoveries) / float(loans_amount) * 100, 1)
        if loans_amount and float(loans_amount) > 0 else None
    )
    complaint_resolution = (
        round(float(complaints_res) / float(complaints_recv) * 100, 1)
        if complaints_recv and float(complaints_recv) > 0 else None
    )
    dep_achievement = (
        round(float(deposits) / float(target_dep) * 100, 1)
        if target_dep and float(target_dep) > 0 else None
    )
    loan_achievement = (
        round(float(loans_amount) / float(target_loans) * 100, 1)
        if target_loans and float(target_loans) > 0 else None
    )

    return BranchAnalyticsKPIs(
        new_accounts_opened=float(new_accounts),
        total_deposits_pkr=float(deposits),
        total_withdrawals_pkr=float(withdrawals),
        net_position_pkr=float(deposits) - float(withdrawals),
        loans_disbursed_count=float(loans_count),
        loans_disbursed_amount_pkr=float(loans_amount),
        loan_recovery_rate_pct=loan_recovery_rate,
        total_transactions=float(transactions),
        active_customers=float(active_customers),
        complaints_resolution_rate_pct=complaint_resolution,
        deposit_target_achievement_pct=dep_achievement,
        loan_target_achievement_pct=loan_achievement,
        casa_ratio=float(casa) if casa is not None else None,
        npl_ratio=float(npl) if npl is not None else None,
        record_count=int(record_count),
    )


async def get_analytics_chart_data(
    branch_id: str,
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    group_by: str = "day",  # "day" or "month"
) -> List[AnalyticsChartPoint]:
    filters = [BranchAnalytics.branch_id == branch_id]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)

    result = await db.execute(
        select(BranchAnalytics).where(and_(*filters)).order_by(BranchAnalytics.date)
    )
    records = result.scalars().all()

    if not records:
        return []

    df = pd.DataFrame([{
        "date": r.date,
        "total_deposits_pkr": r.total_deposits_pkr,
        "total_withdrawals_pkr": r.total_withdrawals_pkr,
        "new_accounts_opened": r.new_accounts_opened,
        "total_transactions": r.total_transactions,
        "loans_disbursed_amount_pkr": r.loans_disbursed_amount_pkr,
        "loan_recoveries_pkr": r.loan_recoveries_pkr,
        "complaints_received": r.complaints_received,
        "complaints_resolved": r.complaints_resolved,
        "active_customers": r.active_customers,
        "target_deposits_pkr": r.target_deposits_pkr,
        "target_loans_pkr": r.target_loans_pkr,
    } for r in records])

    df["date"] = pd.to_datetime(df["date"])

    if group_by == "month":
        df["period"] = df["date"].dt.to_period("M").astype(str)
        numeric_cols = [c for c in df.columns if c not in ("date", "period")]
        df = df.groupby("period")[numeric_cols].sum(min_count=1).reset_index()
        df.rename(columns={"period": "date_str"}, inplace=True)
    else:
        df["date_str"] = df["date"].dt.strftime("%Y-%m-%d")

    points = []
    for _, row in df.iterrows():
        def _safe(v):
            return float(v) if v is not None and not pd.isna(v) else None

        points.append(AnalyticsChartPoint(
            date=str(row["date_str"]),
            total_deposits_pkr=_safe(row.get("total_deposits_pkr")),
            total_withdrawals_pkr=_safe(row.get("total_withdrawals_pkr")),
            new_accounts_opened=_safe(row.get("new_accounts_opened")),
            total_transactions=_safe(row.get("total_transactions")),
            loans_disbursed_amount_pkr=_safe(row.get("loans_disbursed_amount_pkr")),
            loan_recoveries_pkr=_safe(row.get("loan_recoveries_pkr")),
            complaints_received=_safe(row.get("complaints_received")),
            complaints_resolved=_safe(row.get("complaints_resolved")),
            active_customers=_safe(row.get("active_customers")),
            target_deposits_pkr=_safe(row.get("target_deposits_pkr")),
            target_loans_pkr=_safe(row.get("target_loans_pkr")),
        ))

    return points


async def get_analytics_records(
    branch_id: str,
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> List[BranchAnalytics]:
    filters = [BranchAnalytics.branch_id == branch_id]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)
    result = await db.execute(
        select(BranchAnalytics).where(and_(*filters)).order_by(BranchAnalytics.date.desc())
    )
    return result.scalars().all()


# ---------------------------------------------------------------------------
# Seed analytics
# ---------------------------------------------------------------------------

def _volume_tier(branch_code: str) -> Dict:
    """Return base daily volume parameters keyed on branch code prefix."""
    prefix = (branch_code or "").upper()[:3]
    # Tier 1 — major metro (South & Central hubs)
    if prefix == "KHI":
        return dict(dep=9_000_000, wd=7_000_000, tx=420, ac=2200, loans=2_500_000, tgt_dep=12_000_000, tgt_loan=6_000_000)
    if prefix == "LHR":
        return dict(dep=7_000_000, wd=5_500_000, tx=350, ac=1900, loans=2_000_000, tgt_dep=10_000_000, tgt_loan=5_000_000)
    # Tier 2 — large cities (North hubs + Central secondaries)
    if prefix in ("ISB", "RWP"):
        return dict(dep=5_500_000, wd=4_200_000, tx=280, ac=1600, loans=1_600_000, tgt_dep=8_000_000, tgt_loan=4_000_000)
    if prefix in ("FSB", "MLT", "PSH"):
        return dict(dep=4_500_000, wd=3_400_000, tx=240, ac=1400, loans=1_400_000, tgt_dep=6_500_000, tgt_loan=3_200_000)
    # Tier 3 — mid-size cities
    if prefix in ("GJR", "SKT", "HYD", "BWP", "QTA"):
        return dict(dep=3_200_000, wd=2_400_000, tx=180, ac=1050, loans=1_000_000, tgt_dep=5_000_000, tgt_loan=2_500_000)
    if prefix in ("SUK", "RYK", "SWL", "ABT", "MRD"):
        return dict(dep=2_500_000, wd=1_900_000, tx=150, ac=900, loans=800_000, tgt_dep=4_000_000, tgt_loan=2_000_000)
    # Tier 4 — small / rural (East & West remotes)
    return dict(dep=1_800_000, wd=1_300_000, tx=110, ac=700, loans=550_000, tgt_dep=2_800_000, tgt_loan=1_400_000)


async def seed_branch_analytics_if_empty(db: AsyncSession) -> int:
    """Generate 180 days of realistic daily analytics for every active branch.
    Only runs when the branch_analytics table is empty."""
    count_result = await db.execute(select(func.count(BranchAnalytics.id)))
    if (count_result.scalar() or 0) > 0:
        return 0

    branch_result = await db.execute(
        select(Branch.id, Branch.code).where(Branch.is_active == True)
    )
    branches = branch_result.all()
    if not branches:
        return 0

    today = date.today()
    start = today - timedelta(days=180)
    now = datetime.now(timezone.utc)
    total = 0

    for branch_id, branch_code in branches:
        tier = _volume_tier(branch_code or "")
        rng = random.Random(hash(branch_code or str(branch_id)) & 0xFFFF_FFFF)

        cur = start
        while cur <= today:
            # Skip Sundays (banks closed)
            if cur.weekday() == 6:
                cur += timedelta(days=1)
                continue

            # Month-end boost on last 3 days
            is_month_end = cur.day >= 28
            mult = rng.uniform(1.15, 1.35) if is_month_end else rng.uniform(0.85, 1.15)
            # Friday boost
            if cur.weekday() == 4:
                mult *= rng.uniform(1.1, 1.3)

            def jitter(base, lo=0.85, hi=1.15):
                return base * mult * rng.uniform(lo, hi)

            dep = jitter(tier["dep"])
            wd = jitter(tier["wd"])
            loans_amt = jitter(tier["loans"])
            tx = max(50, int(jitter(tier["tx"])))
            ac = max(200, int(jitter(tier["ac"])))
            new_acc = rng.randint(5, 25)
            ntb = rng.randint(2, 15)
            dormant = rng.randint(50, 200)
            loans_count = rng.randint(1, 10)
            recoveries = loans_amt * rng.uniform(0.25, 0.65)
            complaints_recv = rng.randint(0, 8)
            complaints_res = min(complaints_recv, rng.randint(0, complaints_recv + 1))
            cc_issued = rng.randint(1, 10)
            mb_enroll = rng.randint(5, 30)
            tellers = rng.randint(4, 8)
            fee_income = dep * rng.uniform(0.005, 0.025)
            disc = rng.randint(0, 2)
            kyc = round(rng.uniform(85.0, 99.0), 1)
            npl = round(rng.uniform(2.0, 8.0), 2)
            casa = round(rng.uniform(40.0, 65.0), 1)

            db.add(BranchAnalytics(
                id=_uuid.uuid4(),
                branch_id=branch_id,
                date=cur,
                new_accounts_opened=new_acc,
                total_deposits_pkr=round(dep, 0),
                total_withdrawals_pkr=round(wd, 0),
                loans_disbursed_count=loans_count,
                loans_disbursed_amount_pkr=round(loans_amt, 0),
                loan_recoveries_pkr=round(recoveries, 0),
                total_transactions=tx,
                active_customers=ac,
                ntb_customers=ntb,
                dormant_accounts=dormant,
                complaints_received=complaints_recv,
                complaints_resolved=complaints_res,
                credit_cards_issued=cc_issued,
                mobile_banking_enrollments=mb_enroll,
                teller_count=tellers,
                target_deposits_pkr=tier["tgt_dep"],
                target_loans_pkr=tier["tgt_loan"],
                fee_income_pkr=round(fee_income, 0),
                cash_discrepancy_incidents=disc,
                kyc_complete_pct=kyc,
                npl_ratio=npl,
                casa_ratio=casa,
                created_at=now,
                updated_at=now,
            ))
            total += 1
            cur += timedelta(days=1)

        # Commit per branch to avoid holding one enormous transaction
        await db.commit()

    logger.info(f"Seeded {total} branch_analytics rows across {len(branches)} branches")
    return total


# ---------------------------------------------------------------------------
# Region & company aggregation
# ---------------------------------------------------------------------------

async def get_region_kpis(
    region: str,
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BranchAnalyticsKPIs:
    branch_res = await db.execute(
        select(Branch.id).where(and_(Branch.region == region, Branch.is_active == True))
    )
    branch_ids = [r[0] for r in branch_res.all()]
    if not branch_ids:
        return _empty_kpis()
    return await _aggregate_kpis(branch_ids, db, start_date, end_date)


async def get_company_kpis(
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> BranchAnalyticsKPIs:
    branch_res = await db.execute(select(Branch.id).where(Branch.is_active == True))
    branch_ids = [r[0] for r in branch_res.all()]
    if not branch_ids:
        return _empty_kpis()
    return await _aggregate_kpis(branch_ids, db, start_date, end_date)


async def get_region_chart_data(
    region: str,
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    group_by: str = "day",
) -> List[AnalyticsChartPoint]:
    branch_res = await db.execute(
        select(Branch.id).where(and_(Branch.region == region, Branch.is_active == True))
    )
    branch_ids = [r[0] for r in branch_res.all()]
    return await _aggregate_chart(branch_ids, db, start_date, end_date, group_by)


async def get_company_chart_data(
    db: AsyncSession,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    group_by: str = "day",
) -> List[AnalyticsChartPoint]:
    branch_res = await db.execute(select(Branch.id).where(Branch.is_active == True))
    branch_ids = [r[0] for r in branch_res.all()]
    return await _aggregate_chart(branch_ids, db, start_date, end_date, group_by)


async def get_branch_rankings(
    db: AsyncSession,
    metric: str = "total_deposits_pkr",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 5,
) -> List[Dict]:
    """Return top+bottom branches by summed metric. Returns list of dicts."""
    allowed = {
        "total_deposits_pkr", "total_withdrawals_pkr", "loans_disbursed_amount_pkr",
        "total_transactions", "new_accounts_opened", "fee_income_pkr",
    }
    if metric not in allowed:
        metric = "total_deposits_pkr"

    col = getattr(BranchAnalytics, metric)
    filters: List = [Branch.is_active == True]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)

    result = await db.execute(
        select(
            Branch.id,
            Branch.code,
            Branch.name,
            Branch.region,
            func.coalesce(func.sum(col), 0).label("value"),
        )
        .join(BranchAnalytics, BranchAnalytics.branch_id == Branch.id, isouter=True)
        .where(and_(*filters))
        .group_by(Branch.id, Branch.code, Branch.name, Branch.region)
        .order_by(func.coalesce(func.sum(col), 0).desc())
    )
    rows = result.all()

    def _row(r):
        return {"id": str(r.id), "code": r.code, "name": r.name, "region": r.region, "value": float(r.value)}

    top = [_row(r) for r in rows[:limit]]
    bottom = [_row(r) for r in rows[-limit:] if rows]
    return {"top": top, "bottom": bottom, "metric": metric}


async def get_regions(db: AsyncSession) -> List[str]:
    result = await db.execute(
        select(Branch.region).where(Branch.is_active == True).distinct()
    )
    return sorted([r[0] for r in result.all() if r[0]])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _empty_kpis() -> BranchAnalyticsKPIs:
    return BranchAnalyticsKPIs(
        new_accounts_opened=0, total_deposits_pkr=0, total_withdrawals_pkr=0,
        net_position_pkr=0, loans_disbursed_count=0, loans_disbursed_amount_pkr=0,
        loan_recovery_rate_pct=None, total_transactions=0, active_customers=0,
        complaints_resolution_rate_pct=None, deposit_target_achievement_pct=None,
        loan_target_achievement_pct=None, casa_ratio=None, npl_ratio=None,
        record_count=0,
    )


async def _aggregate_kpis(
    branch_ids: List,
    db: AsyncSession,
    start_date: Optional[date],
    end_date: Optional[date],
) -> BranchAnalyticsKPIs:
    filters = [BranchAnalytics.branch_id.in_(branch_ids)]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)

    result = await db.execute(
        select(
            func.coalesce(func.sum(BranchAnalytics.new_accounts_opened), 0),
            func.coalesce(func.sum(BranchAnalytics.total_deposits_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.total_withdrawals_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.loans_disbursed_count), 0),
            func.coalesce(func.sum(BranchAnalytics.loans_disbursed_amount_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.loan_recoveries_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.total_transactions), 0),
            func.coalesce(func.avg(BranchAnalytics.active_customers), 0),
            func.coalesce(func.sum(BranchAnalytics.complaints_received), 0),
            func.coalesce(func.sum(BranchAnalytics.complaints_resolved), 0),
            func.coalesce(func.sum(BranchAnalytics.target_deposits_pkr), 0),
            func.coalesce(func.sum(BranchAnalytics.target_loans_pkr), 0),
            func.coalesce(func.avg(BranchAnalytics.casa_ratio), None),
            func.coalesce(func.avg(BranchAnalytics.npl_ratio), None),
            func.count(BranchAnalytics.id),
        ).where(and_(*filters))
    )
    row = result.one()
    (new_acc, dep, wd, loans_cnt, loans_amt, recov, tx, ac,
     comp_recv, comp_res, tgt_dep, tgt_loan, casa, npl, cnt) = row

    return BranchAnalyticsKPIs(
        new_accounts_opened=float(new_acc),
        total_deposits_pkr=float(dep),
        total_withdrawals_pkr=float(wd),
        net_position_pkr=float(dep) - float(wd),
        loans_disbursed_count=float(loans_cnt),
        loans_disbursed_amount_pkr=float(loans_amt),
        loan_recovery_rate_pct=(
            round(float(recov) / float(loans_amt) * 100, 1) if loans_amt and float(loans_amt) > 0 else None
        ),
        total_transactions=float(tx),
        active_customers=float(ac),
        complaints_resolution_rate_pct=(
            round(float(comp_res) / float(comp_recv) * 100, 1) if comp_recv and float(comp_recv) > 0 else None
        ),
        deposit_target_achievement_pct=(
            round(float(dep) / float(tgt_dep) * 100, 1) if tgt_dep and float(tgt_dep) > 0 else None
        ),
        loan_target_achievement_pct=(
            round(float(loans_amt) / float(tgt_loan) * 100, 1) if tgt_loan and float(tgt_loan) > 0 else None
        ),
        casa_ratio=float(casa) if casa is not None else None,
        npl_ratio=float(npl) if npl is not None else None,
        record_count=int(cnt),
    )


async def _aggregate_chart(
    branch_ids: List,
    db: AsyncSession,
    start_date: Optional[date],
    end_date: Optional[date],
    group_by: str,
) -> List[AnalyticsChartPoint]:
    if not branch_ids:
        return []
    filters = [BranchAnalytics.branch_id.in_(branch_ids)]
    if start_date:
        filters.append(BranchAnalytics.date >= start_date)
    if end_date:
        filters.append(BranchAnalytics.date <= end_date)

    result = await db.execute(
        select(BranchAnalytics).where(and_(*filters)).order_by(BranchAnalytics.date)
    )
    records = result.scalars().all()
    if not records:
        return []

    df = pd.DataFrame([{
        "date": r.date,
        "total_deposits_pkr": r.total_deposits_pkr,
        "total_withdrawals_pkr": r.total_withdrawals_pkr,
        "new_accounts_opened": r.new_accounts_opened,
        "total_transactions": r.total_transactions,
        "loans_disbursed_amount_pkr": r.loans_disbursed_amount_pkr,
        "loan_recoveries_pkr": r.loan_recoveries_pkr,
        "complaints_received": r.complaints_received,
        "complaints_resolved": r.complaints_resolved,
        "active_customers": r.active_customers,
        "target_deposits_pkr": r.target_deposits_pkr,
        "target_loans_pkr": r.target_loans_pkr,
    } for r in records])

    df["date"] = pd.to_datetime(df["date"])
    numeric_cols = [c for c in df.columns if c != "date"]

    if group_by == "month":
        df["period"] = df["date"].dt.to_period("M").astype(str)
        df = df.groupby("period")[numeric_cols].sum(min_count=1).reset_index()
        df.rename(columns={"period": "date_str"}, inplace=True)
    else:
        df["date_str"] = df["date"].dt.strftime("%Y-%m-%d")
        df = df.groupby("date_str")[numeric_cols].sum(min_count=1).reset_index()

    points = []
    for _, row in df.iterrows():
        def _s(v):
            return float(v) if v is not None and not pd.isna(v) else None
        points.append(AnalyticsChartPoint(
            date=str(row["date_str"]),
            total_deposits_pkr=_s(row.get("total_deposits_pkr")),
            total_withdrawals_pkr=_s(row.get("total_withdrawals_pkr")),
            new_accounts_opened=_s(row.get("new_accounts_opened")),
            total_transactions=_s(row.get("total_transactions")),
            loans_disbursed_amount_pkr=_s(row.get("loans_disbursed_amount_pkr")),
            loan_recoveries_pkr=_s(row.get("loan_recoveries_pkr")),
            complaints_received=_s(row.get("complaints_received")),
            complaints_resolved=_s(row.get("complaints_resolved")),
            active_customers=_s(row.get("active_customers")),
            target_deposits_pkr=_s(row.get("target_deposits_pkr")),
            target_loans_pkr=_s(row.get("target_loans_pkr")),
        ))
    return points
