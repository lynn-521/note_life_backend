"""鉴权：家庭共享密钥（FAMILY_TOKEN）Bearer 校验。

- 所有数据路由（/sync、/stock、/members ...、/recipes ...、/reminders）均依赖 `require_token`。
- `/healthz` 公开探活，不依赖此依赖。
- FAMILY_TOKEN 为空时放行（仅用于本地未配置密钥的调试场景）。

设计依据：backend_design.md §1.8 —— 无 OAuth / 无账号系统，家庭共享一把密钥即可。
"""

from fastapi import Depends, Header, HTTPException

from app.config import settings


def require_token(authorization: str | None = Header(default=None)) -> None:
    """校验 `Authorization: Bearer <FAMILY_TOKEN>`。缺失或错误返回 401。"""
    if not settings.family_token:
        # 未配置密钥：本地调试模式，放行。
        return
    expected = f"Bearer {settings.family_token}"
    if not authorization or authorization != expected:
        raise HTTPException(status_code=401, detail="invalid or missing token")
