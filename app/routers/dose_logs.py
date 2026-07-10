from app.models import DoseLog
from app.routers.factory import make_crud_router
from app.schemas import DoseLogSchema

router = make_crud_router("/dose_logs", "dose_logs", DoseLog, DoseLogSchema, "log_")
