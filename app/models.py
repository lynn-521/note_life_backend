"""SQLAlchemy ORM 模型（21 实体 / 19 表）。

字段严格对齐 App 端 `lib/data/models/*`：
- 13 个带 SyncEntity 的模型 + 4 个需扩同步列的模型（daily_meals / travel_days /
  travel_items / reminder_logs）均含 created_at/updated_at/version/deleted_at。
- 2 个子表（recipe_ingredients / recipe_cookable_by）为复合主键，无独立 id、无同步列，
  随 Recipe 内嵌同步。

类型铁律（backend_design.md §1.4.4）：
- DateTime 存 naive UTC。
- num -> Float(REAL)；枚举 -> String（存 .name）。
- times/tags/memberIds/config 等 -> JSONText。
- 4 个扩展表的同步列后缀与主体一致。
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db import Base, JSONText


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ===========================================================================
# 仓库组
# ===========================================================================


class Member(Base):
    __tablename__ = "members"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    avatar = Column(Text, nullable=True)
    role = Column(String(20), nullable=False, default="member")
    wx_uid = Column(Text, nullable=True)
    color = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class Category(Base):
    __tablename__ = "categories"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    kind = Column(String(20), nullable=False, default="other")
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class Product(Base):
    __tablename__ = "products"

    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    category_id = Column(String(36), nullable=False)
    unit = Column(String(20), nullable=False, default="个")
    barcode = Column(Text, nullable=True)
    location = Column(Text, nullable=True)
    low_stock_threshold = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class StockBatch(Base):
    __tablename__ = "stock_batches"

    id = Column(String(36), primary_key=True)
    product_id = Column(String(36), nullable=False)
    quantity = Column(Float, nullable=False, default=0.0)
    expire_date = Column(DateTime, nullable=True)
    batch_no = Column(Text, nullable=True)
    inbound_at = Column(DateTime, nullable=False, default=_now)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class InboundOrder(Base):
    __tablename__ = "inbound"

    id = Column(String(36), primary_key=True)
    product_id = Column(String(36), nullable=False)
    qty = Column(Float, nullable=False, default=0.0)
    operator_id = Column(String(36), nullable=False)
    at = Column(DateTime, nullable=False, default=_now)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class OutboundOrder(Base):
    __tablename__ = "outbound"

    id = Column(String(36), primary_key=True)
    product_id = Column(String(36), nullable=False)
    qty = Column(Float, nullable=False, default=0.0)
    reason = Column(String(20), nullable=False, default="consume")
    operator_id = Column(String(36), nullable=False)
    at = Column(DateTime, nullable=False, default=_now)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


# ===========================================================================
# 健康组
# ===========================================================================


class Medication(Base):
    __tablename__ = "medications"

    id = Column(String(36), primary_key=True)
    member_id = Column(String(36), nullable=False)
    name = Column(String(200), nullable=False)
    type = Column(String(20), nullable=False, default="medicine")
    dosage = Column(String(100), nullable=False, default="")
    frequency = Column(String(20), nullable=False, default="dailyN")
    times = Column(JSONText, nullable=False, default=list)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class DoseSchedule(Base):
    __tablename__ = "dose_schedules"

    id = Column(String(36), primary_key=True)
    medication_id = Column(String(36), nullable=False)
    member_id = Column(String(36), nullable=False)
    scheduled_time = Column(DateTime, nullable=False, default=_now)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class DoseLog(Base):
    __tablename__ = "dose_logs"

    id = Column(String(36), primary_key=True)
    medication_id = Column(String(36), nullable=False)
    member_id = Column(String(36), nullable=False)
    scheduled_time = Column(DateTime, nullable=False, default=_now)
    status = Column(String(20), nullable=False, default="pending")
    taken_at = Column(DateTime, nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


# ===========================================================================
# 餐桌组
# ===========================================================================


class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    steps = Column(Text, nullable=False, default="")
    servings = Column(Integer, nullable=False, default=1)
    tags = Column(JSONText, nullable=False, default=list)
    author_id = Column(String(36), nullable=False)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)

    ingredients = relationship(
        "RecipeIngredient",
        cascade="all, delete-orphan",
        backref="recipe",
        lazy="select",
    )
    cookable_by = relationship(
        "RecipeCookableBy",
        cascade="all, delete-orphan",
        backref="recipe",
        lazy="select",
    )


class RecipeIngredient(Base):
    """菜谱食材子表（复合主键，随 Recipe 内嵌同步）。"""

    __tablename__ = "recipe_ingredients"

    recipe_id = Column(String(36), ForeignKey("recipes.id"), primary_key=True)
    product_id = Column(String(36), primary_key=True)
    amount = Column(Float, nullable=False, default=0.0)
    unit = Column(String(50), nullable=True)


class RecipeCookableBy(Base):
    """菜谱「谁会做」子表（复合主键，随 Recipe 内嵌同步）。"""

    __tablename__ = "recipe_cookable_by"

    recipe_id = Column(String(36), ForeignKey("recipes.id"), primary_key=True)
    member_id = Column(String(36), primary_key=True)


class DailyMeal(Base):
    """每日菜单（App 端原无同步列，后端补 created_at/updated_at/version/deleted_at）。"""

    __tablename__ = "daily_meals"

    id = Column(String(36), primary_key=True)
    date = Column(DateTime, nullable=False, default=_now)
    meal_type = Column(String(20), nullable=False, default="breakfast")
    recipe_id = Column(String(36), nullable=False)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


# ===========================================================================
# 生活组
# ===========================================================================


class Memo(Base):
    __tablename__ = "memos"

    id = Column(String(36), primary_key=True)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False, default="")
    author_id = Column(String(36), nullable=False)
    pinned = Column(Boolean, nullable=False, default=False)
    done = Column(Boolean, nullable=False, default=False)
    due_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class TravelPlan(Base):
    __tablename__ = "travel_plans"

    id = Column(String(36), primary_key=True)
    title = Column(String(200), nullable=False)
    start = Column(DateTime, nullable=False, default=_now)
    end = Column(DateTime, nullable=False, default=_now)
    member_ids = Column(JSONText, nullable=False, default=list)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class TravelDay(Base):
    """旅游行程日（后端补同步列）。"""

    __tablename__ = "travel_days"

    id = Column(String(36), primary_key=True)
    plan_id = Column(String(36), nullable=False)
    day_index = Column(Integer, nullable=False, default=0)
    date = Column(DateTime, nullable=False, default=_now)
    agenda = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class TravelItem(Base):
    """旅游清单项（后端补同步列）。"""

    __tablename__ = "travel_items"

    id = Column(String(36), primary_key=True)
    plan_id = Column(String(36), nullable=False)
    type = Column(String(20), nullable=False, default="luggage")
    name = Column(String(200), nullable=False)
    qty = Column(Float, nullable=True)
    amount = Column(Float, nullable=True)
    done = Column(Boolean, nullable=False, default=False)
    assigned_to = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


# ===========================================================================
# 提醒组
# ===========================================================================


class ReminderRule(Base):
    __tablename__ = "reminder_rules"

    id = Column(String(36), primary_key=True)
    type = Column(String(20), nullable=False, default="custom")
    source_ref = Column(String(200), nullable=False, default="")
    channel = Column(String(20), nullable=False, default="localLog")
    config = Column(JSONText, nullable=False, default=dict)
    member_id = Column(Text, nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)


class ReminderLog(Base):
    """提醒下发日志（后端补同步列）。"""

    __tablename__ = "reminder_logs"

    id = Column(String(36), primary_key=True)
    rule_id = Column(String(36), nullable=False)
    fired_at = Column(DateTime, nullable=False, default=_now)
    channel = Column(String(20), nullable=False, default="localLog")
    status = Column(String(20), nullable=False, default="pending")
    payload = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now)
    version = Column(Integer, default=1)
    deleted_at = Column(DateTime, nullable=True)
