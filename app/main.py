"""FastAPI 应用入口。

- CORS：默认 `*` 允许家庭内网多端；可用 CORS_ORIGINS 收窄。
- 鉴权：所有数据路由（含 /sync、/stock、/reminders）经 `require_token` 依赖；
  /healthz 公开探活。
- 启动：建表 + 首次种子（见 db.init_db）。
- 后端只做「存储 + 聚合 + 同步合并」，不外发请求、不持有微信凭证（隐私内网化）。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import settings
from app.db import init_db
from app.health import router as health_router
from app.reminders import router as reminders_router
from app.routers import (
    categories,
    daily_meals,
    dose_logs,
    dose_schedules,
    inbound,
    inbound_detect,
    medications,
    memos,
    members,
    outbound,
    products,
    recipe_cookable_by,
    recipe_ingredients,
    recipes,
    reminder_logs,
    reminder_rules,
    stock_batches,
    travel_days,
    travel_items,
    travel_plans,
)
from app.stock import router as stock_router
from app.sync import router as sync_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动时建表 + 种子。"""
    init_db()
    yield


app = FastAPI(
    title="综合家庭管家（Family Butler）后端",
    version=__version__,
    description="家庭内部使用 · 无商业化 · 数据本地优先 · 隐私内网化",
    lifespan=lifespan,
)

# CORS：家庭内网多端含局域网 IP 直接可访问；生产建议收窄为家庭成员设备 origin。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # Bearer 走 header，无需 cookie
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- 公开探活（无鉴权）----
app.include_router(health_router)

# ---- 数据路由（均带 require_token 鉴权）----
app.include_router(members.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(stock_batches.router)
app.include_router(inbound.router)
app.include_router(inbound_detect.router)
app.include_router(outbound.router)
app.include_router(medications.router)
app.include_router(dose_schedules.router)
app.include_router(dose_logs.router)
app.include_router(recipes.router)
app.include_router(recipe_ingredients.router)
app.include_router(recipe_cookable_by.router)
app.include_router(daily_meals.router)
app.include_router(memos.router)
app.include_router(travel_plans.router)
app.include_router(travel_days.router)
app.include_router(travel_items.router)
app.include_router(reminder_rules.router)
app.include_router(reminder_logs.router)

# ---- 聚合 / 同步 / 提醒预留 ----
app.include_router(stock_router)
app.include_router(sync_router)
app.include_router(reminders_router)


@app.get("/")
def root() -> dict:
    """根路径简要信息。"""
    return {
        "name": "Family Butler Backend",
        "version": __version__,
        "docs": "/docs",
        "health": "/healthz",
    }
