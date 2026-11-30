import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.deps import get_current_user, get_kitchen_membership
from app.models import InventoryItem, Recipe, User
from app.schemas import AIBrainstormRequest, BrainstormResponse
from app.services.brainstorm import brainstorm_offline, brainstorm_with_ai

router = APIRouter(prefix="/api/kitchens/{kitchen_id}/brainstorm", tags=["brainstorm"])


@router.get("", response_model=BrainstormResponse)
def get_offline_brainstorm(
    kitchen_id: int,
    source: str = Query(default="all", pattern="^(all|saved|catalog)$"),
    prioritize_expiring: bool = Query(default=True),
    max_missing: int | None = Query(default=None, ge=0, le=20),
    tag: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BrainstormResponse:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    saved_recipes = db.scalars(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.kitchen_id == kitchen_id)
    ).unique().all()

    return brainstorm_offline(
        inventory=list(inventory),
        saved_recipes=list(saved_recipes),
        source_filter=source,
        prioritize_expiring=prioritize_expiring,
        max_missing=max_missing,
        tag=tag,
        search=search,
    )


@router.post("/ai", response_model=BrainstormResponse)
async def run_ai_brainstorm(
    kitchen_id: int,
    payload: AIBrainstormRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BrainstormResponse:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    if not any(i.quantity > 0 for i in inventory):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Add at least a few ingredients to your pantry before using AI Chef.",
        )

    try:
        return await brainstorm_with_ai(
            inventory=list(inventory),
            preferences=payload.preferences,
            provider=payload.provider,
            prioritize_expiring=payload.prioritize_expiring,
            count=payload.count,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI brainstorm request failed: {exc}",
        ) from exc
