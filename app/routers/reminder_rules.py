from app.models import ReminderRule
from app.routers.factory import make_crud_router
from app.schemas import ReminderRuleSchema

router = make_crud_router("/reminder_rules", "reminder_rules", ReminderRule, ReminderRuleSchema, "rule_")
