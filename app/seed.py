"""首启动种子数据。

仅当无任何成员时写入（幂等）：
- 5 位成员：爸 / 妈 / 宝 / 奶 / 爷（爸 为管理员）
- 4 个分类：食物 / 药品 / 日用品 / 其他
- 1 个示例商品（牛奶）+ 入库/出库流水 + 库存批次，便于验证 /stock 聚合

设计依据：backend_design.md §1.2（seed 说明）与 §1.10。
"""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.crud import now_utc
from app.models import (
    Category,
    InboundOrder,
    Member,
    OutboundOrder,
    Product,
    StockBatch,
)


def seed_if_empty(db: Session) -> None:
    """若数据库为空（无成员）则写入种子。"""
    if db.query(Member).first() is not None:
        return

    now = now_utc()

    # ---- 成员 ----
    members = [
        Member(id="mem_dad", name="爸", color=0xE57373, role="admin",
               created_at=now, updated_at=now, version=1),
        Member(id="mem_mom", name="妈", color=0x64B5F6, role="member",
               created_at=now, updated_at=now, version=1),
        Member(id="mem_bao", name="宝", color=0x81C784, role="member",
               created_at=now, updated_at=now, version=1),
        Member(id="mem_gma", name="奶", color=0xFFB74D, role="member",
               created_at=now, updated_at=now, version=1),
        Member(id="mem_gpa", name="爷", color=0xBA68C8, role="member",
               created_at=now, updated_at=now, version=1),
    ]
    db.add_all(members)

    # ---- 分类 ----
    categories = [
        Category(id="cat_food", name="食物", kind="food",
                 created_at=now, updated_at=now, version=1),
        Category(id="cat_medicine", name="药品", kind="medicine",
                 created_at=now, updated_at=now, version=1),
        Category(id="cat_daily", name="日用品", kind="daily",
                 created_at=now, updated_at=now, version=1),
        Category(id="cat_other", name="其他", kind="other",
                 created_at=now, updated_at=now, version=1),
    ]
    db.add_all(categories)

    # ---- 示例商品 + 流水 + 批次（用于 /stock 验证）----
    product = Product(
        id="prd_milk", name="牛奶", category_id="cat_food", unit="盒",
        low_stock_threshold=5, created_at=now, updated_at=now, version=1,
    )
    db.add(product)

    inbound = InboundOrder(
        id="ino_seed", product_id="prd_milk", qty=10.0, operator_id="mem_dad",
        at=now, note="种子入库", created_at=now, updated_at=now, version=1,
    )
    outbound = OutboundOrder(
        id="out_seed", product_id="prd_milk", qty=3.0, reason="consume",
        operator_id="mem_mom", at=now, note="种子出库",
        created_at=now, updated_at=now, version=1,
    )
    batch = StockBatch(
        id="bat_seed", product_id="prd_milk", quantity=10.0,
        expire_date=now + timedelta(days=5), batch_no="B2024",
        inbound_at=now, created_at=now, updated_at=now, version=1,
    )
    db.add_all([inbound, outbound, batch])

    db.commit()
