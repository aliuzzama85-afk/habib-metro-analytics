from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from typing import Optional, List
from datetime import datetime, timezone
import io
import csv
import uuid

from app.core.database import get_db
from app.api.deps import get_current_user, require_role
from app.models.user import User, UserRole
from app.models.branch import Branch, FootfallRecord, Transaction, StaffSchedule
from app.schemas.branch import (
    BranchCreate,
    BranchUpdate,
    BranchResponse,
    FootfallRecordResponse,
    TransactionResponse,
    StaffScheduleResponse,
    PaginatedResponse,
)
from app.services.audit_service import log_action

router = APIRouter()


def _check_branch_access(user: User, branch: Branch) -> bool:
    if user.role in (UserRole.ADMIN, UserRole.EXECUTIVE):
        return True
    if user.role == UserRole.REGIONAL_SUPERVISOR:
        return branch.region == user.region
    if user.role == UserRole.BRANCH_MANAGER:
        return str(branch.id) == str(user.branch_id)
    if user.role == UserRole.ANALYST:
        return True
    return False


@router.get("/", response_model=List[BranchResponse])
async def list_branches(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Branch).where(Branch.is_active == True)

    if current_user.role == UserRole.REGIONAL_SUPERVISOR:
        query = query.where(Branch.region == current_user.region)
    elif current_user.role == UserRole.BRANCH_MANAGER:
        query = query.where(Branch.id == current_user.branch_id)

    result = await db.execute(query.order_by(Branch.name))
    return result.scalars().all()


@router.get("/{branch_id}", response_model=BranchResponse)
async def get_branch(
    branch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied to this branch")
    return branch


@router.post("/", response_model=BranchResponse, status_code=201)
async def create_branch(
    branch_in: BranchCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(Branch).where(Branch.code == branch_in.code))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Branch code already exists")

    branch = Branch(**branch_in.model_dump())
    db.add(branch)
    await db.flush()
    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="CREATE_BRANCH",
        resource="branch",
        resource_id=str(branch.id),
        details={"code": branch.code, "name": branch.name},
        success=True,
        db=db,
    )
    await db.commit()
    await db.refresh(branch)
    return branch


@router.put("/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: uuid.UUID,
    branch_in: BranchUpdate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    for field, value in branch_in.model_dump(exclude_unset=True).items():
        setattr(branch, field, value)

    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="UPDATE_BRANCH",
        resource="branch",
        resource_id=str(branch.id),
        success=True,
        db=db,
    )
    await db.commit()
    await db.refresh(branch)
    return branch


@router.delete("/{branch_id}")
async def deactivate_branch(
    branch_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    branch.is_active = False
    await db.commit()
    return {"message": f"Branch {branch.code} deactivated"}


@router.get("/{branch_id}/footfall", response_model=PaginatedResponse)
async def get_branch_footfall(
    branch_id: uuid.UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    filters = [FootfallRecord.branch_id == branch_id]
    if start_date:
        filters.append(FootfallRecord.timestamp >= start_date)
    if end_date:
        filters.append(FootfallRecord.timestamp <= end_date)

    count_result = await db.execute(
        select(func.count()).select_from(FootfallRecord).where(and_(*filters))
    )
    total = count_result.scalar()

    records_result = await db.execute(
        select(FootfallRecord)
        .where(and_(*filters))
        .order_by(FootfallRecord.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = records_result.scalars().all()

    return PaginatedResponse(
        items=[FootfallRecordResponse.model_validate(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get("/{branch_id}/transactions", response_model=PaginatedResponse)
async def get_branch_transactions(
    branch_id: uuid.UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    transaction_type: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not _check_branch_access(current_user, branch):
        raise HTTPException(status_code=403, detail="Access denied")

    filters = [Transaction.branch_id == branch_id]
    if start_date:
        filters.append(Transaction.timestamp >= start_date)
    if end_date:
        filters.append(Transaction.timestamp <= end_date)
    if transaction_type:
        filters.append(Transaction.transaction_type == transaction_type)

    count_result = await db.execute(
        select(func.count()).select_from(Transaction).where(and_(*filters))
    )
    total = count_result.scalar()

    txn_result = await db.execute(
        select(Transaction)
        .where(and_(*filters))
        .order_by(Transaction.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    transactions = txn_result.scalars().all()

    return PaginatedResponse(
        items=[TransactionResponse.model_validate(t) for t in transactions],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.post("/{branch_id}/upload-footfall")
async def upload_footfall(
    branch_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a CSV of footfall data for this branch (BRANCH_MANAGER, own branch only).

    Expected CSV columns (any order):
        timestamp          ISO-8601 datetime string  e.g. 2017-08-15T09:00:00
        visitor_count      integer ≥ 0
        wait_time_minutes  float (optional)

    Rows are upserted by inserting new FootfallRecord rows; duplicates on the
    same branch+timestamp are skipped (not an error).  A re-forecast is queued
    as a background task after the insert.
    """
    # Access control: BRANCH_MANAGER may only upload for their own branch
    if current_user.role == UserRole.BRANCH_MANAGER:
        if str(current_user.branch_id) != str(branch_id):
            raise HTTPException(status_code=403, detail="You can only upload data for your own branch")
    elif current_user.role not in (UserRole.ADMIN, UserRole.EXECUTIVE):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    result = await db.execute(select(Branch).where(Branch.id == branch_id))
    branch = result.scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    # ── Parse CSV ─────────────────────────────────────────────────────────────
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")  # handle BOM
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    required = {"timestamp", "visitor_count"}
    if not reader.fieldnames or not required.issubset({f.strip().lower() for f in reader.fieldnames}):
        raise HTTPException(
            status_code=422,
            detail=f"CSV must contain columns: {required}.  Got: {reader.fieldnames}",
        )

    inserted = 0
    skipped  = 0
    errors   = []

    for i, row in enumerate(reader, start=2):
        try:
            ts_raw = row.get("timestamp", "").strip()
            ts = datetime.fromisoformat(ts_raw)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)

            vc = int(float(row.get("visitor_count", 0)))
            wt = row.get("wait_time_minutes", "").strip()
            wait = float(wt) if wt else None

            # Skip duplicate (same branch + timestamp already exists)
            dup = await db.execute(
                select(FootfallRecord.id).where(
                    and_(FootfallRecord.branch_id == branch_id, FootfallRecord.timestamp == ts)
                )
            )
            if dup.scalar_one_or_none():
                skipped += 1
                continue

            db.add(FootfallRecord(
                branch_id=branch_id,
                timestamp=ts,
                visitor_count=vc,
                hour_of_day=ts.hour,
                day_of_week=ts.weekday(),
                is_holiday=False,
                wait_time_minutes=wait,
            ))
            inserted += 1

        except Exception as exc:
            errors.append(f"Row {i}: {exc}")
            if len(errors) >= 10:
                break  # stop collecting errors after 10

    await db.commit()

    # ── Queue re-forecast in background ───────────────────────────────────────
    from app.services.forecast_service import forecast_single_branch
    background_tasks.add_task(forecast_single_branch, branch_id, 30)

    return {
        "inserted": inserted,
        "skipped_duplicates": skipped,
        "errors": errors,
        "message": f"Uploaded {inserted} rows. Re-forecast queued.",
    }


@router.get("/{branch_id}/staff", response_model=List[StaffScheduleResponse])
async def get_branch_staff(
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

    schedules_result = await db.execute(
        select(StaffSchedule)
        .where(StaffSchedule.branch_id == branch_id)
        .order_by(StaffSchedule.date.desc())
        .limit(30)
    )
    return schedules_result.scalars().all()
