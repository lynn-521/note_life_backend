from app.models import Category
from app.routers.factory import make_crud_router
from app.schemas import CategorySchema

router = make_crud_router("/categories", "categories", Category, CategorySchema, "cat_")
