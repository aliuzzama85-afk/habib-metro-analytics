"""
Branch Analytics API — daily operations CSV upload, KPIs, chart data.
"""
from __future__ import annotations

import io
import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import get_current_user
from app.models.user import User, UserRole
from app.models.branch import Branch
from app.schemas.analytics import (
    BranchAnalyticsUploadResponse,
    BranchAnalyticsResponse,
    BranchAnalyticsKPIs,
    AnalyticsChartPoint,
)
from app.services.branch_analytics_service import (
    parse_analytics_csv,
    save_analytics_rows,
    get_analytics_kpis,
    get_analytics_chart_data,
    get_analytics_records,
    get_region_kpis,
    get_region_chart_data,
    get_company_kpis,
    get_company_chart_data,
    get_branch_rankings,
    get_regions,
    seed_branch_analytics_if_empty,
)
from sqlalchemy import select

router = APIRouter()

SAMPLE_CSV = """\
date,new_accounts_opened,total_deposits_pkr,total_withdrawals_pkr,loans_disbursed_count,loans_disbursed_amount_pkr,loan_recoveries_pkr,total_transactions,active_customers,ntb_customers,dormant_accounts,complaints_received,complaints_resolved,credit_cards_issued,mobile_banking_enrollments,teller_count,target_deposits_pkr,target_loans_pkr,fee_income_pkr,cash_discrepancy_incidents,kyc_complete_pct,npl_ratio,casa_ratio
2026-04-01,12,4500000,2100000,3,1200000,450000,280,1850,8,42,3,3,5,14,8,5000000,1500000,85000,0,92.5,2.1,58.3
2026-04-02,8,3800000,1900000,2,800000,300000,245,1820,5,40,2,2,3,11,8,5000000,1500000,72000,0,93.1,2.0,58.5
2026-04-03,15,5200000,2400000,4,1800000,600000,320,1870,12,38,4,4,7,16,8,5000000,1500000,95000,1,91.8,1.9,59.1
"""


def _assert_branch_access(user: User, branch: Branch) -> None:
    if user.role in (UserRole.ADMIN, UserRole.EXECUTIVE):
        return
    if user.role == UserRole.REGIONAL_SUPERVISOR and branch.region == user.region:
        return
    if user.role == UserRole.BRANCH_MANAGER and str(branch.id) == str(user.branch_id):
        return
    if user.role == UserRole.ANALYST:
        return
    raise HTTPException(status_code=403, detail="Access denied to this branch")


