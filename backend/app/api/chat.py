from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timedelta, timezone
import logging
import httpx

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.models.user import User, UserRole
from app.models.branch import Branch, FootfallRecord
from app.models.analytics import BranchAnalytics, MLModelResult

OLLAMA_BASE_URL = "http://ollama:11434"
OLLAMA_MODEL = "llama3.2:3b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"

logger = logging.getLogger(__name__)
router = APIRouter()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []


class ChatResponse(BaseModel):
    reply: str


def _fmt_pkr(val: Optional[float]) -> str:
    if val is None:
        return "N/A"
    if val >= 1_000_000_000:
        return f"PKR {val/1_000_000_000:.2f}B"
    if val >= 1_000_000:
        return f"PKR {val/1_000_000:.1f}M"
    return f"PKR {val:,.0f}"


async def _fetch_branch_kpis(branch_id, db: AsyncSession, days: int = 30) -> str:
    since = datetime.now(timezone.utc).date() - timedelta(days=days)
    result = await db.execute(
        select(
            func.sum(BranchAnalytics.total_deposits_pkr).label("deposits"),
            func.sum(BranchAnalytics.new_accounts_opened).label("new_accounts"),
            func.sum(BranchAnalytics.total_transactions).label("transactions"),
            func.sum(BranchAnalytics.complaints_received).label("complaints"),
            func.avg(BranchAnalytics.npl_ratio).label("avg_npl"),
            func.avg(BranchAnalytics.casa_ratio).label("avg_casa"),
        ).where(
            BranchAnalytics.branch_id == branch_id,
            BranchAnalytics.date >= since,
        )
    )
    row = result.one_or_none()
    if not row or row.deposits is None:
        return "No analytics data for this branch in the past 30 days."
    return (
        f"Branch KPIs (last {days}d): deposits={_fmt_pkr(row.deposits)}, "
        f"new_accounts={int(row.new_accounts or 0)}, "
        f"transactions={int(row.transactions or 0)}, "
        f"complaints={int(row.complaints or 0)}, "
        f"NPL={f'{row.avg_npl:.1f}%' if row.avg_npl else 'N/A'}, "
        f"CASA={f'{row.avg_casa:.1f}%' if row.avg_casa else 'N/A'}."
    )


async def _fetch_region_kpis(region: str, db: AsyncSession, days: int = 30) -> str:
    since = datetime.now(timezone.utc).date() - timedelta(days=days)
    branch_ids_result = await db.execute(
        select(Branch.id).where(Branch.region == region, Branch.is_active == True)
    )
    branch_ids = [r[0] for r in branch_ids_result.all()]
    if not branch_ids:
        return f"No active branches found in region {region}."

    result = await db.execute(
        select(
            func.sum(BranchAnalytics.total_deposits_pkr).label("deposits"),
            func.sum(BranchAnalytics.total_withdrawals_pkr).label("withdrawals"),
            func.sum(BranchAnalytics.new_accounts_opened).label("new_accounts"),
            func.sum(BranchAnalytics.total_transactions).label("transactions"),
            func.sum(BranchAnalytics.complaints_received).label("complaints"),
            func.sum(BranchAnalytics.loans_disbursed_amount_pkr).label("loans"),
            func.avg(BranchAnalytics.npl_ratio).label("avg_npl"),
            func.avg(BranchAnalytics.casa_ratio).label("avg_casa"),
        ).where(
            BranchAnalytics.branch_id.in_(branch_ids),
            BranchAnalytics.date >= since,
        )
    )
    row = result.one_or_none()
    if not row or row.deposits is None:
        return f"No analytics data for region {region} in the past {days} days."
    return (
        f"Region {region} KPIs (last {days}d, {len(branch_ids)} branches): "
        f"deposits={_fmt_pkr(row.deposits)}, new_accounts={int(row.new_accounts or 0)}, "
        f"transactions={int(row.transactions or 0)}, complaints={int(row.complaints or 0)}, "
        f"NPL={f'{row.avg_npl:.1f}%' if row.avg_npl else 'N/A'}, "
        f"CASA={f'{row.avg_casa:.1f}%' if row.avg_casa else 'N/A'}."
    )


async def _fetch_company_kpis(db: AsyncSession, days: int = 30) -> str:
    since = datetime.now(timezone.utc).date() - timedelta(days=days)
    branch_count_result = await db.execute(
        select(func.count(Branch.id)).where(Branch.is_active == True)
    )
    branch_count = branch_count_result.scalar() or 0

    result = await db.execute(
        select(
            func.sum(BranchAnalytics.total_deposits_pkr).label("deposits"),
            func.sum(BranchAnalytics.total_withdrawals_pkr).label("withdrawals"),
            func.sum(BranchAnalytics.new_accounts_opened).label("new_accounts"),
            func.sum(BranchAnalytics.total_transactions).label("transactions"),
            func.sum(BranchAnalytics.complaints_received).label("complaints"),
            func.sum(BranchAnalytics.loans_disbursed_amount_pkr).label("loans"),
            func.avg(BranchAnalytics.npl_ratio).label("avg_npl"),
            func.avg(BranchAnalytics.casa_ratio).label("avg_casa"),
        ).where(BranchAnalytics.date >= since)
    )
    row = result.one_or_none()
    if not row or row.deposits is None:
        return "No company-wide analytics data available."
    return (
        f"Company KPIs (last {days}d, {branch_count} branches): "
        f"deposits={_fmt_pkr(row.deposits)}, new_accounts={int(row.new_accounts or 0)}, "
        f"transactions={int(row.transactions or 0)}, complaints={int(row.complaints or 0)}, "
        f"NPL={f'{row.avg_npl:.1f}%' if row.avg_npl else 'N/A'}, "
        f"CASA={f'{row.avg_casa:.1f}%' if row.avg_casa else 'N/A'}."
    )


