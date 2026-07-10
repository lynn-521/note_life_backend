"""实体注册表：camelCase 同步键 -> (ORM 模型, Pydantic Schema, ID 前缀, 是否 append-only)。

供 /sync/pull|push 与批量 upsert 共用，确保实体键名与 App 端严格一致。
append-only 集合见 backend_design.md §1.7.3：stock_batches / inbound / outbound /
dose_schedules / dose_logs / reminder_logs。
"""

from app.models import (
    Category,
    DailyMeal,
    DoseLog,
    DoseSchedule,
    InboundOrder,
    Medication,
    Memo,
    Member,
    OutboundOrder,
    Product,
    Recipe,
    ReminderLog,
    ReminderRule,
    StockBatch,
    TravelDay,
    TravelItem,
    TravelPlan,
)
from app.schemas import (
    CategorySchema,
    DailyMealSchema,
    DoseLogSchema,
    DoseScheduleSchema,
    InboundOrderSchema,
    MedicationSchema,
    MemoSchema,
    MemberSchema,
    OutboundOrderSchema,
    ProductSchema,
    RecipeSchema,
    ReminderLogSchema,
    ReminderRuleSchema,
    StockBatchSchema,
    TravelDaySchema,
    TravelItemSchema,
    TravelPlanSchema,
)

# (Model, Schema, id_prefix, append_only)
REGISTRY: dict[str, tuple] = {
    "members": (Member, MemberSchema, "mem_", False),
    "categories": (Category, CategorySchema, "cat_", False),
    "products": (Product, ProductSchema, "prd_", False),
    "stockBatches": (StockBatch, StockBatchSchema, "bat_", True),
    "inbound": (InboundOrder, InboundOrderSchema, "ino_", True),
    "outbound": (OutboundOrder, OutboundOrderSchema, "out_", True),
    "medications": (Medication, MedicationSchema, "med_", False),
    "doseSchedules": (DoseSchedule, DoseScheduleSchema, "sch_", True),
    "doseLogs": (DoseLog, DoseLogSchema, "log_", True),
    "recipes": (Recipe, RecipeSchema, "rcp_", False),
    "dailyMeals": (DailyMeal, DailyMealSchema, "meal_", False),
    "memos": (Memo, MemoSchema, "memo_", False),
    "travelPlans": (TravelPlan, TravelPlanSchema, "trv_", False),
    "travelDays": (TravelDay, TravelDaySchema, "day_", False),
    "travelItems": (TravelItem, TravelItemSchema, "item_", False),
    "reminderRules": (ReminderRule, ReminderRuleSchema, "rule_", False),
    "reminderLogs": (ReminderLog, ReminderLogSchema, "rlog_", True),
}

# 流水类（append-only，合并即并集，不覆盖）。
APPEND_ONLY = {key for key, (_, _, _, ao) in REGISTRY.items() if ao}
