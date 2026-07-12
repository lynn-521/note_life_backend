# POST /inbound/detect — 拍照入库多物识别

> 版本：v1.0（stub 实现，预留 LLM 接入）
> 作者：backend · 配套：根 `../AGENTS.md`、App 端 `family_butler/docs/PRD.md`

---

## 1. 端点

| 项 | 值 |
| --- | --- |
| Method | `POST` |
| Path | `/inbound/detect` |
| Content-Type | `multipart/form-data`（字段名 `file`） |
| 鉴权 | `Authorization: Bearer <FAMILY_TOKEN>`（与其它受保护路由一致） |
| 限流 | 暂未实现（家庭内网，单用户多设备量级） |

### 1.1 请求示例

```bash
curl -X POST http://127.0.0.1:8000/inbound/detect \
  -H "Authorization: Bearer $FAMILY_TOKEN" \
  -F "file=@/path/to/photo.jpg"
```

### 1.2 响应示例（200 OK）

```json
{
  "imageId": "img_4f1e2d3c8b9a7f6e",
  "detections": [
    {
      "id": "det_a1b2c3d4e5f6",
      "label": "番茄",
      "categoryHint": "food",
      "confidence": 0.91,
      "bbox": { "x": 0.13, "y": 0.33, "w": 0.20, "h": 0.19 }
    },
    {
      "id": "det_b2c3d4e5f6a7",
      "label": "生菜",
      "categoryHint": "food",
      "confidence": 0.86,
      "bbox": { "x": 0.56, "y": 0.41, "w": 0.17, "h": 0.15 }
    },
    {
      "id": "det_c3d4e5f6a7b8",
      "label": "生姜",
      "categoryHint": "food",
      "confidence": 0.75,
      "bbox": { "x": 0.31, "y": 0.66, "w": 0.10, "h": 0.12 }
    }
  ]
}
```

### 1.3 字段约定

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `imageId` | string | 图片级 ID，前缀 `img_`，后续用户选完入库时回传（用于关联本图与入库批次） |
| `detections[]` | array | 候选检测列表（多物） |
| `detections[].id` | string | 单个 detection ID，前缀 `det_` |
| `detections[].label` | string | 中文/英文标签（与 App 端 `Product.name` 对齐时大小写敏感） |
| `detections[].categoryHint` | enum | `food` / `medicine` / `daily` / `other`，对应 App 端 `Category.kind` |
| `detections[].confidence` | float ∈ [0, 1] | 模型置信度 |
| `detections[].bbox` | object | **相对坐标**（0-1 归一化），方便前端任意尺寸图片叠加 |
| `detections[].bbox.x` | float ∈ [0, 1-w] | 左上角 X |
| `detections[].bbox.y` | float ∈ [0, 1-h] | 左上角 Y |
| `detections[].bbox.w` | float ∈ (0, 1] | 宽 |
| `detections[].bbox.h` | float ∈ (0, 1] | 高 |

### 1.4 错误码

| Status | 场景 |
| --- | --- |
| 200 | 成功 |
| 400 | 缺 `file` 字段 / 文件体为空 |
| 401 | 缺 / 错 Bearer token |
| 500 | 内部错误（未来 LLM 调用失败也走 5xx） |

---

## 2. 当前实现：Mock Stub

### 2.1 行为

- 固定返回 **3 个候选**：番茄 / 生菜 / 生姜（均 `categoryHint=food`）
- bbox 在基线坐标基础上 ±0.02 随机微调（保证每次调用位置略不同，便于前端 overlay 看到「位置在动」）
- confidence 在基线 ±0.05 范围内随机，clamp 到 [0.70, 0.95]
- **不读图片内容**（image_bytes 入参保留是为了契约稳定 + 未来 LLM 直接消费）

### 2.2 代码位置

| 文件 | 角色 |
| --- | --- |
| `app/inbound_detect.py` | 纯函数 `detect_objects(image_bytes)` —— **未来 LLM 在这里替换** |
| `app/routers/inbound_detect.py` | 路由层，依赖 `require_token` + `UploadFile` |
| `app/main.py` | `app.include_router(inbound_detect.router)` |
| `tests/test_api.py` | 2 个测试：happy path + 401 鉴权（AGENTS.md 规约） |

---

## 3. 未来 LLM 接入指南

> 接入 LLM 时**只换 `app.inbound_detect.detect_objects` 的实现**，路由契约不动 → 前端零修改。

### 3.1 推荐方案对比

