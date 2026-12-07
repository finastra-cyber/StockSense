"""
Health check
GET /api/health
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db.session import get_db
from app.services.sentiment import is_available as finbert_available
from app.core.cache import quotes_cache

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: Session = Depends(get_db)):
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass
    return {
        "status":          "ok" if db_ok else "degraded",
        "db":              "connected" if db_ok else "error",
        "cache_size":      len(quotes_cache),
        "finbert_loaded":  finbert_available(),
        "version":         "1.0.0",
    }
