import uuid
from datetime import datetime
from sqlalchemy import String, Integer, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class QuestionnaireSubmission(Base):
    __tablename__ = "questionnaire_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    study_hours: Mapped[str] = mapped_column(String(50), nullable=False)
    stress_level: Mapped[int] = mapped_column(Integer, nullable=False)
    sleep_quality: Mapped[str] = mapped_column(String(50), nullable=False)
    anxiety_level: Mapped[int] = mapped_column(Integer, nullable=False)
    open_text_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    student = relationship("User", back_populates="submissions")
