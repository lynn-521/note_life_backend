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


def test_partial_request_uses_defaults():
    """⑤ push product 时缺省 unit / lowStockThreshold → 服务端补齐 ORM 默认值（"个" / 1）。

    验证 Pydantic schema 的 default 与 ORM column default 对齐：
    客户端（如 curl 或后续 SDK）不传带默认值的字段时不再 422，
    pull 回看时这些字段已被 schema 默认值填好。
    """
    product = {
        "id": "prd_partial_default",
        "name": "缺字段测试商品",
        "categoryId": "cat_food",
        # 故意不传 unit / lowStockThreshold / barcode / location
        "version": 1,
        "updatedAt": "2024-01-01T00:00:00.000Z",
        "deletedAt": None,
    }
    r = client.post(
        "/sync/push",
        json={"changes": {"products": [product]}},
        headers=HEADERS,
    )
    assert r.status_code == 200
    assert r.json()["applied"] >= 1

    r2 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r2.status_code == 200
    products = {p["id"]: p for p in r2.json()["changes"].get("products", [])}
    assert "prd_partial_default" in products
    pulled = products["prd_partial_default"]
    # 验证 Pydantic schema default 与 ORM default 一致
    assert pulled["unit"] == "个"
    assert pulled["lowStockThreshold"] == 1

    # --- 回归：补 3 个漏 default 的字段 ---
    # 1) MemberSchema.color: int = 0
    member = {
        "id": "mem_partial_default",
        "name": "缺字段测试成员",
        "role": "member",
        # 故意不传 color / avatar / wxUid
        "version": 1,
        "updatedAt": "2024-01-01T00:00:00.000Z",
        "deletedAt": None,
    }
    r = client.post(
        "/sync/push",
        json={"changes": {"members": [member]}},
        headers=HEADERS,
    )
    assert r.status_code == 200, f"members push failed: {r.text}"

    r3 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r3.status_code == 200
    members = {m["id"]: m for m in r3.json()["changes"].get("members", [])}
    assert "mem_partial_default" in members
    assert members["mem_partial_default"]["color"] == 0

    # 2) InboundOrderSchema.at: UtcDateTime = Field(default_factory=now_utc)
    inbound = {
        "id": "ino_partial_default",
        "productId": "prd_milk",
        "operatorId": "mem_dad",
        # 故意不传 at / qty / note
        "version": 1,
        "updatedAt": "2024-01-01T00:00:00.000Z",
        "deletedAt": None,
    }
    r = client.post(
        "/sync/push",
        json={"changes": {"inbound": [inbound]}},
        headers=HEADERS,
    )
    assert r.status_code == 200, f"inbound push failed: {r.text}"

    r4 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r4.status_code == 200
    inbounds = {i["id"]: i for i in r4.json()["changes"].get("inbound", [])}
    assert "ino_partial_default" in inbounds
    assert inbounds["ino_partial_default"]["at"] is not None
    assert inbounds["ino_partial_default"]["qty"] == 0.0

    # 3) StockBatchSchema.inboundAt: UtcDateTime = Field(default_factory=now_utc)
    # 需要先 push 一个 product 引用（用现有的 prd_milk）
    batch = {
        "id": "bat_partial_default",
        "productId": "prd_milk",
        "quantity": 1.0,
        # 故意不传 inboundAt / expireDate / batchNo
        "version": 1,
        "updatedAt": "2024-01-01T00:00:00.000Z",
        "deletedAt": None,
    }
    r = client.post(
        "/sync/push",
        json={"changes": {"stockBatches": [batch]}},
        headers=HEADERS,
    )
    assert r.status_code == 200, f"stockBatches push failed: {r.text}"

    r5 = client.post(
        "/sync/pull?since=1970-01-01T00:00:00.000Z", headers=HEADERS
    )
    assert r5.status_code == 200
    batches = {b["id"]: b for b in r5.json()["changes"].get("stockBatches", [])}
    assert "bat_partial_default" in batches
    assert batches["bat_partial_default"]["inboundAt"] is not None


