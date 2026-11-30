import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth import default_invite_expiry
from app.database import get_db
from app.deps import get_current_user, get_kitchen_membership
from app.models import (
    InventoryItem,
    Kitchen,
    KitchenInvite,
    KitchenMember,
    Recipe,
    ShoppingItem,
    User,
)
from app.schemas import (
    KitchenCreate,
    KitchenInviteCreate,
    KitchenInviteOut,
    KitchenMemberOut,
    KitchenOut,
    KitchenUpdate,
    MemberRoleUpdate,
)

router = APIRouter(prefix="/api", tags=["kitchens"])


def _serialize_kitchen(db: Session, kitchen: Kitchen, role: str) -> KitchenOut:
    member_count = db.scalar(
        select(func.count(KitchenMember.id)).where(KitchenMember.kitchen_id == kitchen.id)
    ) or 0
    inventory_count = db.scalar(
        select(func.count(InventoryItem.id)).where(
            InventoryItem.kitchen_id == kitchen.id, InventoryItem.quantity > 0
        )
    ) or 0
    recipe_count = db.scalar(
        select(func.count(Recipe.id)).where(Recipe.kitchen_id == kitchen.id)
    ) or 0
    unchecked_shopping = db.scalar(
        select(func.count(ShoppingItem.id)).where(
            ShoppingItem.kitchen_id == kitchen.id, ShoppingItem.checked.is_(False)
        )
    ) or 0
    return KitchenOut(
        id=kitchen.id,
        name=kitchen.name,
        role=role,
        member_count=member_count,
        inventory_count=inventory_count,
        recipe_count=recipe_count,
        unchecked_shopping_count=unchecked_shopping,
        created_at=kitchen.created_at,
    )


def _serialize_invite(invite: KitchenInvite) -> KitchenInviteOut:
    return KitchenInviteOut(
        id=invite.id,
        kitchen_id=invite.kitchen_id,
        kitchen_name=invite.kitchen.name if invite.kitchen else "",
        invited_email=invite.invited_email,
        token=invite.token,
        role=invite.role,
        invited_by_name=invite.invited_by.name if invite.invited_by else None,
        expires_at=invite.expires_at,
        accepted_at=invite.accepted_at,
        created_at=invite.created_at,
    )


