from app.models import InboundOrder
from app.routers.factory import make_crud_router
from app.schemas import InboundOrderSchema

router = make_crud_router("/inbound", "inbound", InboundOrder, InboundOrderSchema, "ino_")
