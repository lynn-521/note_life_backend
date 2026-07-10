from app.models import TravelPlan
from app.routers.factory import make_crud_router
from app.schemas import TravelPlanSchema

router = make_crud_router("/travel_plans", "travel_plans", TravelPlan, TravelPlanSchema, "trv_")
