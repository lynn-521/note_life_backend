"""Pydantic v2 请求/响应模型。

字段名全 camelCase，与 App 端 `fromJson` 一一对应（字段零错位铁律）。
- DateTime 用 `UtcDateTime`：输入接受 ISO（含 Z），输出强制 UTC 并以 Z 结尾。
- 枚举用 `str, Enum`，值与 App `.name` 一致。
- num -> float；List[str] / Map -> 对应 list / dict。
- 同步列 createdAt/updatedAt/version/deletedAt 在实体 schema 中均为可选（便于服务端生成）。

设计依据：backend_design.md §1.4.3 / §1.4.4。
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, BeforeValidator, PlainSerializer
from typing_extensions import Annotated

from app.crud import _dt_to_iso_z, _to_naive_utc, now_utc
from app.enums import (
    CategoryKind,
    ChannelType,
    DoseStatus,
    Frequency,
    MealType,
    MedicationType,
    MemberRole,
    OutboundReason,
    ReminderType,
    TravelItemType,
)


# ---------------------------------------------------------------------------
# DateTime 注解：输入规范化（naive UTC），输出 ISO8601(Z)。
# ---------------------------------------------------------------------------

UtcDateTime = Annotated[
    datetime,
    BeforeValidator(_to_naive_utc),
    PlainSerializer(_dt_to_iso_z, return_type=str, when_used="json"),
]


class BaseSchema(BaseModel):
    """所有 schema 的基类：允许按字段名填充（便于 camelCase 对齐）。"""

    model_config = ConfigDict(populate_by_name=True)


# ===========================================================================
# 仓库组
# ===========================================================================


class MemberSchema(BaseSchema):
    id: str
    name: str
    avatar: Optional[str] = None
    role: MemberRole = MemberRole.member
    wxUid: Optional[str] = None
    color: int = 0
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class CategorySchema(BaseSchema):
    id: str
    name: str
    kind: CategoryKind = CategoryKind.other
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class ProductSchema(BaseSchema):
    id: str
    name: str
    categoryId: str
    unit: str = "个"
    barcode: Optional[str] = None
    location: Optional[str] = None
    lowStockThreshold: int = 1
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class StockBatchSchema(BaseSchema):
    id: str
    productId: str
    quantity: float = 0.0
    expireDate: Optional[UtcDateTime] = None
    batchNo: Optional[str] = None
    inboundAt: UtcDateTime = Field(default_factory=lambda: now_utc())
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class InboundOrderSchema(BaseSchema):
    id: str
    productId: str
    qty: float = 0.0
    operatorId: str
    at: UtcDateTime = Field(default_factory=lambda: now_utc())
    note: Optional[str] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class OutboundOrderSchema(BaseSchema):
    id: str
    productId: str
    qty: float = 0.0
    reason: OutboundReason = OutboundReason.consume
    operatorId: str
    at: UtcDateTime = Field(default_factory=lambda: now_utc())
    note: Optional[str] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


# ===========================================================================
# 健康组
# ===========================================================================


class MedicationSchema(BaseSchema):
    id: str
    memberId: str
    name: str
    type: MedicationType = MedicationType.medicine
    dosage: str = ""
    frequency: Frequency = Frequency.dailyN
    times: List[str] = Field(default_factory=list)
    startDate: Optional[UtcDateTime] = None
    endDate: Optional[UtcDateTime] = None
    active: bool = True
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class DoseScheduleSchema(BaseSchema):
    id: str
    medicationId: str
    memberId: str
    scheduledTime: UtcDateTime = Field(default_factory=lambda: now_utc())
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class DoseLogSchema(BaseSchema):
    id: str
    medicationId: str
    memberId: str
    scheduledTime: UtcDateTime = Field(default_factory=lambda: now_utc())
    status: DoseStatus = DoseStatus.pending
    takenAt: Optional[UtcDateTime] = None
    note: Optional[str] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


# ===========================================================================
# 餐桌组
# ===========================================================================


class RecipeIngredientSchema(BaseSchema):
    productId: str
    amount: float
    unit: Optional[str] = None


class RecipeCookableBySchema(BaseSchema):
    recipeId: str
    memberId: str


class RecipeSchema(BaseSchema):
    id: str
    name: str
    steps: str = ""
    servings: int = 1
    tags: List[str] = Field(default_factory=list)
    authorId: str
    ingredients: List[RecipeIngredientSchema] = Field(default_factory=list)
    cookableBy: List[str] = Field(default_factory=list)
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class DailyMealSchema(BaseSchema):
    id: str
    date: UtcDateTime = Field(default_factory=lambda: now_utc())
    mealType: MealType = MealType.breakfast
    recipeId: str
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


# ===========================================================================
# 生活组
# ===========================================================================


class MemoSchema(BaseSchema):
    id: str
    title: str
    body: str = ""
    authorId: str
    pinned: bool = False
    done: bool = False
    dueAt: Optional[UtcDateTime] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class TravelPlanSchema(BaseSchema):
    id: str
    title: str
    start: UtcDateTime = Field(default_factory=lambda: now_utc())
    end: UtcDateTime = Field(default_factory=lambda: now_utc())
    memberIds: List[str] = Field(default_factory=list)
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class TravelDaySchema(BaseSchema):
    id: str
    planId: str
    dayIndex: int = 0
    date: UtcDateTime = Field(default_factory=lambda: now_utc())
    agenda: str = ""
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class TravelItemSchema(BaseSchema):
    id: str
    planId: str
    type: TravelItemType = TravelItemType.luggage
    name: str
    qty: Optional[float] = None
    amount: Optional[float] = None
    done: bool = False
    assignedTo: Optional[str] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


# ===========================================================================
# 提醒组
# ===========================================================================


class ReminderRuleSchema(BaseSchema):
    id: str
    type: ReminderType = ReminderType.custom
    sourceRef: str = ""
    channel: ChannelType = ChannelType.localLog
    config: Dict[str, Any] = Field(default_factory=dict)
    memberId: Optional[str] = None
    enabled: bool = True
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


class ReminderLogSchema(BaseSchema):
    id: str
    ruleId: str
    firedAt: UtcDateTime = Field(default_factory=lambda: now_utc())
    channel: ChannelType = ChannelType.localLog
    status: str = "pending"
    payload: Optional[str] = None
    createdAt: Optional[UtcDateTime] = None
    updatedAt: Optional[UtcDateTime] = None
    version: int = 1
    deletedAt: Optional[UtcDateTime] = None


# ===========================================================================
# 同步协议
# ===========================================================================


class SyncPullResp(BaseSchema):
    """POST /sync/pull 的响应：changes 为各实体 camelCase JSON 字典列表。"""

    syncedAt: UtcDateTime
    changes: Dict[str, List[Dict[str, Any]]]


class SyncPushReq(BaseSchema):
    """POST /sync/push 的请求：changes key 为 camelCase 实体名。"""

    changes: Dict[str, List[Dict[str, Any]]]


# ===========================================================================
# 提醒预留
# ===========================================================================


class PendingReminder(BaseSchema):
    """GET /reminders/pending 返回结构（首版占位，供未来云函数消费）。"""

    ruleId: str
    type: ReminderType
    memberId: Optional[str] = None
    title: str
    body: str
    dueAt: Optional[UtcDateTime] = None
