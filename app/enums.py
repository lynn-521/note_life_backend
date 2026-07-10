"""全局枚举定义。

枚举值名称与 App 端 `lib/data/models/enums.dart` 的 `.name` 完全一致（小写蛇形）。
序列化由 Pydantic 按 `str, Enum` 处理为字符串；SQLite 中存为字符串。
"""

from enum import Enum


class CategoryKind(str, Enum):
    """商品分类种类。"""

    food = "food"
    medicine = "medicine"
    daily = "daily"
    other = "other"


class OutboundReason(str, Enum):
    """出库原因。"""

    consume = "consume"
    discard = "discard"
    other = "other"


class MedicationType(str, Enum):
    """用药类型。"""

    medicine = "medicine"
    supplement = "supplement"


class Frequency(str, Enum):
    """用药频率。"""

    dailyN = "dailyN"
    specific = "specific"


class DoseStatus(str, Enum):
    """服药状态。"""

    pending = "pending"
    done = "done"
    skipped = "skipped"


class ChannelType(str, Enum):
    """通知渠道类型。"""

    wxpusher = "wxpusher"
    groupBot = "groupBot"
    oa = "oa"
    miniProgram = "miniProgram"
    localLog = "localLog"


class ReminderType(str, Enum):
    """提醒规则类型。"""

    expiry = "expiry"
    lowstock = "lowstock"
    medication = "medication"
    dailyRecipe = "dailyRecipe"
    custom = "custom"


class MealType(str, Enum):
    """餐别。"""

    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"
    snack = "snack"


class TravelItemType(str, Enum):
    """旅游清单项类型。"""

    luggage = "luggage"
    budget = "budget"


class MemberRole(str, Enum):
    """家庭成员角色。"""

    admin = "admin"
    member = "member"
