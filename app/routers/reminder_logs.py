from app.models import ReminderLog
from app.routers.factory import make_crud_router
from app.schemas import ReminderLogSchema

router = make_crud_router("/reminder_logs", "reminder_logs", ReminderLog, ReminderLogSchema, "rlog_")
