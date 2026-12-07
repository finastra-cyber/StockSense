"""
Learn Hub progress router
GET  /api/learn/progress
POST /api/learn/progress
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.db.session import get_db
from app.db.models.user import User
from app.db.models.learn import LearnProgress
from app.routers.deps import get_current_user

router = APIRouter(prefix="/learn", tags=["learn"])


@router.get("/progress")
async def get_progress(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(LearnProgress).filter_by(user_id=current_user.id).all()
    return [{"lesson_slug": r.lesson_slug, "completed_at": r.completed_at} for r in rows]


@router.post("/progress")
async def mark_lesson(
    body: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    slug = (body.get("lesson_slug") or "").strip()
    if not slug:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="lesson_slug is required")
    existing = db.query(LearnProgress).filter_by(user_id=current_user.id, lesson_slug=slug).first()
    if not existing:
        db.add(LearnProgress(user_id=current_user.id, lesson_slug=slug,
                             completed_at=datetime.now(timezone.utc)))
        db.commit()
    return {"lesson_slug": slug, "success": True}