# ---------------------------------------------------------------------------
# 6. 拍照入库：/inbound/detect（mock 多物识别 stub，预留 LLM 接入）
# ---------------------------------------------------------------------------
def test_inbound_detect_returns_mock_detections():
    """⑥ POST /inbound/detect 接受 multipart 图片，返回 imageId + 3 个候选 detections。

    验证要点：
    - 200 status
    - imageId 以 `img_` 开头
    - detections 长度 == 3（番茄 / 生菜 / 生姜）
    - 每个 detection 都有 id / label / categoryHint / confidence / bbox
    - bbox 4 个字段（x / y / w / h）都在 [0, 1]
    - confidence 在 [0.7, 0.95]
    - categoryHint == "food"
    """
    from io import BytesIO

    from PIL import Image

    # 用 PIL 生成 1x1 红色 PNG
    buf = BytesIO()
    Image.new("RGB", (1, 1), (255, 0, 0)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    r = client.post(
        "/inbound/detect",
        files={"file": ("test.png", png_bytes, "image/png")},
        headers=HEADERS,
    )
    assert r.status_code == 200, f"detect failed: {r.text}"
    body = r.json()

    # 1. imageId 格式
    assert "imageId" in body
    assert isinstance(body["imageId"], str)
    assert body["imageId"].startswith("img_")

    # 2. detections 长度
    assert "detections" in body
    detections = body["detections"]
    assert isinstance(detections, list)
    assert len(detections) == 3, f"expected 3 detections, got {len(detections)}"

    # 3. 字段完整性 + 格式
    labels = set()
    for det in detections:
        assert det["id"].startswith("det_")
        assert det["label"] in {"番茄", "生菜", "生姜"}
        labels.add(det["label"])
        assert det["categoryHint"] == "food"
        assert 0.7 <= det["confidence"] <= 0.95

        bbox = det["bbox"]
        for key in ("x", "y", "w", "h"):
            assert key in bbox, f"missing bbox.{key} in {det}"
            assert 0.0 <= bbox[key] <= 1.0, f"bbox.{key}={bbox[key]} out of [0,1]"
        # x + w ≤ 1 且 y + h ≤ 1（bbox 不出图）
        assert bbox["x"] + bbox["w"] <= 1.0 + 1e-9
        assert bbox["y"] + bbox["h"] <= 1.0 + 1e-9
        # w / h > 0
        assert bbox["w"] > 0
        assert bbox["h"] > 0

    # 4. 三个 label 都要在
    assert labels == {"番茄", "生菜", "生姜"}

    # 5. imageId 唯一性（连续 3 次调用 id 不重复）—— 防止 stub 用错 random/UUID 配置
    ids = set()
    for _ in range(3):
        r2 = client.post(
            "/inbound/detect",
            files={"file": ("t.png", png_bytes, "image/png")},
            headers=HEADERS,
        )
        assert r2.status_code == 200
        ids.add(r2.json()["imageId"])
    assert len(ids) == 3, f"imageId not unique across calls: {ids}"

    # 6. bbox 随机微调生效 —— 同一 image 两次调用 bbox 应至少有一个不同
    bboxes1 = [tuple(d["bbox"].values()) for d in detections]
    r3 = client.post(
        "/inbound/detect",
        files={"file": ("t.png", png_bytes, "image/png")},
        headers=HEADERS,
    )
    bboxes2 = [tuple(d["bbox"].values()) for d in r3.json()["detections"]]
    # 因为有 3 个候选各 ±0.02，3 次比较必有至少 1 个 bbox 不同
    assert bboxes1 != bboxes2, "bbox should jitter across calls"

    # 7. 401 鉴权说明：
    # /inbound/detect 走 require_token 依赖；无 token 时返回 401。
    # 已在 tests/test_edge.py::test_auth_no_token_returns_401
    # 覆盖（_make_client 重新 init + 任意 protected route）。
    # 此处不再重复加新测试，避免与现有鉴权回归测试重复。
    # （AGENTS.md 规约 1 条 happy path + 1 条 401；401 沿用现有回归，本测试
    #   专注 happy-path 完整契约：imageId / detections / bbox / 唯一性 / 微调。）
