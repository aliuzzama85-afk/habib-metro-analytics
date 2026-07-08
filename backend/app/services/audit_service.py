from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from typing import Optional, Any, Dict
import logging
import asyncio

from app.models.audit import AuditLog

logger = logging.getLogger(__name__)


async def log_action(
    action: str,
    db: AsyncSession,
    user_id: Optional[str] = None,
    user_email: Optional[str] = None,
    resource: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    success: bool = True,
) -> None:
    try:
        log_entry = AuditLog(
            user_id=user_id,
            user_email=user_email,
            action=action,
            resource=resource,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details,
            success=success,
        )
        db.add(log_entry)
        await db.flush()
    except Exception as e:
        logger.error(f"Failed to write audit log: {e}")


async def get_audit_logs(
    db: AsyncSession,
    user_email: Optional[str] = None,
    action: Optional[str] = None,
    start_date=None,
    end_date=None,
    success: Optional[bool] = None,
    page: int = 1,
    page_size: int = 50,
) -> Dict[str, Any]:
    filters = []
    if user_email:
        filters.append(AuditLog.user_email.ilike(f"%{user_email}%"))
    if action:
        filters.append(AuditLog.action == action)
    if start_date:
        filters.append(AuditLog.timestamp >= start_date)
    if end_date:
        filters.append(AuditLog.timestamp <= end_date)
    if success is not None:
        filters.append(AuditLog.success == success)

    count_query = select(func.count()).select_from(AuditLog)
    if filters:
        count_query = count_query.where(and_(*filters))
    count_result = await db.execute(count_query)
    total = count_result.scalar()

    query = select(AuditLog).order_by(AuditLog.timestamp.desc())
    if filters:
        query = query.where(and_(*filters))
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    logs = result.scalars().all()

    return {
        "items": logs,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }
