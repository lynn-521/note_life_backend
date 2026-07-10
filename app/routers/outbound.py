from app.models import OutboundOrder
from app.routers.factory import make_crud_router
from app.schemas import OutboundOrderSchema

router = make_crud_router("/outbound", "outbound", OutboundOrder, OutboundOrderSchema, "out_")
