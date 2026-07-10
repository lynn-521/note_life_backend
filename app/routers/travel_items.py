from app.models import TravelItem
from app.routers.factory import make_crud_router
from app.schemas import TravelItemSchema

router = make_crud_router("/travel_items", "travel_items", TravelItem, TravelItemSchema, "item_")
