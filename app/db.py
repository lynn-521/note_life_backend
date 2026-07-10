"""数据库层：同步 SQLAlchemy + SQLite 单文件。

- 使用同步引擎（`connect_args={"check_same_thread": False}`），兼容 FastAPI 线程池。
- 所有数据存于单文件 SQLite，家庭量级足够，零外部依赖。
- `init_db()` 在应用启动时调用：确保目录存在、建表、首次种子。
"""

import json
import os
from typing import Any

from sqlalchemy import Column, DateTime, Integer, String, Text, Float, Boolean, TypeDecorator
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.engine import Engine
from sqlalchemy import create_engine

from app.config import settings


# ---------------------------------------------------------------------------
# 自定义 JSON 列：以文本存储 list / dict，读写自动序列化（用于 times/tags/config 等）。
# ---------------------------------------------------------------------------


class JSONText(TypeDecorator):
    """将 Python 对象（list/dict）以 JSON 文本存于 SQLite，读取时还原。"""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return json.dumps(value, ensure_ascii=False)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return json.loads(value)


# ---------------------------------------------------------------------------
# 声明式基类与引擎
# ---------------------------------------------------------------------------

Base = declarative_base()


def _make_url(db_path: str) -> str:
    """构造 sqlite URL，兼容相对/绝对路径。"""
    return f"sqlite:///{db_path}"


def create_engine_safe() -> Engine:
    """创建同步引擎（单独函数便于测试替换）。"""
    return create_engine(
        _make_url(settings.db_path),
        connect_args={"check_same_thread": False},
        future=True,
    )


engine: Engine = create_engine_safe()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db():
    """FastAPI 依赖：提供请求级数据库会话。"""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """建表 + 首次种子（幂等）。"""
    # 确保数据库父目录存在（本地运行 / 测试场景）。
    parent = os.path.dirname(settings.db_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    # 导入所有模型，确保元数据注册完整。
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # 首次启动（无任何成员）时写入种子数据。
    from app.seed import seed_if_empty

    session = SessionLocal()
    try:
        seed_if_empty(session)
    finally:
        session.close()
