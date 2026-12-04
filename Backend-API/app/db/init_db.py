"""Create all tables idempotently. Safe to run multiple times."""
import logging
from sqlalchemy import text
from app.db.session import engine
from app.db.base import Base
import app.db.models  # noqa: F401 — ensure all models are registered

logger = logging.getLogger(__name__)


def create_database_if_not_exists():
    from app.core.config import get_settings
    settings = get_settings()
    import pymysql
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{settings.db_name}` "
                f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            logger.info("Database '%s' ensured.", settings.db_name)
    finally:
        conn.close()


def add_missing_columns():
    """Safe ALTER TABLE to add columns the old Node schema may lack."""
    with engine.connect() as conn:
        # Add is_active to users if missing (Node schema didn't have it)
        try:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1"
            ))
            conn.commit()
            logger.info("Added is_active column to users.")
        except Exception:
            pass  # already exists


def init_db():
    if engine.dialect.name == "mysql":
        create_database_if_not_exists()
    logger.info("Creating tables…")
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "mysql":
        add_missing_columns()
    logger.info("All tables ready.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
