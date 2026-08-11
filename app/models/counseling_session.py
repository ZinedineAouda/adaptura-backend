import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class CounselingSession(Base):
    __tablename__ = "counseling_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    specialist_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    session_date: Mapped[str] = mapped_column(String(20), nullable=False)
    session_time: Mapped[str] = mapped_column(String(20), nullable=False)
    session_type: Mapped[str] = mapped_column(String(100), nullable=False, default="جلسة إرشاد أكاديمي")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")  # scheduled, completed, cancelled
    meeting_link: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    student = relationship("User", foreign_keys=[student_id])
    specialist = relationship("User", foreign_keys=[specialist_id])
