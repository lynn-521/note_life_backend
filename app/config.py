"""应用配置。

以环境变量为主，零额外依赖（不引入 pydantic-settings，保持 requirements 精简）。
- FAMILY_TOKEN：家庭共享密钥（Bearer），为空则关闭鉴权（仅用于本地调试）。
- CORS_ORIGINS：逗号分隔的来源列表，默认 "*"（家庭内网多端）。
- DB_PATH：SQLite 文件路径，默认 "app/data/app.db"。
- PORT：服务端口，默认 8000。
"""

import os
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class Settings:
    """运行时配置（不可变）。"""

    family_token: str = ""
    cors_origins: List[str] = field(default_factory=lambda: ["*"])
    db_path: str = "app/data/app.db"
    port: int = 8000

    @staticmethod
    def load() -> "Settings":
        """从环境变量加载配置。"""
        token = os.environ.get("FAMILY_TOKEN", "")
        origins_raw = os.environ.get("CORS_ORIGINS", "*")
        if origins_raw.strip() == "*":
            cors = ["*"]
        else:
            cors = [o.strip() for o in origins_raw.split(",") if o.strip()]
        db_path = os.environ.get("DB_PATH", "app/data/app.db")
        try:
            port = int(os.environ.get("PORT", "8000"))
        except ValueError:
            port = 8000
        return Settings(family_token=token, cors_origins=cors, db_path=db_path, port=port)


# 进程级单例，供各模块直接引用。
settings = Settings.load()
