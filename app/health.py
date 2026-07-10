"""健康检查端点（公开探活，供 App 双地址 ApiClient 探测）。

GET /healthz -> {"status": "ok", "now": <ISO8601 Z>, "version": "1.0.0"}

设计依据：backend_design.md §1.5 / §2.2 —— App 用 isReachable 探测内/外网地址。
"""

from fastapi import APIRouter

from app import __version__
from app.crud import _now_iso

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict:
    """返回服务存活状态。"""
    return {
        "status": "ok",
        "now": _now_iso(),
        "version": __version__,
    }
