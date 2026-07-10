"""后端 API 冒烟测试（pytest + fastapi.testclient.TestClient）。

运行前需设置环境变量（在导入 app 之前）：
- FAMILY_TOKEN：开启鉴权，验证 401。
- DB_PATH：指向临时 SQLite，避免污染。

运行：
    pytest -q
"""

import os
import tempfile

# ---- 在导入 app 之前设置环境 ----
os.environ.setdefault("FAMILY_TOKEN", "test-family-token")
_DB = os.path.join(tempfile.gettempdir(), f"note_life_test_{os.getpid()}.db")
if os.path.exists(_DB):
    os.remove(_DB)
os.environ["DB_PATH"] = _DB

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

# 显式建表 + 种子（TestClient 未以 `with` 上下文使用时不会触发 lifespan 启动）。
init_db()

client = TestClient(app)
HEADERS = {"Authorization": "Bearer test-family-token"}


def test_healthz_public():
    """① /healthz 公开探活返回 200 与 status=ok。"""
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_protected_requires_token():
    """② 无 token 访问受保护端点应 401。"""
    r = client.get("/members")
    assert r.status_code in (401, 403)


def test_sync_push_pull():
    """③ 带 token 推送一条 member，再 pull 能拉回。"""
    push_body = {
        "changes": {
            "members": [
                {
                    "id": "mem_test",
                    "name": "测试员",
                    "color": 123456,
                    "role": "member",
                    "createdAt": "2024-01-01T00:00:00.000Z",
                    "updatedAt": "2024-01-01T00:00:00.000Z",
                    "version": 1,
                    "deletedAt": None,
                }
            ]
        }
    }
    r = client.post("/sync/push", json=push_body, headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["applied"] >= 1

    r2 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r2.status_code == 200
    members = r2.json()["changes"].get("members", [])
    ids = [m["id"] for m in members]
    assert "mem_test" in ids


def test_stock_levels_aggregation():
    """④ /stock/levels 实时聚合 Σ入库 − Σ出库（种子数据：牛奶 10 入 / 3 出 = 7）。"""
    r = client.get("/stock/levels", headers=HEADERS)
    assert r.status_code == 200
    levels = {item["productId"]: item["level"] for item in r.json()}
    assert "prd_milk" in levels
    assert levels["prd_milk"] == 7.0
