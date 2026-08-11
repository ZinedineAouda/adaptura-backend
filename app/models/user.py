import uuid
import enum
from datetime import datetime
from sqlalchemy import String, DateTime, Enum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class UserRole(str, enum.Enum):
    STUDENT = "student"
    SPECIALIST = "specialist"
    ADMIN = "admin"

class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.STUDENT, nullable=False)
    student_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    faculty_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("faculties.id"), nullable=True)
    department_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("departments.id"), nullable=True)
    assigned_specialist_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    consent_agreed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    submissions = relationship("QuestionnaireSubmission", back_populates="student", cascade="all, delete-orphan")
    risk_scores = relationship("RiskScore", foreign_keys="[RiskScore.student_id]", back_populates="student")
    study_plans = relationship("StudyPlan", back_populates="student", cascade="all, delete-orphan")

    faculty = relationship("Faculty", back_populates="users")
    department_rel = relationship("Department", back_populates="users")
    assigned_specialist = relationship("User", remote_side=[id], foreign_keys=[assigned_specialist_id], backref="assigned_students")
