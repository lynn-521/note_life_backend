from app.models import Member
from app.routers.factory import make_crud_router
from app.schemas import MemberSchema

router = make_crud_router("/members", "members", Member, MemberSchema, "mem_")
