"""Application configuration via pydantic-settings."""
import os
from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
import logging

logger = logging.getLogger(__name__)

_here = Path(__file__).resolve().parents[2]
_env_files = (_here.parent / "Backend" / ".env", _here / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_files,
        env_ignore_empty=True,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Server
    port: int = 8080
    environment: str = "development"

    # Database
    local_sqlite_path: str = ""
    db_host: str = "localhost"
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "finastra"
    db_port: int = 3306

    # JWT
    jwt_secret: str = "change_me_in_production_min_32_chars"
    jwt_expire_days: int = 3

    # External APIs
    news_api_key: str = ""
    finnhub_api_key: str = ""
    alpha_vantage_key: str = ""

    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    frontend_origin: str = "http://127.0.0.1:5180"

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Trading
    initial_capital: float = 1_000_000.00
    slippage_pct: float = 0.0005
    risk_free_rate: float = 0.0

    # Sentiment
    sentiment_window_days: int = 7
    sentiment_pos_threshold: float = 0.15
    sentiment_neg_threshold: float = -0.15
    finbert_model: str = "ProsusAI/finbert"

    # Recommender
    recommender_backend: str = "rule_based"

    # Scheduler
    scheduler_enabled: bool = True

    @property
    def database_url(self):
        from sqlalchemy.engine import URL
        if self.local_sqlite_path:
            return URL.create("sqlite", database=self.local_sqlite_path)
        return URL.create(
            "mysql+pymysql", username=self.db_user, password=self.db_password,
            host=self.db_host, port=self.db_port, database=self.db_name,
            query={"charset": "utf8mb4"},
        )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def warn_weak_secret(self):
        if self.environment.lower() == "production" and (
            len(self.jwt_secret) < 32 or self.jwt_secret == type(self).model_fields["jwt_secret"].default
        ):
            raise ValueError("Production requires a unique JWT_SECRET of at least 32 characters")
        if len(self.jwt_secret) < 32:
            logger.warning(
                "JWT_SECRET is shorter than 32 characters. "
                "Use a longer secret in production."
            )


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.warn_weak_secret()
    return s
