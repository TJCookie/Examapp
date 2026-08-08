"""全局配置模块。

所有配置项通过环境变量注入，开发环境提供合理的默认值。
生产环境必须通过环境变量覆盖 JWT_SECRET_KEY 和 DATABASE_URL。
"""

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── 应用 ──────────────────────────────
    APP_NAME: str = "examapp"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # ── 数据库 ────────────────────────────
    # 默认使用 SQLite（零配置、纯单机、开箱即用）
    # 切换 MySQL：设置环境变量或修改 .env
    #   DATABASE_URL=mysql+aiomysql://root:你的密码@localhost:3306/examapp
    #   DATABASE_URL_SYNC=mysql+pymysql://root:你的密码@localhost:3306/examapp
    DATABASE_URL: str = "sqlite+aiosqlite:///./examapp.db"
    # Alembic 迁移使用同步驱动
    DATABASE_URL_SYNC: str = "sqlite:///./examapp.db"

    # ── JWT 认证 ──────────────────────────
    JWT_SECRET_KEY: str = "dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 24

    # ── 文件上传 ──────────────────────────
    UPLOAD_DIR: str = str(Path(__file__).resolve().parent.parent / "uploads")
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: set[str] = {".docx", ".pdf", ".xlsx"}

    # ── 解析引擎 ──────────────────────────
    PARSE_BATCH_SIZE: int = 100  # 大批量题库分批写入的每批数量

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }


settings = Settings()
