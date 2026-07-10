from app.models import DailyMeal
from app.routers.factory import make_crud_router
from app.schemas import DailyMealSchema

router = make_crud_router("/daily_meals", "daily_meals", DailyMeal, DailyMealSchema, "meal_")