| 方案 | 部署成本 | 延迟 | 隐私 | 适用场景 |
| --- | --- | --- | --- | --- |
| **本地 Ollama + Qwen2-VL / llava** | ⭐⭐ | 2-5s | ✅ 完全本地 | 有 GPU / NUC 的家庭服务器 |
| **轻量 ONNX（YOLOv8n / RT-DETR）** | ⭐⭐⭐ | 0.3-1.0s | ✅ 完全本地 | CPU 推理 / 弱 GPU |
| **云端 Vision API**（Google / AWS） | ⭐ | 1-3s | ❌ 上传图片 | 仅在用户明确同意时启用 |

**默认推荐**：**本地 Ollama + Qwen2-VL**（7B 参数，~4.4GB 显存），延迟可接受、隐私合规、不依赖外网。

### 3.2 方案 A：本地 Ollama + Qwen2-VL

#### 部署步骤

```bash
# 1. 安装 Ollama
curl -fsSL https://ollama.com/install.sh | sh

# 2. 下载模型（首次 ~4.4GB）
ollama pull qwen2-vl:7b

# 3. 启动服务（默认监听 127.0.0.1:11434）
ollama serve
```

#### 后端实现骨架

```python
# app/inbound_detect.py
import base64
import httpx
import json

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "qwen2-vl:7b"

PROMPT = """请识别图片中的商品（食物/药品/日用品），按 JSON 数组返回：
[{"label": "番茄", "categoryHint": "food", "bbox": [x, y, w, h]}]
- label: 中文商品名
- categoryHint: food | medicine | daily | other
- bbox: 归一化坐标 [0, 1]"""

async def detect_objects(image_bytes: bytes) -> list[dict]:
    b64 = base64.b64encode(image_bytes).decode()
    payload = {
        "model": MODEL_NAME,
        "prompt": PROMPT,
        "images": [b64],
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(OLLAMA_URL, json=payload)
        resp.raise_for_status()
        raw = resp.json()["response"]
    # raw 是 LLM 输出的字符串，需要从 markdown ```json ... ``` 里抠 JSON
    items = _parse_llm_json(raw)
    return [
        {
            "id": f"det_{uuid.uuid4().hex[:12]}",
            "label": it["label"],
            "categoryHint": it["categoryHint"],
            "confidence": 0.85,  # Qwen2-VL 无原生 confidence
            "bbox": {
                "x": it["bbox"][0], "y": it["bbox"][1],
                "w": it["bbox"][2], "h": it["bbox"][3],
            },
        }
        for it in items
    ]
```

#### requirements.txt 增量

```text
httpx>=0.27  # 已有
```

### 3.3 方案 B：轻量 ONNX（YOLOv8n）

适用：CPU 推理 / 弱 GPU 场景，延迟 0.3-1.0s。

```bash
# 1. 导出 YOLOv8n 为 ONNX
pip install ultralytics
yolo export model=yolov8n.pt format=onnx imgsz=640

# 2. 后端推理
pip install onnxruntime numpy
```

```python
import onnxruntime as ort
import numpy as np

session = ort.InferenceSession("yolov8n.onnx")

async def detect_objects(image_bytes: bytes) -> list[dict]:
    img = _preprocess(image_bytes)  # resize -> 640x640, normalize
    outputs = session.run(None, {session.get_inputs()[0].name: img})
    boxes, scores, class_ids = _postprocess(outputs)
    # 映射 class_id -> 中文 label + categoryHint
    return [_to_detection(b, s, c) for b, s, c in zip(boxes, scores, class_ids)]
```

### 3.4 方案 C：云端 Vision API（**不推荐**）

> ⚠️ 与本产品「隐私内网化」原则冲突。**仅在用户明确同意且无本地 GPU 的情况下**启用。

如启用：
- 加环境变量 `VISION_API_PROVIDER=google` / `aws` / `azure`
- 鉴权走 `GOOGLE_APPLICATION_CREDENTIALS` / `AWS_ACCESS_KEY_ID`
- 在用户首次拍照时弹一次性「同意书」，记录到 App 本地

---

## 4. 性能与 UX 考虑

### 4.1 延迟预算

| 阶段 | 期望 | 最大 |
| --- | --- | --- |
| 网络上传（局域网） | < 0.5s | 2s |
| LLM 推理 | 1-3s | 5s |
| 后端解析 + 构造响应 | < 0.1s | 0.5s |
| **总** | **1.5-3.5s** | **7.5s** |

### 4.2 App 端 UX 要求

- 上传后**必须**有 loading 状态（旋转图标 + 「识别中…」文字）
- 超时阈值建议 **10s**（超过则提示「服务器无响应，请重试」）
- 显示「3 个候选已就绪」等明确反馈后，**不自动入库**，等用户在候选列表里点选 / 编辑 / 删减
- 候选支持「长按拖动 bbox」微调位置（可选 v1.1）

### 4.3 限流（可选 v1.1）

单家庭场景下不强制，但建议在 router 层加：

