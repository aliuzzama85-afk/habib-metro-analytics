from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from typing import Optional, List
import uuid
import redis.asyncio as aioredis

from app.core.database import get_db
from app.core.security import get_password_hash
from app.api.deps import require_admin, get_redis
from app.models.user import User, UserRole
from app.models.branch import Branch, FootfallRecord, Transaction
from app.models.audit import AuditLog
from app.schemas.user import UserCreate, UserUpdate, UserResponse
from app.schemas.branch import PaginatedResponse
from app.services.audit_service import log_action, get_audit_logs

router = APIRouter()


@router.get("/users", response_model=PaginatedResponse)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    role: Optional[UserRole] = None,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import and_, or_

    filters = []
    if search:
        filters.append(
            or_(
                User.email.ilike(f"%{search}%"),
                User.full_name.ilike(f"%{search}%"),
            )
        )
    if role:
        filters.append(User.role == role)

    from sqlalchemy import and_
    count_q = select(func.count()).select_from(User)
    if filters:
        count_q = count_q.where(and_(*filters))
    total = (await db.execute(count_q)).scalar()

    users_q = select(User).order_by(User.created_at.desc())
    if filters:
        users_q = users_q.where(and_(*filters))
    users_q = users_q.offset((page - 1) * page_size).limit(page_size)
    users = (await db.execute(users_q)).scalars().all()

    return PaginatedResponse(
        items=[UserResponse.model_validate(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    user_in: UserCreate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(User).where(User.email == user_in.email))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    if user_in.branch_id:
        branch = (await db.execute(select(Branch).where(Branch.id == user_in.branch_id))).scalar_one_or_none()
        if not branch:
            raise HTTPException(status_code=400, detail="Branch not found")

    new_user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
        role=user_in.role,
        branch_id=user_in.branch_id,
        region=user_in.region,
        is_active=user_in.is_active,
    )
    db.add(new_user)
    await db.flush()

    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="CREATE_USER",
        resource="user",
        resource_id=str(new_user.id),
        details={"email": new_user.email, "role": new_user.role.value},
        ip_address=request.client.host if request.client else None,
        success=True,
        db=db,
    )
    await db.commit()
    await db.refresh(new_user)
    return new_user


@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: uuid.UUID,
    user_in: UserUpdate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    for field, value in user_in.model_dump(exclude_unset=True).items():
        setattr(user, field, value)

    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="UPDATE_USER",
        resource="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        success=True,
        db=db,
    )
    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/users/{user_id}")
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if str(user_id) == str(current_user.id):
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = False
    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="DEACTIVATE_USER",
        resource="user",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        success=True,
        db=db,
    )
    await db.commit()
    return {"message": f"User {user.email} deactivated"}


@router.get("/audit-logs")
async def get_admin_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user_email: Optional[str] = None,
    action: Optional[str] = None,
    success: Optional[bool] = None,
    start_date=None,
    end_date=None,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await get_audit_logs(
        db=db,
        user_email=user_email,
        action=action,
        start_date=start_date,
        end_date=end_date,
        success=success,
        page=page,
        page_size=page_size,
    )

    return {
        "items": [
            {
                "id": str(log.id),
                "timestamp": log.timestamp,
                "user_email": log.user_email,
                "action": log.action,
                "resource": log.resource,
                "resource_id": log.resource_id,
                "ip_address": log.ip_address,
                "success": log.success,
                "details": log.details,
            }
            for log in result["items"]
        ],
        "total": result["total"],
        "page": result["page"],
        "page_size": result["page_size"],
        "total_pages": result["total_pages"],
    }


@router.get("/system/health")
async def get_system_health(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    db_status = "healthy"
    try:
        await db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    redis_status = "healthy"
    try:
        await redis.ping()
    except Exception as e:
        redis_status = f"unhealthy: {str(e)}"

    last_sim_run = await redis.get("simulator:last_run")
    last_forecast = await redis.get("forecast:last_run")

    return {
        "database": db_status,
        "redis": redis_status,
        "simulator_last_run": last_sim_run or "unknown",
        "forecast_model_last_run": last_forecast or "unknown",
        "api_status": "healthy",
    }


@router.get("/system/stats")
async def get_system_stats(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    users_by_role = {}
    for role in UserRole:
        count = (await db.execute(
            select(func.count()).select_from(User).where(User.role == role)
        )).scalar()
        users_by_role[role.value] = count

    total_branches = (await db.execute(select(func.count()).select_from(Branch))).scalar()
    active_branches = (await db.execute(
        select(func.count()).select_from(Branch).where(Branch.is_active == True)
    )).scalar()
    total_footfall = (await db.execute(select(func.count()).select_from(FootfallRecord))).scalar()
    total_transactions = (await db.execute(select(func.count()).select_from(Transaction))).scalar()
    total_audit_logs = (await db.execute(select(func.count()).select_from(AuditLog))).scalar()

    return {
        "users_by_role": users_by_role,
        "total_branches": total_branches,
        "active_branches": active_branches,
        "total_footfall_records": total_footfall,
        "total_transactions": total_transactions,
        "total_audit_logs": total_audit_logs,
    }