@router.get("/kitchens", response_model=list[KitchenOut])
def list_kitchens(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[KitchenOut]:
    memberships = db.scalars(
        select(KitchenMember)
        .options(joinedload(KitchenMember.kitchen))
        .where(KitchenMember.user_id == user.id)
        .order_by(KitchenMember.joined_at.asc())
    ).all()
    return [_serialize_kitchen(db, m.kitchen, m.role) for m in memberships]


@router.post("/kitchens", response_model=KitchenOut, status_code=status.HTTP_201_CREATED)
def create_kitchen(
    payload: KitchenCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KitchenOut:
    kitchen = Kitchen(name=payload.name.strip(), created_by_id=user.id)
    db.add(kitchen)
    db.flush()
    db.add(KitchenMember(kitchen_id=kitchen.id, user_id=user.id, role="owner"))
    db.commit()
    db.refresh(kitchen)
    return _serialize_kitchen(db, kitchen, "owner")


@router.patch("/kitchens/{kitchen_id}", response_model=KitchenOut)
def update_kitchen(
    kitchen_id: int,
    payload: KitchenUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KitchenOut:
    kitchen, member = get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    kitchen.name = payload.name.strip()
    db.commit()
    db.refresh(kitchen)
    return _serialize_kitchen(db, kitchen, member.role)


@router.delete("/kitchens/{kitchen_id}")
def delete_kitchen(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    kitchen, _ = get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    user_kitchen_count = db.scalar(
        select(func.count(KitchenMember.id)).where(KitchenMember.user_id == user.id)
    ) or 0
    if user_kitchen_count <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must keep at least one kitchen.",
        )
    db.delete(kitchen)
    db.commit()
    return {"ok": True}


@router.get("/kitchens/{kitchen_id}/members", response_model=list[KitchenMemberOut])
def list_members(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[KitchenMemberOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    members = db.scalars(
        select(KitchenMember)
        .options(joinedload(KitchenMember.user))
        .where(KitchenMember.kitchen_id == kitchen_id)
        .order_by(KitchenMember.joined_at.asc())
    ).all()
    return [
        KitchenMemberOut(
            user_id=m.user.id,
            email=m.user.email,
            name=m.user.name,
            avatar_url=m.user.avatar_url,
            role=m.role,
            joined_at=m.joined_at,
        )
        for m in members
    ]


@router.patch("/kitchens/{kitchen_id}/members/{target_user_id}", response_model=KitchenMemberOut)
def update_member_role(
    kitchen_id: int,
    target_user_id: int,
    payload: MemberRoleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KitchenMemberOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    target = db.scalar(
        select(KitchenMember)
        .options(joinedload(KitchenMember.user))
        .where(
            KitchenMember.kitchen_id == kitchen_id,
            KitchenMember.user_id == target_user_id,
        )
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found")

    if target.role == "owner" and payload.role != "owner":
        owner_count = db.scalar(
            select(func.count(KitchenMember.id)).where(
                KitchenMember.kitchen_id == kitchen_id,
                KitchenMember.role == "owner",
            )
        ) or 0
        if owner_count <= 1:
            raise HTTPException(
                status_code=400, detail="Kitchen must have at least one owner."
            )

    target.role = payload.role
    db.commit()
    db.refresh(target)
    return KitchenMemberOut(
        user_id=target.user.id,
        email=target.user.email,
        name=target.user.name,
        avatar_url=target.user.avatar_url,
        role=target.role,
        joined_at=target.joined_at,
    )


@router.delete("/kitchens/{kitchen_id}/members/{target_user_id}")
def remove_member(
    kitchen_id: int,
    target_user_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    # Allow either an owner removing someone OR a member leaving the shared kitchen themselves
    if target_user_id != user.id:
        get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    else:
        get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")

    target = db.scalar(
        select(KitchenMember).where(
            KitchenMember.kitchen_id == kitchen_id,
            KitchenMember.user_id == target_user_id,
        )
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found")

    if target.role == "owner":
        owner_count = db.scalar(
            select(func.count(KitchenMember.id)).where(
                KitchenMember.kitchen_id == kitchen_id,
                KitchenMember.role == "owner",
            )
        ) or 0
        if owner_count <= 1:
            raise HTTPException(
                status_code=400,
                detail="Transfer ownership before removing the last owner.",
            )

    db.delete(target)
    db.commit()
    return {"ok": True}


@router.get("/kitchens/{kitchen_id}/invites", response_model=list[KitchenInviteOut])
def list_kitchen_invites(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[KitchenInviteOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    now = datetime.now(UTC)
    invites = db.scalars(
        select(KitchenInvite)
        .options(joinedload(KitchenInvite.kitchen), joinedload(KitchenInvite.invited_by))
        .where(
            KitchenInvite.kitchen_id == kitchen_id,
            KitchenInvite.accepted_at.is_(None),
            KitchenInvite.expires_at > now,
        )
        .order_by(KitchenInvite.created_at.desc())
    ).all()
    return [_serialize_invite(inv) for inv in invites]


@router.post(
    "/kitchens/{kitchen_id}/invites",
    response_model=KitchenInviteOut,
    status_code=status.HTTP_201_CREATED,
)
def create_kitchen_invite(
    kitchen_id: int,
    payload: KitchenInviteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KitchenInviteOut:
    kitchen, _ = get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    email = payload.invited_email.strip().lower() if payload.invited_email else None
    if email:
        if "@" not in email:
            raise HTTPException(status_code=400, detail="Enter a valid email address")
        existing_member = db.scalar(
            select(KitchenMember)
            .join(User, User.id == KitchenMember.user_id)
            .where(KitchenMember.kitchen_id == kitchen_id, User.email == email)
        )
        if existing_member:
            raise HTTPException(
                status_code=400, detail="This person is already a member of this kitchen."
            )

    invite = KitchenInvite(
        kitchen_id=kitchen.id,
        invited_email=email,
        token=secrets.token_urlsafe(24),
        role=payload.role,
        invited_by_id=user.id,
        expires_at=default_invite_expiry(),
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    invite.kitchen = kitchen
    invite.invited_by = user
    return _serialize_invite(invite)


@router.delete("/kitchens/{kitchen_id}/invites/{invite_id}")
def revoke_invite(
    kitchen_id: int,
    invite_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="owner")
    invite = db.scalar(
        select(KitchenInvite).where(
            KitchenInvite.id == invite_id, KitchenInvite.kitchen_id == kitchen_id
        )
    )
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite not found")
    db.delete(invite)
    db.commit()
    return {"ok": True}


@router.get("/invites/pending", response_model=list[KitchenInviteOut])
def list_pending_invites_for_me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[KitchenInviteOut]:
    now = datetime.now(UTC)
    invites = db.scalars(
        select(KitchenInvite)
        .options(joinedload(KitchenInvite.kitchen), joinedload(KitchenInvite.invited_by))
        .where(
            KitchenInvite.invited_email == user.email,
            KitchenInvite.accepted_at.is_(None),
            KitchenInvite.expires_at > now,
        )
        .order_by(KitchenInvite.created_at.desc())
    ).all()
    return [_serialize_invite(inv) for inv in invites]


@router.post("/invites/accept/{token}", response_model=KitchenOut)
def accept_invite(
    token: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KitchenOut:
    invite = db.scalar(
        select(KitchenInvite)
        .options(joinedload(KitchenInvite.kitchen))
        .where(KitchenInvite.token == token)
    )
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite link not found or revoked")

    now = datetime.now(UTC)
    expires = invite.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= now:
        raise HTTPException(status_code=410, detail="Invite link has expired")

    if invite.invited_email and invite.invited_email != user.email:
        raise HTTPException(
            status_code=403,
            detail=f"This invite was sent to {invite.invited_email}. Sign in with that account to accept.",
        )

    existing = db.scalar(
        select(KitchenMember).where(
            KitchenMember.kitchen_id == invite.kitchen_id,
            KitchenMember.user_id == user.id,
        )
    )
    if existing:
        role = existing.role
    else:
        member = KitchenMember(
            kitchen_id=invite.kitchen_id,
            user_id=user.id,
            role=invite.role,
        )
        db.add(member)
        role = invite.role

    # Mark email-targeted invites as accepted; open shareable links remain reusable until revoked/expired
    if invite.invited_email:
        invite.accepted_at = now
        invite.accepted_by_id = user.id

    db.commit()
    return _serialize_kitchen(db, invite.kitchen, role)
