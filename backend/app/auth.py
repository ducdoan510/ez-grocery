from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from fastapi import Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Kitchen, KitchenMember, User

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def _serializer(salt: str = "session") -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt=salt)


def create_session_token(user_id: int) -> str:
    return _serializer("session").dumps({"uid": user_id})


def verify_session_token(token: str) -> int | None:
    try:
        data = _serializer("session").loads(token, max_age=settings.session_max_age_seconds)
        uid = data.get("uid")
        return int(uid) if uid is not None else None
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return None


def create_oauth_state(next_path: str = "/") -> str:
    return _serializer("oauth-state").dumps({"next": next_path})


def verify_oauth_state(state: str) -> dict | None:
    try:
        data = _serializer("oauth-state").loads(state, max_age=600)
        return data if isinstance(data, dict) else None
    except (BadSignature, SignatureExpired):
        return None


def set_session_cookie(
    response: Response, user_id: int, *, is_https: bool | None = None
) -> str:
    token = create_session_token(user_id)
    secure = (
        is_https
        if is_https is not None
        else settings.effective_frontend_url.startswith("https://")
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="none" if secure else "lax",
        secure=secure,
        path="/",
    )
    return token


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def build_google_authorize_url(state: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.effective_google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "online",
        "prompt": "select_account",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_google_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.effective_google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        tokens = token_resp.json()

        access_token = tokens["access_token"]
        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        userinfo_resp.raise_for_status()
        return userinfo_resp.json()


def get_or_create_user(
    db: Session,
    *,
    email: str,
    name: str,
    avatar_url: str | None = None,
    google_sub: str | None = None,
) -> User:
    normalized_email = email.strip().lower()
    user: User | None = None
    if google_sub:
        user = db.scalar(select(User).where(User.google_sub == google_sub))
    if user is None:
        user = db.scalar(select(User).where(User.email == normalized_email))

    created = False
    if user is None:
        display_name = name.strip() or normalized_email.split("@")[0].replace(".", " ").title()
        user = User(
            email=normalized_email,
            name=display_name,
            avatar_url=avatar_url,
            google_sub=google_sub,
        )
        db.add(user)
        db.flush()
        created = True
    else:
        if google_sub and not user.google_sub:
            user.google_sub = google_sub
        if avatar_url and user.avatar_url != avatar_url:
            user.avatar_url = avatar_url
        if name.strip() and user.name != name.strip():
            user.name = name.strip()

    # Ensure every user belongs to at least one personal kitchen on first sign-in
    if created or not db.scalar(
        select(KitchenMember.id).where(KitchenMember.user_id == user.id).limit(1)
    ):
        first_name = user.name.split()[0] if user.name else "My"
        kitchen = Kitchen(name=f"{first_name}'s Kitchen", created_by_id=user.id)
        db.add(kitchen)
        db.flush()
        db.add(KitchenMember(kitchen_id=kitchen.id, user_id=user.id, role="owner"))

    db.commit()
    db.refresh(user)
    return user


def default_invite_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(days=14)
