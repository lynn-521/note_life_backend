from app.models import Product
from app.routers.factory import make_crud_router
from app.schemas import ProductSchema

router = make_crud_router("/products", "products", Product, ProductSchema, "prd_")
