"""独立补充边界用例（QA 严过关）。

覆盖：
1. LWW 整行冲突（旧→新 / 新→旧，均保留新值）。
2. 软删传播（push deletedAt 非空 → pull 回传该实体且 deletedAt 非空）。
3. 库存聚合边界（入库 +5 → 牛奶 12.0；临期批次；低库存阈值）。
4. 鉴权（无 token / 错 token → 401；/healthz 公开 200；正确 token → 2xx）。

隔离策略：每个用例通过 fixture 获得「独立 SQLite 文件 + 独立 FAMILY_TOKEN」，
并在用例内显式 init_db() 建表+种子，避免与既有 test_api.py 或彼此污染。

注意：app.config.Settings 为 frozen dataclass，进程内仅在首次 import 时读取一次
环境变量，因此本文件在 fixture 内删除 app.* 模块强制按新环境（新 DB_PATH/
FAMILY_TOKEN）重新加载，保证「独立 token / 独立库」真正生效。
"""

import os
import sys
import tempfile

# 在导入 app 之前设置本测试自己的环境变量（独立 FAMILY_TOKEN）。
EDGE_TOKEN = "edge-family-token-0000"

from datetime import datetime, timedelta, timezone  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402


def _iso(dt: datetime) -> str:
    """格式化为 UTC ISO8601(Z)，与 App / 后端约定一致。"""
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _reset_app_state(db_path: str):
    """删除已加载的 app.* 模块并按新环境重新加载（Settings 仅首次 load 读 env）。"""
    for name in list(sys.modules):
        if name == "app" or name.startswith("app."):
            del sys.modules[name]
    # 重新加载（此时会读取新的 FAMILY_TOKEN / DB_PATH 环境变量）。
    from app.config import settings  # noqa: F401
    from app.db import init_db
    from app.main import app

    init_db()  # 显式建表 + 种子
    return app


def _make_client():
    """为每个用例构造独立 client：唯一 DB 文件 + 独立 token + 已 init_db。"""
    db = os.path.join(
        tempfile.gettempdir(), f"note_life_edge_{os.getpid()}_{id(object())}.db"
    )
    if os.path.exists(db):
        os.remove(db)
    os.environ["FAMILY_TOKEN"] = EDGE_TOKEN
    os.environ["DB_PATH"] = db
    app = _reset_app_state(db)
    client = TestClient(app)
    return client


HEADERS = {"Authorization": f"Bearer {EDGE_TOKEN}"}


