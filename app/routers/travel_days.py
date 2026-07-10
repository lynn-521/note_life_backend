from app.models import TravelDay
from app.routers.factory import make_crud_router
from app.schemas import TravelDaySchema

router = make_crud_router("/travel_days", "travel_days", TravelDay, TravelDaySchema, "day_")
