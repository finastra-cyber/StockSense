from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint, func
from app.db.base import Base


class LearnProgress(Base):
    __tablename__ = "learn_progress"
    __table_args__ = (UniqueConstraint("user_id", "lesson_slug", name="uq_learn"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_slug = Column(String(64), nullable=False)
    completed_at = Column(DateTime, server_default=func.now())
