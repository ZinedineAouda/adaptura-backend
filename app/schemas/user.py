from pydantic import BaseModel, EmailStr
from datetime import datetime
from app.models.user import UserRole

class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str
    student_id: str | None = None
    department: str | None = None
    role: UserRole = UserRole.STUDENT

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    name: str

class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: UserRole
    student_id: str | None = None
    department: str | None = None
    consent_agreed_at: datetime | None = None

    class Config:
        from_attributes = True
