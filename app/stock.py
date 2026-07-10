"""库存聚合接口：不存绝对值，全部由流水实时 SQL 聚合。

设计依据：backend_design.md §1.6 / PRD §6.4。
- GET /stock/levels   = Σ入库 − Σ出库（按商品）
- GET /stock/expiring = 临期批次（expireDate 在 [今天, 今天+days]）
- GET /stock/low      = 当前库存 ≤ lowStockThreshold
计算全在接口层，App 端只负责展示。
"""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import require_token
from app.db import get_db
from app.models import InboundOrder, OutboundOrder, Product, StockBatch

router = APIRouter(prefix="/stock", tags=["stock"], dependencies=[Depends(require_token)])


def _level_for(db: Session, product_id: str) -> float:
    """单商品库存 = Σ入库 − Σ出库（均排除软删）。"""
    inbound = (
        db.query(func.coalesce(func.sum(InboundOrder.qty), 0.0))
        .filter_by(product_id=product_id)
        .filter(InboundOrder.deleted_at.is_(None))
        .scalar()
    )
    outbound = (
        db.query(func.coalesce(func.sum(OutboundOrder.qty), 0.0))
        .filter_by(product_id=product_id)
        .filter(OutboundOrder.deleted_at.is_(None))
        .scalar()
    )
    return float(inbound or 0.0) - float(outbound or 0.0)


@router.get("/levels")
def stock_levels(product_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    """库存聚合：按商品返回 {productId, name, unit, level}。"""
    products = db.query(Product).filter(Product.deleted_at.is_(None)).all()
    result: list[dict] = []
    for p in products:
        if product_id and p.id != product_id:
            continue
        result.append(
            {
                "productId": p.id,
                "name": p.name,
                "unit": p.unit,
                "level": _level_for(db, p.id),
            }
        )
    return result


@router.get("/expiring")
def stock_expiring(days: int = Query(default=3), db: Session = Depends(get_db)) -> list[dict]:
    """临期批次：expireDate 落在 [今天, 今天+days]。"""
    today = date.today()
    limit = today + timedelta(days=days)
    batches = (
        db.query(StockBatch)
        .join(Product, Product.id == StockBatch.product_id)
        .filter(StockBatch.deleted_at.is_(None))
        .filter(StockBatch.expire_date.isnot(None))
        .all()
    )
    result: list[dict] = []
    for b in batches:
        if b.expire_date is None:
            continue
        exp = b.expire_date.date()
        if today <= exp <= limit:
            product = db.get(Product, b.product_id)
            result.append(
                {
                    "product": product.name if product else b.product_id,
                    "batch": b.batch_no or b.id,
                    "daysLeft": (exp - today).days,
                }
            )
    return result


@router.get("/low")
def stock_low(db: Session = Depends(get_db)) -> list[dict]:
    """低库存：当前库存 ≤ 商品 lowStockThreshold。"""
    products = db.query(Product).filter(Product.deleted_at.is_(None)).all()
    result: list[dict] = []
    for p in products:
        level = _level_for(db, p.id)
        if level <= p.low_stock_threshold:
            result.append({"product": p.name, "level": level})
    return result
