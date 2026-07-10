from app.models import StockBatch
from app.routers.factory import make_crud_router
from app.schemas import StockBatchSchema

router = make_crud_router("/stock_batches", "stock_batches", StockBatch, StockBatchSchema, "bat_")
