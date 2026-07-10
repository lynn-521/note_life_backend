"""菜谱食材子表路由（随 Recipe 维护，可独立 GET/PUT）。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_token
from app.db import get_db
from app.models import RecipeIngredient
from app.schemas import RecipeIngredientSchema

router = APIRouter(
    prefix="/recipes", tags=["recipe_ingredients"], dependencies=[Depends(require_token)]
)


@router.get("/{recipe_id}/ingredients", response_model=list[RecipeIngredientSchema])
def get_ingredients(recipe_id: str, db: Session = Depends(get_db)):
    rows = db.query(RecipeIngredient).filter_by(recipe_id=recipe_id).all()
    return [
        RecipeIngredientSchema(productId=r.product_id, amount=r.amount, unit=r.unit)
        for r in rows
    ]


@router.put("/{recipe_id}/ingredients", response_model=list[RecipeIngredientSchema])
def put_ingredients(
    recipe_id: str, payload: list[RecipeIngredientSchema], db: Session = Depends(get_db)
):
    db.query(RecipeIngredient).filter_by(recipe_id=recipe_id).delete()
    for ing in payload:
        db.add(
            RecipeIngredient(
                recipe_id=recipe_id,
                product_id=ing.productId,
                amount=ing.amount,
                unit=ing.unit,
            )
        )
    db.commit()
    rows = db.query(RecipeIngredient).filter_by(recipe_id=recipe_id).all()
    return [
        RecipeIngredientSchema(productId=r.product_id, amount=r.amount, unit=r.unit)
        for r in rows
    ]
