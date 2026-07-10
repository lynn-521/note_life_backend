"""菜谱「谁会做」子表路由（随 Recipe 维护，可独立 GET/PUT）。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_token
from app.db import get_db
from app.models import RecipeCookableBy
from app.schemas import RecipeCookableBySchema

router = APIRouter(
    prefix="/recipes",
    tags=["recipe_cookable_by"],
    dependencies=[Depends(require_token)],
)


@router.get("/{recipe_id}/cookable_by", response_model=list[RecipeCookableBySchema])
def get_cookable_by(recipe_id: str, db: Session = Depends(get_db)):
    rows = db.query(RecipeCookableBy).filter_by(recipe_id=recipe_id).all()
    return [
        RecipeCookableBySchema(recipeId=r.recipe_id, memberId=r.member_id) for r in rows
    ]


@router.put("/{recipe_id}/cookable_by", response_model=list[RecipeCookableBySchema])
def put_cookable_by(
    recipe_id: str, payload: list[RecipeCookableBySchema], db: Session = Depends(get_db)
):
    db.query(RecipeCookableBy).filter_by(recipe_id=recipe_id).delete()
    for item in payload:
        db.add(RecipeCookableBy(recipe_id=recipe_id, member_id=item.memberId))
    db.commit()
    rows = db.query(RecipeCookableBy).filter_by(recipe_id=recipe_id).all()
    return [
        RecipeCookableBySchema(recipeId=r.recipe_id, memberId=r.member_id) for r in rows
    ]
