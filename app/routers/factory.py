"""通用 CRUD 路由工厂。

为 17 个独立资源生成标准 REST 端点（列表/新增/详情/全量更新/软删/批量 upsert），
统一鉴权依赖与 camelCase 契约。菜谱（含嵌套子表）与两个子表使用独立路由。

端点约定（backend_design.md §1.5）：
- GET    /{prefix}         列表（默认过滤软删）
- POST   /{prefix}         新增（id 可选，缺省服务端生成）
- GET    /{prefix}/{id}    详情
- PUT    /{prefix}/{id}    全量更新（缺失则按 upsert 创建）
- DELETE /{prefix}/{id}    软删（置 deletedAt；子表则硬删）
- POST   /{prefix}/bulk    批量 upsert（显式 CRUD，服务端自增 version）
"""

from typing import Any, Type

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import require_token
from app.crud import generate_id, now_utc, orm_to_schema, schema_to_orm_kwargs
from app.db import get_db


def make_crud_router(
    prefix: str,
    tag: str,
    Model: Any,
    Schema: Type[BaseModel],
    id_prefix: str,
) -> APIRouter:
    """生成标准 CRUD 路由。"""
    router = APIRouter(
        prefix=prefix, tags=[tag], dependencies=[Depends(require_token)]
    )

    @router.get("", response_model=list[Schema])
    def list_items(db: Session = Depends(get_db)):
        query = db.query(Model)
        if hasattr(Model, "deleted_at"):
            query = query.filter(Model.deleted_at.is_(None))
        return [orm_to_schema(r, Schema) for r in query.all()]

    @router.post("", response_model=Schema, status_code=201)
    def create_item(payload: Schema, db: Session = Depends(get_db)):
        kwargs = schema_to_orm_kwargs(payload)
        rid = kwargs.get("id")
        if not rid:
            rid = generate_id(id_prefix)
            kwargs["id"] = rid
        kwargs.setdefault("created_at", now_utc())
        kwargs.setdefault("updated_at", now_utc())
        kwargs.setdefault("version", 1)
        obj = Model(**kwargs)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return orm_to_schema(obj, Schema)

    @router.get("/{item_id}", response_model=Schema)
    def get_item(item_id: str, db: Session = Depends(get_db)):
        obj = db.get(Model, item_id)
        if obj is None or (hasattr(obj, "deleted_at") and obj.deleted_at is not None):
            raise HTTPException(status_code=404, detail="not found")
        return orm_to_schema(obj, Schema)

    @router.put("/{item_id}", response_model=Schema)
    def update_item(item_id: str, payload: Schema, db: Session = Depends(get_db)):
        obj = db.get(Model, item_id)
        data = schema_to_orm_kwargs(payload)
        if obj is None:
            data["id"] = item_id
            data.setdefault("created_at", now_utc())
            data.setdefault("updated_at", now_utc())
            data.setdefault("version", 1)
            obj = Model(**data)
            db.add(obj)
            db.commit()
            db.refresh(obj)
            return orm_to_schema(obj, Schema)
        for k, v in data.items():
            if k in ("id", "created_at"):
                continue
            setattr(obj, k, v)
        obj.updated_at = now_utc()
        obj.version = (obj.version or 0) + 1
        db.commit()
        db.refresh(obj)
        return orm_to_schema(obj, Schema)

    @router.delete("/{item_id}", status_code=204)
    def delete_item(item_id: str, db: Session = Depends(get_db)):
        obj = db.get(Model, item_id)
        if obj is None:
            raise HTTPException(status_code=404, detail="not found")
        if not hasattr(obj, "deleted_at"):
            db.delete(obj)
        else:
            obj.deleted_at = now_utc()
            obj.updated_at = now_utc()
            obj.version = (obj.version or 0) + 1
        db.commit()

    @router.post("/bulk", response_model=dict)
    def bulk_upsert(payload: list[Schema], db: Session = Depends(get_db)):
        count = 0
        for item in payload:
            kwargs = schema_to_orm_kwargs(item)
            rid = kwargs.get("id")
            if not rid:
                rid = generate_id(id_prefix)
                kwargs["id"] = rid
            existing = db.get(Model, rid)
            if existing is None:
                kwargs.setdefault("created_at", now_utc())
                kwargs.setdefault("updated_at", now_utc())
                kwargs.setdefault("version", 1)
                db.add(Model(**kwargs))
            else:
                for k, v in kwargs.items():
                    if k in ("id", "created_at"):
                        continue
                    setattr(existing, k, v)
                existing.updated_at = now_utc()
                existing.version = (existing.version or 0) + 1
            count += 1
        db.commit()
        return {"count": count}

    return router
