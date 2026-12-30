from datetime import datetime, timezone

from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.models.entities import OAuthAccount, User

oauth = OAuth()
oauth.register(
    name="google",
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
)

ACCESS_COOKIE = "sodhnus_access"
REFRESH_COOKIE = "sodhnus_refresh"


def set_auth_cookies(response: Response, user_id: str) -> None:
    common = {
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
    }
    response.set_cookie(ACCESS_COOKIE, create_access_token(user_id), max_age=settings.access_token_expire_minutes * 60, **common)
    response.set_cookie(REFRESH_COOKIE, create_refresh_token(user_id), max_age=settings.refresh_token_expire_days * 86400, **common)


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


async def get_user_by_id(db: AsyncSession, user_id: str) -> User | None:
    res = await db.execute(select(User).where(User.id == user_id))
    return res.scalar_one_or_none()


async def get_or_create_google_user(
    db: AsyncSession, *, sub: str, email: str, name: str | None, avatar_url: str | None
) -> User:
    res = await db.execute(
        select(OAuthAccount).where(OAuthAccount.provider == "google", OAuthAccount.provider_account_id == sub)
    )
    account = res.scalar_one_or_none()
    if account:
        user = await get_user_by_id(db, str(account.user_id))
        if user:
            user.last_login_at = datetime.now(timezone.utc)
            user.name = user.name or name
            user.avatar_url = user.avatar_url or avatar_url
            await db.commit()
            await db.refresh(user)
            return user

    res = await db.execute(select(User).where(User.email == email.lower()))
    user = res.scalar_one_or_none()
    if user:
        # Link Google to existing verified-email account.
        if not user.email_verified:
            user.email_verified = True
        user.name = user.name or name
        user.avatar_url = user.avatar_url or avatar_url
        user.last_login_at = datetime.now(timezone.utc)
        db.add(OAuthAccount(user_id=user.id, provider="google", provider_account_id=sub, email=email.lower()))
        await db.commit()
        await db.refresh(user)
        return user

    user = User(
        email=email.lower(),
        email_verified=True,
        password_hash=None,
        name=name,
        avatar_url=avatar_url,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()
    db.add(OAuthAccount(user_id=user.id, provider="google", provider_account_id=sub, email=email.lower()))
    await db.commit()
    await db.refresh(user)
    return user


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(token, expected_type="access")
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid session")
    user = await get_user_by_id(db, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user
