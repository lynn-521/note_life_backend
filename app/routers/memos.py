from app.models import Memo
from app.routers.factory import make_crud_router
from app.schemas import MemoSchema

router = make_crud_router("/memos", "memos", Memo, MemoSchema, "memo_")