async def _fetch_footfall_summary(branch_id, db: AsyncSession, days: int = 7) -> str:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(
            func.sum(FootfallRecord.visitor_count).label("total_visitors"),
            func.avg(FootfallRecord.visitor_count).label("avg_daily"),
            func.avg(FootfallRecord.wait_time_minutes).label("avg_wait"),
        ).where(
            FootfallRecord.branch_id == branch_id,
            FootfallRecord.timestamp >= since,
        )
    )
    row = result.one_or_none()
    if not row or row.total_visitors is None:
        return ""
    return (
        f"Footfall last {days} days: Total Visitors={int(row.total_visitors)}, "
        f"Avg Daily Visitors={int(row.avg_daily or 0)}, "
        f"Avg Wait Time={f'{row.avg_wait:.1f} min' if row.avg_wait else 'N/A'}."
    )


async def _build_context(user: User, message: str, db: AsyncSession) -> str:
    msg_lower = message.lower()
    wants_footfall = any(k in msg_lower for k in ["footfall", "visitor", "forecast", "crowd", "traffic", "wait"])
    wants_kpi = any(k in msg_lower for k in ["deposit", "withdraw", "loan", "account", "transaction", "complaint", "npl", "casa", "kyc", "performance", "kpi", "revenue", "target"])
    fetch_all = not wants_footfall and not wants_kpi

    parts = []

    if user.role == UserRole.BRANCH_MANAGER and user.branch_id:
        branch_result = await db.execute(select(Branch).where(Branch.id == user.branch_id))
        branch = branch_result.scalar_one_or_none()
        if branch:
            parts.append(f"User's branch: {branch.name} ({branch.code}), City: {branch.city}, Region: {branch.region}.")
        if wants_kpi or fetch_all:
            parts.append(await _fetch_branch_kpis(user.branch_id, db))
        if wants_footfall or fetch_all:
            ff = await _fetch_footfall_summary(user.branch_id, db)
            if ff:
                parts.append(ff)

    elif user.role == UserRole.REGIONAL_SUPERVISOR and user.region:
        parts.append(f"User's region: {user.region}.")
        if wants_kpi or fetch_all:
            parts.append(await _fetch_region_kpis(user.region, db))
        if wants_footfall or fetch_all:
            branch_ids_result = await db.execute(
                select(Branch.id).where(Branch.region == user.region, Branch.is_active == True)
            )
            for (bid,) in branch_ids_result.all()[:3]:
                ff = await _fetch_footfall_summary(bid, db)
                if ff:
                    parts.append(ff)
                    break

    elif user.role in (UserRole.EXECUTIVE, UserRole.ADMIN, UserRole.ANALYST):
        if wants_kpi or fetch_all:
            parts.append(await _fetch_company_kpis(db))

    return "\n".join(p for p in parts if p)


@router.post("", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    context = await _build_context(current_user, req.message, db)

    role_label = current_user.role.value.replace("_", " ").title()
    system_content = (
        f"You are a bank analytics assistant for Habib Metro Bank. "
        f"User: {current_user.full_name} ({role_label}). "
        f"Be brief and data-driven. Use PKR for currency."
    )
    if context:
        system_content += f"\nDATA: {context}"

    messages = [{"role": "system", "content": system_content}]
    messages += [{"role": m.role, "content": m.content} for m in req.history[-10:]]
    messages.append({"role": "user", "content": req.message})

    if settings.GROQ_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    GROQ_BASE_URL,
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={"model": GROQ_MODEL, "messages": messages, "max_tokens": 512},
                )
                resp.raise_for_status()
                reply = resp.json()["choices"][0]["message"]["content"]
            return ChatResponse(reply=reply)
        except Exception as exc:
            logger.warning(f"Groq failed, falling back to Ollama: {exc}")

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/chat",
                json={"model": OLLAMA_MODEL, "messages": messages, "stream": False, "options": {"num_predict": 256}},
            )
            resp.raise_for_status()
            reply = resp.json()["message"]["content"]
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="AI service unavailable: Ollama is not running")
    except Exception as exc:
        logger.error(f"Ollama error ({type(exc).__name__}): {exc}")
        raise HTTPException(status_code=502, detail=f"AI service error: {exc}")

    return ChatResponse(reply=reply)
