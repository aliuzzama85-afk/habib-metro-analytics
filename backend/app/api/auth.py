from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from datetime import datetime, timezone
import redis.asyncio as aioredis

from app.core.database import get_db
from app.core.security import (
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_token,
    get_password_hash,
    generate_mfa_secret,
    verify_mfa_token,
    get_mfa_qr_uri,
)
from app.models.user import User
from app.schemas.auth import Token, RefreshRequest, MFAEnableResponse, MFAVerifyRequest, MFADisableRequest
from app.schemas.user import UserResponse
from app.api.deps import get_current_user, get_redis
from app.services.audit_service import log_action

router = APIRouter()


@router.post("/login", response_model=Token)
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.hashed_password):
        await log_action(
            user_id=None,
            user_email=form_data.username,
            action="FAILED_LOGIN",
            resource="auth",
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            details={"reason": "Invalid credentials"},
            success=False,
            db=db,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    token_data = {"sub": str(user.id), "email": user.email, "role": user.role.value}
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)

    await db.execute(
        update(User).where(User.id == user.id).values(last_login=datetime.now(timezone.utc))
    )
    await db.commit()

    await log_action(
        user_id=str(user.id),
        user_email=user.email,
        action="LOGIN",
        resource="auth",
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        success=True,
        db=db,
    )

    return Token(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=Token)
async def refresh_token(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    payload = verify_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    token_data = {"sub": str(user.id), "email": user.email, "role": user.role.value}
    access_token = create_access_token(data=token_data)
    new_refresh_token = create_refresh_token(data=token_data)
    return Token(access_token=access_token, refresh_token=new_refresh_token)


@router.post("/logout")
async def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="LOGOUT",
        resource="auth",
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        success=True,
        db=db,
    )
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/mfa/enable", response_model=MFAEnableResponse)
async def enable_mfa(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    secret = generate_mfa_secret()
    qr_uri = get_mfa_qr_uri(secret, current_user.email)

    await db.execute(update(User).where(User.id == current_user.id).values(mfa_secret=secret))
    await db.commit()

    return MFAEnableResponse(
        secret=secret,
        qr_uri=qr_uri,
        message="Scan this QR code with your authenticator app, then call /mfa/verify to activate.",
    )


@router.post("/mfa/verify")
async def verify_mfa(
    body: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA not initialized. Call /mfa/enable first.")

    if not verify_mfa_token(current_user.mfa_secret, body.token):
        raise HTTPException(status_code=400, detail="Invalid MFA token")

    await db.execute(update(User).where(User.id == current_user.id).values(mfa_enabled=True))
    await db.commit()

    await log_action(
        user_id=str(current_user.id),
        user_email=current_user.email,
        action="MFA_VERIFY",
        resource="auth",
        success=True,
        db=db,
    )
    return {"message": "MFA enabled successfully"}


@router.post("/mfa/disable")
async def disable_mfa(
    body: MFADisableRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.mfa_enabled or not current_user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA is not enabled")

    if not verify_mfa_token(current_user.mfa_secret, body.token):
        raise HTTPException(status_code=400, detail="Invalid MFA token")

    await db.execute(
        update(User).where(User.id == current_user.id).values(mfa_enabled=False, mfa_secret=None)
    )
    await db.commit()
    return {"message": "MFA disabled successfully"}
