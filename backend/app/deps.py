from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import verify_session_token
from app.config import settings
from app.database import get_db
from app.models import Kitchen, KitchenMember, User

ROLE_LEVEL = {"viewer": 1, "editor": 2, "owner": 3}


def get_current_user(
    db: Session = Depends(get_db),
    session_token: str | None = Cookie(default=None, alias=settings.session_cookie_name),
    authorization: str | None = Header(default=None),
) -> User:
    token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip() or None
    if not token:
        token = session_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    user_id = verify_session_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def get_kitchen_membership(
    db: Session,
    kitchen_id: int,
    user_id: int,
    min_role: str = "viewer",
) -> tuple[Kitchen, KitchenMember]:
    kitchen = db.get(Kitchen, kitchen_id)
    if kitchen is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kitchen not found")

    member = db.scalar(
        select(KitchenMember).where(
            KitchenMember.kitchen_id == kitchen_id,
            KitchenMember.user_id == user_id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this kitchen",
        )

    if ROLE_LEVEL.get(member.role, 0) < ROLE_LEVEL.get(min_role, 1):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires {min_role} permission in this kitchen",
        )
    return kitchen, member
