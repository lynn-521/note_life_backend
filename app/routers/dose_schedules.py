from app.models import DoseSchedule
from app.routers.factory import make_crud_router
from app.schemas import DoseScheduleSchema

router = make_crud_router("/dose_schedules", "dose_schedules", DoseSchedule, DoseScheduleSchema, "sch_")
