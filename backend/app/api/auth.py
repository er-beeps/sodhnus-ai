from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.entities import User
from app.schemas.schemas import LoginIn, RegisterIn, UserOut
from app.services.auth import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    current_user,
    get_or_create_google_user,
    oauth,
    set_auth_cookies,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> dict:
    return {"id": str(user.id), "name": user.name, "email": user.email, "avatar_url": user.avatar_url}


@router.post("/register")
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == body.email.lower()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(
        email=body.email.lower(),
        email_verified=False,
        password_hash=hash_password(body.password),
        name=body.name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    resp = JSONResponse(user_out(user), status_code=201)
    set_auth_cookies(resp, str(user.id))
    return resp


@router.post("/login")
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(User).where(User.email == body.email.lower()))
    user = res.scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    resp = JSONResponse(user_out(user))
    set_auth_cookies(resp, str(user.id))
    return resp


@router.get("/google/login")
async def google_login(request: Request):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=501, detail="Google OAuth is not configured")
    return await oauth.google.authorize_redirect(request, settings.google_redirect_uri)


@router.get("/google/callback")
async def google_callback(request: Request, db: AsyncSession = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Google auth failed: {e}") from e
    info = token.get("userinfo")
    if not info:
        # fallback: parse id_token/userinfo endpoint via Authlib
        info = await oauth.google.userinfo(token=token)
    if not info or not info.get("sub") or not info.get("email"):
        raise HTTPException(status_code=400, detail="Could not read Google profile")
    if not info.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google email is not verified")
    user = await get_or_create_google_user(
        db,
        sub=str(info["sub"]),
        email=str(info["email"]),
        name=info.get("name"),
        avatar_url=info.get("picture"),
    )
    resp = RedirectResponse(url=f"{settings.frontend_url}/app")
    set_auth_cookies(resp, str(user.id))
    return resp


@router.post("/refresh")
async def refresh(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="No refresh token")
    payload = decode_token(token, expected_type="refresh")
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    res = await db.execute(select(User).where(User.id == payload["sub"]))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    resp = JSONResponse(user_out(user))
    resp.set_cookie(
        ACCESS_COOKIE,
        create_access_token(str(user.id)),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
    )
    return resp


@router.post("/logout")
async def logout():
    resp = JSONResponse({"ok": True})
    clear_auth_cookies(resp)
    return resp


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return user_out(user)
