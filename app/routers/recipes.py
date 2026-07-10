"""菜谱路由（含嵌套子表 ingredients / cookableBy）。

与通用工厂不同：菜谱的食材与「谁会做」随 Recipe 内嵌同步（先删后插），
列表/详情/拉取响应均携带这两个子集合。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_token
from app.crud import generate_id, now_utc, orm_to_schema_dict, schema_to_orm_kwargs
from app.db import get_db
from app.models import Recipe, RecipeCookableBy, RecipeIngredient
from app.schemas import RecipeSchema

router = APIRouter(prefix="/recipes", tags=["recipes"], dependencies=[Depends(require_token)])


def _recipe_to_schema(r: Recipe) -> RecipeSchema:
    """将 Recipe 行转为 Schema（含嵌套 ingredients / cookableBy）。"""
    data = orm_to_schema_dict(r, RecipeSchema)
    data["ingredients"] = [
        {"productId": i.product_id, "amount": i.amount, "unit": i.unit}
        for i in r.ingredients
    ]
    data["cookableBy"] = [c.member_id for c in r.cookable_by]
    return RecipeSchema(**data)


def _upsert(db: Session, payload: RecipeSchema, forced_id: str | None) -> RecipeSchema:
    """新增或全量更新菜谱，并同步子表。"""
    kwargs = schema_to_orm_kwargs(payload, exclude=("ingredients", "cookableBy"))
    if forced_id:
        kwargs["id"] = forced_id
    rid = kwargs.get("id") or generate_id("rcp_")
    kwargs["id"] = rid
    kwargs.setdefault("created_at", now_utc())
    kwargs.setdefault("updated_at", now_utc())
    kwargs.setdefault("version", 1)

    existing = db.get(Recipe, rid)
    if existing is None:
        obj = Recipe(**kwargs)
        db.add(obj)
    else:
        for k, v in kwargs.items():
            if k in ("id", "created_at"):
                continue
            setattr(existing, k, v)
        existing.updated_at = now_utc()
        existing.version = (existing.version or 0) + 1
        obj = existing

    # 子表：先删后插（随 Recipe 整体覆盖）。
    db.query(RecipeIngredient).filter_by(recipe_id=rid).delete()
    db.query(RecipeCookableBy).filter_by(recipe_id=rid).delete()
    for ing in payload.ingredients:
        db.add(
            RecipeIngredient(
                recipe_id=rid, product_id=ing.productId, amount=ing.amount, unit=ing.unit
            )
        )
    for mid in payload.cookableBy:
        db.add(RecipeCookableBy(recipe_id=rid, member_id=mid))

    db.commit()
    db.refresh(obj)
    return _recipe_to_schema(obj)


@router.get("", response_model=list[RecipeSchema])
def list_recipes(db: Session = Depends(get_db)):
    rows = db.query(Recipe).filter(Recipe.deleted_at.is_(None)).all()
    return [_recipe_to_schema(r) for r in rows]


@router.post("", response_model=RecipeSchema, status_code=201)
def create_recipe(payload: RecipeSchema, db: Session = Depends(get_db)):
    return _upsert(db, payload, None)


@router.get("/{recipe_id}", response_model=RecipeSchema)
def get_recipe(recipe_id: str, db: Session = Depends(get_db)):
    r = db.get(Recipe, recipe_id)
    if r is None or r.deleted_at is not None:
        raise HTTPException(status_code=404, detail="not found")
    return _recipe_to_schema(r)


@router.put("/{recipe_id}", response_model=RecipeSchema)
def update_recipe(recipe_id: str, payload: RecipeSchema, db: Session = Depends(get_db)):
    return _upsert(db, payload, recipe_id)


@router.delete("/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: str, db: Session = Depends(get_db)):
    r = db.get(Recipe, recipe_id)
    if r is None:
        raise HTTPException(status_code=404, detail="not found")
    r.deleted_at = now_utc()
    r.updated_at = now_utc()
    r.version = (r.version or 0) + 1
    db.commit()


@router.post("/bulk", response_model=dict)
def bulk_upsert(payload: list[RecipeSchema], db: Session = Depends(get_db)):
    for p in payload:
        _upsert(db, p, None)
    return {"count": len(payload)}
