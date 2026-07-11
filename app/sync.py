"""同步协议：POST /sync/pull 与 POST /sync/push（整行 LWW + 软删传播）。

设计依据：backend_design.md §1.7。

- pull?since=：返回所有同步表 updated_at > since 的记录（含已软删，供客户端应用删除）。
  recipe_ingredients / recipe_cookable_by 内嵌于 recipes[]。
- push：批量 upsert。
  * 流水类（append-only）：同 id 天然无冲突，已存在则跳过。
  * 可编辑实体：整行 LWW，比较 (updatedAt, version)，较新整体覆盖（含 deletedAt 软删传播）。
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import require_token
from app.crud import _now_iso, _to_naive_utc, now_utc, orm_to_schema_dict, schema_to_orm_kwargs
from app.db import get_db
from app.models import Recipe, RecipeCookableBy, RecipeIngredient
from app.registry import REGISTRY
from app.schemas import RecipeSchema, SyncPullResp, SyncPushReq

router = APIRouter(prefix="/sync", tags=["sync"], dependencies=[Depends(require_token)])


@router.post("/pull", response_model=SyncPullResp)
def pull(
    since: datetime = Query(default=datetime(1970, 1, 1)),
    db: Session = Depends(get_db),
) -> SyncPullResp:
    """拉取 since 之后的全部变更（含软删）。"""
    # 关键：库内 updated_at 一律存 naive UTC；App 传 ISO Z 进来是 aware UTC。
    # 此处统一规整为 naive UTC，避免 ORM 比较时抛 TypeError。
    since = _to_naive_utc(since)
    changes: dict[str, list[dict]] = {}

    for key, (model, schema, _, _) in REGISTRY.items():
        if key == "recipes":
            continue
        rows = db.query(model).filter(model.updated_at > since).all()
        changes[key] = [orm_to_schema_dict(r, schema) for r in rows]

    # 菜谱：内嵌 ingredients / cookableBy。
    recipe_rows = db.query(Recipe).filter(Recipe.updated_at > since).all()
    recipes_out: list[dict] = []
    for r in recipe_rows:
        d = orm_to_schema_dict(r, RecipeSchema)
        d["ingredients"] = [
            {"productId": i.product_id, "amount": i.amount, "unit": i.unit}
            for i in r.ingredients
        ]
        d["cookableBy"] = [c.member_id for c in r.cookable_by]
        recipes_out.append(d)
    changes["recipes"] = recipes_out

    return SyncPullResp(syncedAt=now_utc(), changes=changes)


@router.post("/push")
def push(req: SyncPushReq, db: Session = Depends(get_db)) -> dict:
    """批量 upsert，返回 applied 计数与服务端时间。"""
    applied = 0
    for key, records in req.changes.items():
        reg = REGISTRY.get(key)
        if reg is None:
            continue
        model, schema, _, append_only = reg
        exclude = ("ingredients", "cookableBy") if key == "recipes" else ()
        for rec in records:
            inst = schema.model_validate(rec)
            kwargs = schema_to_orm_kwargs(inst, exclude=exclude)
            rid = kwargs.get("id")
            if not rid:
                continue
            existing = db.get(model, rid)
            if append_only:
                if existing is None:
                    db.add(model(**kwargs))
                    applied += 1
                # 已存在则跳过（append-only，不覆盖）
            else:
                if existing is None:
                    kwargs.setdefault("created_at", now_utc())
                    kwargs.setdefault("updated_at", now_utc())
                    kwargs.setdefault("version", 1)
                    db.add(model(**kwargs))
                    applied += 1
                else:
                    # 整行 LWW：比较 (updatedAt, version)。
                    # 注意：库内 updated_at 一律存 naive UTC，兜底也必须用 naive，
                    # 否则 aware / naive 混比会抛 TypeError。
                    inc = (
                        existing.updated_at or datetime.min,
                        existing.version or 0,
                    )
                    new = (
                        inst.updatedAt or datetime.min,
                        inst.version or 0,
                    )
                    if new > inc:
                        for k, v in kwargs.items():
                            if k == "id":
                                continue
                            setattr(existing, k, v)
                        applied += 1

            # 菜谱子表：先删后插（随 Recipe 整体覆盖）。
            if key == "recipes":
                db.query(RecipeIngredient).filter_by(recipe_id=rid).delete()
                db.query(RecipeCookableBy).filter_by(recipe_id=rid).delete()
                for ing in inst.ingredients:
                    db.add(
                        RecipeIngredient(
                            recipe_id=rid,
                            product_id=ing.productId,
                            amount=ing.amount,
                            unit=ing.unit,
                        )
                    )
                for mid in inst.cookableBy:
                    db.add(RecipeCookableBy(recipe_id=rid, member_id=mid))
    db.commit()
    return {"applied": applied, "serverNow": _now_iso()}