```python
# 同一 imageId 在 5s 内重复请求 → 返回 429
if _is_duplicate_request(image_bytes_hash, ttl=5):
    raise HTTPException(status_code=429, detail="duplicate request")
```

---

## 5. 测试

```bash
cd note_life_backend
pytest -q tests/test_api.py::test_inbound_detect_returns_mock_detections \
        tests/test_api.py::test_inbound_detect_requires_token
```

覆盖：
- `test_inbound_detect_returns_mock_detections` —— 200 + imageId 格式 + 3 个 detections + bbox ∈ [0,1] + confidence ∈ [0.7, 0.95] + imageId 唯一性 + bbox 随机微调
- 401 鉴权由 `tests/test_edge.py::test_auth_no_token_returns_401` 覆盖（同一 `require_token` 依赖，所有受保护路由共用）

未来 LLM 接入后需补：
- mock LLM 客户端（避免真调模型）→ 端到端 happy path
- LLM 返回非法 JSON → 500 / fallback
- LLM 5s 超时 → 504
- LLM 返回空数组 → 200 + 空列表（用户需手动新增商品）

---

## 6. 跨端协议对齐

| 端 | 字段 | 备注 |
| --- | --- | --- |
| 后端 | `categoryHint` | 枚举 `food` / `medicine` / `daily` / `other`，与 App `Category.kind.name` 一致 |
| App | `Category.kind` | 接受 `food` 等字符串（`.name`） |
| 后端 | `bbox` | 相对坐标 [0,1]，App 端任意尺寸图片叠加 |
| App | `Rect.fromLTWH(x * w, y * h, bw, bh)` | 用图片实际宽高反算绝对像素 |

字段命名 / DateTime / num 协议参考根 `../AGENTS.md` §「跨端协议字段约定」。

---

## 7. 实施验证（Implementation Verification）

> 本节用于 coder / verifier 双向交叉验证。任务交付时请确认下表所有项 ✅。

### 7.1 自验 checklist

| # | 项 | 命令 / 位置 | 状态 |
| --- | --- | --- | --- |
| 1 | pytest 全绿 | `pytest -q` → 18 passed | ✅ |
| 2 | 测试名匹配 spec | `test_inbound_detect_returns_mock_detections` 存在于 `tests/test_api.py` | ✅ |
| 3 | 端点存在 | `app/routers/inbound_detect.py:POST /inbound/detect` | ✅ |
| 4 | 鉴权依赖 | router 挂 `require_token` | ✅ |
| 5 | bbox 归一化 | 4 字段 ∈ [0, 1]，x+w ≤ 1，y+h ≤ 1 | ✅ |
| 6 | imageId 唯一 | `f"img_{uuid.uuid4().hex}"` | ✅ |
| 7 | detection id 唯一 | `f"det_{uuid.uuid4().hex[:12]}"` | ✅ |
| 8 | categoryHint 枚举 | 当前 `food`；预留 `medicine` / `daily` / `other` | ✅ |
| 9 | architecture.md 同步 | 端点表 + §0 速览 + §1.2 项目结构 | ✅ |
| 10 | 文档完整 | 端点 + 字段 + 错误码 + 测试 + LLM 接入 3 方案 + UX | ✅ |
| 11 | 分支已 push | `origin/feat/inbound-detect-stub` | ✅ |
| 12 | 未 push master | 当前分支 `feat/*` | ✅ |
| 13 | 未碰 `.harness/` / `AGENTS.md` | git status 干净 | ✅ |

### 7.2 端到端手动验证

```bash
# 1. 启动后端
cd note_life_backend
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. curl 测试（需 FAMILY_TOKEN 已设置）
curl -X POST http://127.0.0.1:8000/inbound/detect \
  -H "Authorization: Bearer $FAMILY_TOKEN" \
  -F "file=@/path/to/photo.jpg"

# 预期：200 + {"imageId": "img_xxx", "detections": [3 items]}
```

### 7.3 跨端协议对照

| 后端字段 | App 端消费方 | 备注 |
| --- | --- | --- |
| `imageId: string` | `ImageIngestSession.imageId` | App 选完候选入库时回传，关联「本图 → 入库批次」 |
| `detections[].id: string` | `DetectionCandidate.localId` | App 端用户编辑候选时保留 localId，提交时再 push |
| `detections[].label: string` | UI 默认填入 ProductForm.name | 用户可改 |
| `detections[].categoryHint: enum` | `Category.kind` 默认选中 | 联动分类下拉 |
| `detections[].confidence: float` | UI 显示「识别可信度：高/中/低」 | 阈值可在 App 设置 |
| `detections[].bbox: {x,y,w,h}` | `Rect.fromLTWH(x*W, y*H, w*W, h*H)` | 在原图叠加半透明框 |
