"""拍照入库多物识别 stub。

**当前为 mock 实现**：固定返回 3 个候选（番茄 / 生菜 / 生姜），
bbox 与 confidence 在基线基础上加随机微调，便于前端 overlay 看到「位置在变」。

**未来 LLM 接入指南**（只换 `detect_objects` 实现，不动路由契约）：

1. **本地 Ollama + Qwen2-VL / llava**（推荐：家庭内网、零云依赖、隐私内网化）
   - 部署：`ollama pull qwen2-vl:7b` 或 `ollama pull llava:13b`
   - 调用：`POST http://127.0.0.1:11434/api/generate`，body `{model, prompt, images:[base64], stream:false}`
   - 解析 LLM 输出的 JSON 列表，映射为本函数返回的 dict 格式
   - 延迟预估：2-5s（7B 模型在 RTX 3060 级别 GPU）

2. **云端 Vision API**（Google Cloud Vision / AWS Rekognition）
   - 适合「无 GPU 家庭服务器」场景
   - 鉴权走 GOOGLE_APPLICATION_CREDENTIALS 环境变量
   - 注意：会向云端发送图片，**与隐私内网化原则冲突**，仅在用户明确同意时启用

3. **轻量 ONNX 模型**（YOLOv8n / RT-DETR）
   - 适合「家庭服务器 GPU 弱 / CPU 推理」场景
   - 模型导出 `model.onnx`，`onnxruntime` 推理
   - 延迟预估：0.3-1.0s（CPU 推理 YOLOv8n）

**实现要求**：
- 函数签名 `async def detect_objects(image_bytes: bytes) -> list[dict]` 保持稳定
- bbox 必须是**相对坐标 [0, 1]**（前端任意尺寸图片叠加用）
- categoryHint 取值与 App 端 `Category.kind` 枚举保持一致（food / medicine / daily / other）
- confidence ∈ [0, 1]

**注意**：本文件不依赖任何 AI/ML 库，避免污染 requirements.txt。
真实接入时单独建 `app/inbound_detect_llm.py`，按需 `pip install ollama` / `onnxruntime` 等。
"""

import random
import uuid
from typing import Any, Dict, List


# 固定 mock 候选池（演示用：3 个常见蔬菜，categoryHint=food）
_MOCK_POOL: List[Dict[str, Any]] = [
    {
        "label": "番茄",
        "categoryHint": "food",
        "baseline_bbox": (0.12, 0.34, 0.21, 0.18),  # (x, y, w, h) 归一化
        "baseline_confidence": 0.92,
    },
    {
        "label": "生菜",
        "categoryHint": "food",
        "baseline_bbox": (0.55, 0.40, 0.18, 0.16),
        "baseline_confidence": 0.87,
    },
    {
        "label": "生姜",
        "categoryHint": "food",
        "baseline_bbox": (0.30, 0.65, 0.10, 0.12),
        "baseline_confidence": 0.74,
    },
]

# 随机微调幅度：bbox 偏移 ±0.02，confidence 偏移 ±0.05
_BBOX_JITTER = 0.02
_CONF_JITTER = 0.05
_CONF_MIN = 0.70
_CONF_MAX = 0.95


def _clamp_bbox(x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
    """bbox 归一化坐标 clamp 到 [0, 1]，并保证 w/h > 0。"""
    x = max(0.0, min(1.0 - w, x))
    y = max(0.0, min(1.0 - h, y))
    return x, y, w, h


def _clamp_confidence(c: float) -> float:
    """confidence clamp 到 [_CONF_MIN, _CONF_MAX] 之间。"""
    return max(_CONF_MIN, min(_CONF_MAX, c))


async def detect_objects(image_bytes: bytes) -> List[Dict[str, Any]]:
    """对上传图片做多物识别。

    Args:
        image_bytes: 图片二进制内容（multipart/form-data 中的 file 字段）。

    Returns:
        检测到的候选列表，每项包含 `id` / `label` / `categoryHint` / `confidence` / `bbox`。
        当前为 mock 实现：固定 3 个候选，bbox 与 confidence 随机微调。

    未来 LLM 接入时，把下面 for 循环体替换为真实模型推理即可，
    路由层与 schema 完全不动。
    """
    # 即使当前未真正使用 image_bytes，保留入参以确保接口契约稳定。
    _ = image_bytes  # noqa: F841

    detections: List[Dict[str, Any]] = []
    for mock in _MOCK_POOL:
        bx, by, bw, bh = mock["baseline_bbox"]
        # bbox 微调
        x = bx + random.uniform(-_BBOX_JITTER, _BBOX_JITTER)
        y = by + random.uniform(-_BBOX_JITTER, _BBOX_JITTER)
        x, y, w, h = _clamp_bbox(x, y, bw, bh)
        # confidence 微调
        conf = mock["baseline_confidence"] + random.uniform(-_CONF_JITTER, _CONF_JITTER)
        conf = round(_clamp_confidence(conf), 2)

        detections.append(
            {
                "id": f"det_{uuid.uuid4().hex[:12]}",
                "label": mock["label"],
                "categoryHint": mock["categoryHint"],
                "confidence": conf,
                "bbox": {
                    "x": round(x, 3),
                    "y": round(y, 3),
                    "w": round(w, 3),
                    "h": round(h, 3),
                },
            }
        )
    return detections


def new_image_id() -> str:
    """生成图片级 ID（与 detection id 区分）。"""
    return f"img_{uuid.uuid4().hex}"