@router.get("/sample-template")
async def download_sample_template(current_user: User = Depends(get_current_user)):
    """Download a sample operations CSV template."""
    return StreamingResponse(
        io.BytesIO(SAMPLE_CSV.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=branch_analytics_template.csv"},
    )


# ── Region-level endpoints ──────────────────────────────────────────────────
# IMPORTANT: these literal-path routes must be registered BEFORE the
# /{branch_id}/... parameterised routes, otherwise FastAPI/Starlette will
# try to match e.g. "company" or "regions" as a branch_id UUID and return 422.

@router.get("/regions", response_model=List[str])
async def list_regions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_regions(db)


@router.get("/region/{region}/kpis", response_model=BranchAnalyticsKPIs)
async def get_region_kpis_endpoint(
    region: str,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.REGIONAL_SUPERVISOR, UserRole.ANALYST):
        raise HTTPException(status_code=403, detail="Access denied")
    if current_user.role == UserRole.REGIONAL_SUPERVISOR and current_user.region != region:
        raise HTTPException(status_code=403, detail="Access denied to this region")
    kpis = await get_region_kpis(region, db, start_date, end_date)
    if kpis.record_count == 0:
        raise HTTPException(status_code=404, detail="No analytics data for this region")
    return kpis


@router.get("/region/{region}/chart-data", response_model=List[AnalyticsChartPoint])
async def get_region_chart_endpoint(
    region: str,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    group_by: str = Query("day", regex="^(day|month)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.REGIONAL_SUPERVISOR, UserRole.ANALYST):
        raise HTTPException(status_code=403, detail="Access denied")
    if current_user.role == UserRole.REGIONAL_SUPERVISOR and current_user.region != region:
        raise HTTPException(status_code=403, detail="Access denied to this region")
    return await get_region_chart_data(region, db, start_date, end_date, group_by)


# ── Company-level endpoints ─────────────────────────────────────────────────

@router.get("/company/kpis", response_model=BranchAnalyticsKPIs)
async def get_company_kpis_endpoint(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.ANALYST):
        raise HTTPException(status_code=403, detail="Access denied")
    kpis = await get_company_kpis(db, start_date, end_date)
    if kpis.record_count == 0:
        raise HTTPException(status_code=404, detail="No analytics data available")
    return kpis


@router.get("/company/chart-data", response_model=List[AnalyticsChartPoint])
async def get_company_chart_endpoint(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    group_by: str = Query("month", regex="^(day|month)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.ANALYST):
        raise HTTPException(status_code=403, detail="Access denied")
    return await get_company_chart_data(db, start_date, end_date, group_by)


@router.get("/company/rankings")
async def get_company_rankings(
    metric: str = Query("total_deposits_pkr"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    limit: int = Query(5, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE, UserRole.ANALYST):
        raise HTTPException(status_code=403, detail="Access denied")
    return await get_branch_rankings(db, metric, start_date, end_date, limit)


@router.post("/seed-sample")
async def seed_sample_analytics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")
    count = await seed_branch_analytics_if_empty(db)
    return {"inserted": count, "message": f"Seeded {count} rows" if count else "Table already has data"}


# ── Per-branch endpoints (parameterised — must come AFTER all literal routes) ─

@router.post("/{branch_id}/upload-csv", response_model=BranchAnalyticsUploadResponse)
async def upload_analytics_csv(
    branch_id: uuid.UUID,
    file: UploadFile = File(...),
    save: bool = Query(False, description="If true, persist rows immediately"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload daily operations CSV.
    - With save=false (default): parse and return a preview.
    - With save=true: parse, validate, and persist to database.
    """
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    content = await file.read()
    rows, errors = parse_analytics_csv(content)

    if errors and not rows:
        raise HTTPException(status_code=422, detail="; ".join(errors))

    inserted, updated = 0, 0
    if save and rows:
        inserted, updated = await save_analytics_rows(str(branch_id), rows, db)

    return BranchAnalyticsUploadResponse(
        inserted=inserted,
        updated=updated,
        errors=errors,
        preview=rows[:10],
    )


@router.post("/{branch_id}/confirm-csv", response_model=BranchAnalyticsUploadResponse)
async def confirm_analytics_csv(
    branch_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Parse and immediately persist all rows from an operations CSV."""
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    content = await file.read()
    rows, errors = parse_analytics_csv(content)

    if not rows:
        raise HTTPException(status_code=422, detail="; ".join(errors) if errors else "No valid rows found")

    inserted, updated = await save_analytics_rows(str(branch_id), rows, db)

    return BranchAnalyticsUploadResponse(
        inserted=inserted,
        updated=updated,
        errors=errors,
        preview=rows[:10],
    )


@router.get("/{branch_id}/kpis", response_model=BranchAnalyticsKPIs)
async def get_kpis(
    branch_id: uuid.UUID,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    kpis = await get_analytics_kpis(str(branch_id), db, start_date, end_date)
    if kpis.record_count == 0:
        raise HTTPException(status_code=404, detail="No analytics data for the selected range")
    return kpis


@router.get("/{branch_id}/chart-data", response_model=List[AnalyticsChartPoint])
async def get_chart_data(
    branch_id: uuid.UUID,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    group_by: str = Query("day", regex="^(day|month)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    return await get_analytics_chart_data(str(branch_id), db, start_date, end_date, group_by)


@router.get("/{branch_id}/records", response_model=List[BranchAnalyticsResponse])
async def get_records(
    branch_id: uuid.UUID,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    records = await get_analytics_records(str(branch_id), db, start_date, end_date)
    return records
