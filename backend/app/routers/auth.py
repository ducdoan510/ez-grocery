import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import (
    build_google_authorize_url,
    clear_session_cookie,
    create_oauth_state,
    exchange_google_code,
    get_or_create_user,
    set_session_cookie,
    verify_oauth_state,
)
from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import AuthConfigOut, AuthSessionOut, DevLoginRequest, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _request_is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "")
    return proto.lower() == "https" or request.url.scheme == "https"


@router.get("/config", response_model=AuthConfigOut)
def get_auth_config() -> AuthConfigOut:
    return AuthConfigOut(
        google_oauth_enabled=settings.google_oauth_enabled,
        allow_dev_auth=settings.allow_dev_auth,
        ai_providers=settings.ai_providers,
    )


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/google/login")
def google_login(request: Request, next: str = Query(default="/")) -> RedirectResponse:
    if not settings.google_oauth_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google OAuth is not configured yet. Set GOOGLE_CLIENT_ID and "
                "GOOGLE_CLIENT_SECRET in backend/.env."
            ),
        )
    safe_next = next if next.startswith("/") else "/"
    state = create_oauth_state(safe_next)
    secure = _request_is_https(request)
    redirect = RedirectResponse(url=build_google_authorize_url(state), status_code=302)
    redirect.set_cookie(
        key="ez_oauth_state",
        value=state,
        max_age=600,
        httponly=True,
        samesite="none" if secure else "lax",
        secure=secure,
        path="/",
    )
    return redirect


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    frontend_base = settings.effective_frontend_url
    if error or not code or not state:
        return RedirectResponse(
            url=f"{frontend_base}/?auth_error={error or 'oauth_failed'}",
            status_code=302,
        )

    cookie_state = request.cookies.get("ez_oauth_state")
    state_payload = verify_oauth_state(state)
    if not cookie_state or cookie_state != state or state_payload is None:
        return RedirectResponse(
            url=f"{frontend_base}/?auth_error=invalid_state",
            status_code=302,
        )

    try:
        profile = await exchange_google_code(code)
    except (httpx.HTTPError, KeyError, ValueError):
        return RedirectResponse(
            url=f"{frontend_base}/?auth_error=token_exchange_failed",
            status_code=302,
        )

    email = profile.get("email")
    if not email:
        return RedirectResponse(
            url=f"{frontend_base}/?auth_error=no_email",
            status_code=302,
        )

    user = get_or_create_user(
        db,
        email=email,
        name=profile.get("name") or email.split("@")[0],
        avatar_url=profile.get("picture"),
        google_sub=profile.get("sub"),
    )

    next_path = state_payload.get("next", "/")
    if not isinstance(next_path, str) or not next_path.startswith("/"):
        next_path = "/"

    redirect = RedirectResponse(url=f"{frontend_base}{next_path}", status_code=302)
    set_session_cookie(redirect, user.id, is_https=_request_is_https(request))
    redirect.delete_cookie("ez_oauth_state", path="/")
    return redirect


@router.post("/dev-login", response_model=AuthSessionOut)
def dev_login(
    payload: DevLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionOut:
    if not settings.allow_dev_auth:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local dev sign-in is disabled. Use Google Sign-In.",
        )
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")

    default_name = payload.name or email.split("@")[0].replace(".", " ").title()
    user = get_or_create_user(db, email=email, name=default_name)
    token = set_session_cookie(response, user.id, is_https=_request_is_https(request))
    return AuthSessionOut.model_validate(user).model_copy(update={"session_token": token})


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    clear_session_cookie(response)
    return {"ok": True}
