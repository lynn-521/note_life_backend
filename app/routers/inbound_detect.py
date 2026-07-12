"""POST /inbound/detect 路由 —— 拍照入库多物识别端点。

- 接收 multipart/form-data（file=<image bytes>）
- 调用 `app.inbound_detect.detect_objects`（当前为 stub）
- 返回 imageId + detections 列表，bbox 相对坐标 [0,1]

鉴权：依赖 `require_token`（与其它受保护路由一致）。
未来 LLM 接入：只换 `app.inbound_detect.detect_objects` 实现，路由契约不动。
"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.auth import require_token
from app.inbound_detect import detect_objects, new_image_id

router = APIRouter(
    prefix="/inbound",
    tags=["inbound"],
    # 当前 router 内所有端点都需鉴权
    dependencies=[Depends(require_token)],
)


@router.post(
    "/detect",
    status_code=status.HTTP_200_OK,
    summary="拍照入库多物识别（当前为 mock）",
)
async def detect_inbound(file: UploadFile = File(...)) -> dict:
    """接收图片，返回候选检测列表。

    Request: multipart/form-data，字段名 `file`，二进制图片。
    Response: 200 + `{"imageId": ..., "detections": [...]}`。
    """
    if file is None:
        raise HTTPException(status_code=400, detail="missing file field")

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="empty file body")

    # 当前 stub 不读图片内容；保留入参是为了契约稳定 + 未来 LLM 直接消费。
    detections = await detect_objects(image_bytes)

    return {
        "imageId": new_image_id(),
        "detections": detections,
    }
