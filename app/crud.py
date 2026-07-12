"""通用 CRUD / 同步辅助工具。

主要职责：
1. camelCase（App JSON 键 / Pydantic 字段）与 snake_case（SQLAlchemy 列）互转。
2. DateTime 统一为「无时区但表示 UTC」并在输出时补 `Z`（与 App `fromJson` 对齐）。
3. Pydantic Schema <-> ORM Row 的双向转换，供 18 个资源路由与 /sync 共用。

设计铁律：backend_design.md §1.4.4 —— 字段零错位，camelCase 一一对应。
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable, Optional, Type, TypeVar

from pydantic import BaseModel

SCHEMA = TypeVar("SCHEMA", bound=BaseModel)


# ---------------------------------------------------------------------------
# 命名转换
# ---------------------------------------------------------------------------

_CAMEL_RE_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_RE_2 = re.compile(r"([a-z0-9])([A-Z])")


def camel_to_snake(name: str) -> str:
    """camelCase -> snake_case。

    例：categoryId -> category_id；lowStockThreshold -> low_stock_threshold；
        cookableBy -> cookable_by；wxUid -> wx_uid。
    """
    step = _CAMEL_RE_1.sub(r"\1_\2", name)
    return _CAMEL_RE_2.sub(r"\1_\2", step).lower()


# ---------------------------------------------------------------------------
# 时间工具
# ---------------------------------------------------------------------------


def now_utc() -> datetime:
    """当前 UTC 时间（naive，但表示 UTC）。SQLite 无时区，统一存 naive UTC。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _dt_to_iso_z(value: datetime) -> str:
    """将 datetime 规范为 UTC ISO8601 并以 Z 结尾（App 期望格式）。"""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    value = value.replace(tzinfo=timezone.utc)
    iso = value.isoformat()
    if iso.endswith("+00:00"):
        iso = iso[:-6] + "Z"
    return iso


def _now_iso() -> str:
    """当前 UTC 的 ISO8601(Z) 字符串。"""
    return _dt_to_iso_z(now_utc())


def _to_naive_utc(value: Any) -> Any:
    """将输入（datetime 或 ISO 字符串）转换为 naive UTC datetime。

    用于 Pydantic 的 BeforeValidator：避免 aware / naive 比较错误。

    关键：Pydantic 会**先**执行本 BeforeValidator、**后**做 datetime 类型强制。
    因此当请求体传的是 ISO 字符串（如 "2024-01-01T00:00:00.000Z"）时，本函数
    拿到的是字符串而非 datetime，必须在此就地解析并规整为 naive UTC，否则后续
    类型强制会把它解析成 aware datetime，污染存储与 LWW 比较。
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if isinstance(value, str):
        # 兼容末尾的 Z（ISO8601 UTC 标记）。
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    return value


# ---------------------------------------------------------------------------
# ID 生成
# ---------------------------------------------------------------------------


def generate_id(prefix: str) -> str:
    """生成带实体前缀的全局唯一 ID（如 prd_<uuid hex>）。"""
    return f"{prefix}{uuid.uuid4().hex}"


# ---------------------------------------------------------------------------
# Schema <-> ORM 转换
# ---------------------------------------------------------------------------


def schema_to_orm_kwargs(schema: BaseModel, exclude: Iterable[str] = ()) -> dict:
    """将 Pydantic Schema（camelCase 字段）转为 ORM 构造/更新用的 snake_case 字典。

    - model_dump(python 模式) 保留 datetime 对象与 enum 实例（when_used="json" 保证不提前序列化）。
    - `exclude` 用于菜谱等带嵌套子表的实体（ingredients/cookableBy 不对应列）。
    """
    exclude_set = set(exclude)
    data = schema.model_dump()
    return {
        camel_to_snake(k): v for k, v in data.items() if k not in exclude_set
    }


def orm_to_schema_dict(row: Any, schema_cls: Type[SCHEMA]) -> dict:
    """将 ORM Row 转为 camelCase 字典（DateTime 字段序列化为 UTC ISO Z）。

    关键：pull 响应中每个 row 的 datetime 字段必须以 'Z' 结尾（cross-repo
    conventions.md §1）。ORM 列存的是 naive UTC，FastAPI 默认 JSON 编码器
    会输出 naive ISO（无 Z），App 端 `UtcDateTimeConverter.fromJson` 用
    `DateTime.parse(json).toUtc()` 在本地时区下会减 8 小时 → 软删时间偏移 bug。

    修法：逐字段判断，datetime 实例走 `_dt_to_iso_z` 强转。
    """
    out: dict = {}
    for fname in schema_cls.model_fields:
        val = getattr(row, camel_to_snake(fname), None)
        if isinstance(val, datetime):
            val = _dt_to_iso_z(val)
        out[fname] = val
    return out


def orm_to_schema(row: Any, schema_cls: Type[SCHEMA]) -> SCHEMA:
    """将 ORM Row 转为 Pydantic Schema 实例。"""
    return schema_cls(**orm_to_schema_dict(row, schema_cls))
