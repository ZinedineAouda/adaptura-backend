import uuid
import enum
from datetime import datetime
from sqlalchemy import String, Float, Boolean, DateTime, Enum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class RiskScore(Base):
    __tablename__ = "risk_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    composite_score: Mapped[float] = mapped_column(Float, nullable=False)  # 0 to 100%
    nlp_score: Mapped[float] = mapped_column(Float, nullable=False)        # 35% weight
    questionnaire_score: Mapped[float] = mapped_column(Float, nullable=False) # 40% weight
    behavior_score: Mapped[float] = mapped_column(Float, nullable=False)    # 25% weight
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), nullable=False)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    overridden_by_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    student = relationship("User", foreign_keys=[student_id], back_populates="risk_scores")