# ---------------------------------------------------------------------------
# 1. LWW 整行冲突
# ---------------------------------------------------------------------------
def test_lww_old_then_new_keeps_new():
    """先 push 旧值，再 push 新值 → pull 后应为新值（整行 LWW）。"""
    client = _make_client()
    old = {
        "id": "memo_lww_a",
        "title": "OLD",
        "authorId": "mem_dad",
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    new = {
        "id": "memo_lww_a",
        "title": "NEW",
        "authorId": "mem_dad",
        "version": 2,
        "updatedAt": _iso(datetime(2024, 6, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    assert client.post("/sync/push", json={"changes": {"memos": [old]}}, headers=HEADERS).status_code == 200
    assert client.post("/sync/push", json={"changes": {"memos": [new]}}, headers=HEADERS).status_code == 200

    r = client.post("/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS)
    memos = {m["id"]: m for m in r.json()["changes"]["memos"]}
    assert memos["memo_lww_a"]["title"] == "NEW"


def test_lww_new_then_old_keeps_new():
    """先 push 新值，再 push 旧值 → 仍保留新值（较新整体覆盖）。"""
    client = _make_client()
    new = {
        "id": "memo_lww_b",
        "title": "NEW",
        "authorId": "mem_dad",
        "version": 2,
        "updatedAt": _iso(datetime(2024, 6, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    old = {
        "id": "memo_lww_b",
        "title": "OLD",
        "authorId": "mem_dad",
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    assert client.post("/sync/push", json={"changes": {"memos": [new]}}, headers=HEADERS).status_code == 200
    assert client.post("/sync/push", json={"changes": {"memos": [old]}}, headers=HEADERS).status_code == 200

    r = client.post("/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS)
    memos = {m["id"]: m for m in r.json()["changes"]["memos"]}
    assert memos["memo_lww_b"]["title"] == "NEW"


# ---------------------------------------------------------------------------
# 2. 软删传播
# ---------------------------------------------------------------------------
def test_soft_delete_propagation():
    """push 实体 → 再 push 同 id 且 deletedAt 非空 → pull 回传 deletedAt 非空。"""
    client = _make_client()
    create = {
        "id": "memo_soft",
        "title": "待删",
        "authorId": "mem_dad",
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    delete = {
        "id": "memo_soft",
        "title": "待删",
        "authorId": "mem_dad",
        "version": 2,
        "updatedAt": _iso(datetime(2024, 6, 1, tzinfo=timezone.utc)),
        "deletedAt": _iso(datetime(2024, 6, 1, tzinfo=timezone.utc)),
    }
    assert client.post("/sync/push", json={"changes": {"memos": [create]}}, headers=HEADERS).status_code == 200
    assert client.post("/sync/push", json={"changes": {"memos": [delete]}}, headers=HEADERS).status_code == 200

    r = client.post("/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS)
    memos = {m["id"]: m for m in r.json()["changes"]["memos"]}
    assert "memo_soft" in memos
    assert memos["memo_soft"]["deletedAt"] is not None


# ---------------------------------------------------------------------------
# 3. 库存聚合边界
# ---------------------------------------------------------------------------
def test_stock_levels_after_extra_inbound():
    """种子牛奶 10 入 / 3 出 = 7；再 push 一笔 +5 入库 → 牛奶应为 12.0。"""
    client = _make_client()
    inbound = {
        "id": "ino_edge_extra",
        "productId": "prd_milk",
        "qty": 5.0,
        "operatorId": "mem_dad",
        "at": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    assert client.post("/sync/push", json={"changes": {"inbound": [inbound]}}, headers=HEADERS).status_code == 200

    r = client.get("/stock/levels", headers=HEADERS)
    assert r.status_code == 200
    levels = {item["productId"]: item["level"] for item in r.json()}
    assert levels["prd_milk"] == 12.0


def test_stock_expiring_within_days():
    """push 一个临期批次（expire = 今天+1 天）→ /stock/expiring?days=3 应包含它。"""
    client = _make_client()
    expire = datetime.now(timezone.utc) + timedelta(days=1)
    batch = {
        "id": "bat_edge_exp",
        "productId": "prd_milk",
        "quantity": 2.0,
        "expireDate": _iso(expire),
        "batchNo": "EXP1",
        "inboundAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    assert client.post("/sync/push", json={"changes": {"stockBatches": [batch]}}, headers=HEADERS).status_code == 200

    r = client.get("/stock/expiring?days=3", headers=HEADERS)
    assert r.status_code == 200
    items = r.json()
    matched = [it for it in items if it["batch"] == "EXP1"]
    assert len(matched) == 1
    assert 0 <= matched[0]["daysLeft"] <= 3


def test_stock_low_threshold():
    """push 一个无入库且低库存阈值的商品 → /stock/low 应包含它，牛奶（7>5）不应在。"""
    client = _make_client()
    product = {
        "id": "prd_low",
        "name": "缺货测试品",
        "categoryId": "cat_food",
        "unit": "个",
        "lowStockThreshold": 5,
        "version": 1,
        "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
        "deletedAt": None,
    }
    assert client.post("/sync/push", json={"changes": {"products": [product]}}, headers=HEADERS).status_code == 200

    r = client.get("/stock/low", headers=HEADERS)
    assert r.status_code == 200
    low = {it["product"]: it["level"] for it in r.json()}
    assert low.get("缺货测试品") == 0.0
    assert "牛奶" not in low  # 牛奶 level=7 > 阈值5


# ---------------------------------------------------------------------------
# 4. 鉴权
# ---------------------------------------------------------------------------
def test_auth_no_token_returns_401():
    """无 Authorization 访问受保护端点 → 401。"""
    client = _make_client()
    r = client.get("/members")
    assert r.status_code in (401, 403)


def test_auth_wrong_token_returns_401():
    """错误 token 访问受保护端点 → 401。"""
    client = _make_client()
    r = client.get("/members", headers={"Authorization": "Bearer wrong-token"})
    assert r.status_code in (401, 403)


def test_healthz_public_returns_200():
    """/healthz 公开探活 → 200 且 status=ok。"""
    client = _make_client()
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_auth_correct_token_returns_2xx():
    """带正确 token 访问受保护端点 → 2xx。"""
    client = _make_client()
    r = client.get("/members", headers=HEADERS)
    assert 200 <= r.status_code < 300


# ---------------------------------------------------------------------------
# 5. P0 回归：push 多表 / pull aware since
# ---------------------------------------------------------------------------
def test_push_multi_table_all_keys_persisted():
    """一次 push body 含两个 key → 所有 key 的记录必须全部落库（回归：缩进 bug 曾导致首 key 之后全部静默丢失）。"""
    client = _make_client()
    body = {
        "changes": {
            "members": [
                {
                    "id": "mem_multi_a",
                    "name": "多表甲",
                    "color": 100,
                    "role": "member",
                    "version": 1,
                    "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
                    "deletedAt": None,
                }
            ],
            "categories": [
                {
                    "id": "cat_multi_a",
                    "name": "多表分类甲",
                    "kind": "food",
                    "version": 1,
                    "updatedAt": _iso(datetime(2024, 1, 1, tzinfo=timezone.utc)),
                    "deletedAt": None,
                }
            ],
        }
    }
    r = client.post("/sync/push", json=body, headers=HEADERS)
    assert r.status_code == 200
    # 两 key 共 2 条，applied 必须 ≥ 2（关键：非 1）
    assert r.json()["applied"] >= 2

    # pull 验证两个 key 都落库
    r2 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r2.status_code == 200
    changes = r2.json()["changes"]
    member_ids = {m["id"] for m in changes.get("members", [])}
    category_ids = {c["id"] for c in changes.get("categories", [])}
    assert "mem_multi_a" in member_ids
    assert "cat_multi_a" in category_ids


def test_pull_with_aware_since_iso_z():
    """pull 的 since 传 Aware ISO Z 字符串 → 必须 200 不抛 TypeError（回归：aware/naive 混比）。"""
    client = _make_client()
    # App 端惯例：since 用 UTC ISO 以 Z 结尾（被 FastAPI 解析为 aware datetime）
    r = client.post(
        "/sync/pull?since=2024-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r.status_code == 200
    body = r.json()
    assert "changes" in body
    assert "syncedAt" in body
