from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = API_ROOT / "storage" / "trade_workbench.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=API_ROOT / ".env",
        env_prefix="TRADE_WORKBENCH_",
        extra="ignore",
    )

    environment: str = "development"
    database_url: str = f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}"
    tushare_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
