"""提醒预留接口：GET /reminders/pending。

首版后端不接微信、不做主动调度（见 backend_design.md §1.9）。
本端点按 reminder_rules + reminder_logs 计算「待发提醒」列表，供未来云函数 /
WxPusher 消费。当前直接返回启用的规则映射而成的待发项。
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import require_token
from app.crud import now_utc
from app.db import get_db
from app.models import ReminderLog, ReminderRule
from app.schemas import PendingReminder

router = APIRouter(
    prefix="/reminders", tags=["reminders"], dependencies=[Depends(require_token)]
)


@router.get("/pending", response_model=list[PendingReminder])
def pending_reminders(
    due_before: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PendingReminder]:
    """返回到期前待发提醒（首版：启用规则映射为待发项）。

    - due_before：可选过滤（预留，当前未强制按时间裁剪，便于未来扩展）。
    """
    rules = (
        db.query(ReminderRule)
        .filter(ReminderRule.enabled.is_(True))
        .filter(ReminderRule.deleted_at.is_(None))
        .all()
    )
    out: list[PendingReminder] = []
    for rule in rules:
        # 读取配置中的标题/正文（若有），否则用规则类型生成默认文案。
        cfg = rule.config or {}
        title = cfg.get("title") or f"提醒：{rule.type.value}"
        body = cfg.get("body") or f"来源 {rule.source_ref}"
        due = cfg.get("dueAt")
        out.append(
            PendingReminder(
                ruleId=rule.id,
                type=rule.type,
                memberId=rule.member_id,
                title=str(title),
                body=str(body),
                dueAt=datetime.fromisoformat(due) if due else None,
            )
        )
    return out
