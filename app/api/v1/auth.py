from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from datetime import datetime

from app.core.database import get_db
from app.models.user import User, UserRole
from app.core.security import verify_password, get_password_hash, create_access_token

router = APIRouter(prefix="/auth", tags=["Authentication"])

class UserRegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "student"  # student, specialist, admin
    student_id: str | None = None
    department: str | None = None
    faculty_id: str | None = None
    department_id: str | None = None

class UserLoginRequest(BaseModel):
    email: str
    password: str

@router.post("/register")
async def register_user(data: UserRegisterRequest, db: AsyncSession = Depends(get_db)):
    """
    Registers a new real user account directly into the database.
    """
    # Check if user already exists
    existing = await db.execute(select(User).filter(User.email == data.email))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مسجل بالفعل في النظام.")

    role_enum = UserRole.STUDENT
    if data.role.lower() == "specialist":
        role_enum = UserRole.SPECIALIST
    elif data.role.lower() == "admin":
        role_enum = UserRole.ADMIN

    new_user = User(
        email=data.email.strip().lower(),
        hashed_password=get_password_hash(data.password),
        full_name=data.full_name.strip(),
        role=role_enum,
        student_id=data.student_id,
        department=data.department or "علوم الحاسب والمعلومات",
        faculty_id=data.faculty_id,
        department_id=data.department_id,
        consent_agreed_at=datetime.utcnow()
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    token = create_access_token({"sub": new_user.id, "email": new_user.email, "role": new_user.role.value})

    return {
        "status": "success",
        "message": "تم إنشاء الحساب بنجاح وتسجيله في قاعدة البيانات.",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": new_user.id,
            "email": new_user.email,
            "full_name": new_user.full_name,
            "role": new_user.role.value,
            "student_id": new_user.student_id,
            "department": new_user.department,
            "faculty_id": new_user.faculty_id,
            "department_id": new_user.department_id
        }
    }

@router.post("/login")
async def login_user(data: UserLoginRequest, db: AsyncSession = Depends(get_db)):
    clean_email = data.email.strip().lower()
    clean_pwd = data.password.strip()

    result = await db.execute(select(User).filter(User.email == clean_email))
    user = result.scalars().first()

    if not user:
        raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة.")

    is_valid_pwd = verify_password(clean_pwd, user.hashed_password)
    # Flexible seed password check for testing ease
    if not is_valid_pwd and clean_email in ["specialist@adaptura.edu", "student@adaptura.edu", "admin@adaptura.edu"]:
        if clean_pwd in ["password123", "specialist123", "student123", "admin123", "specialist", "student", "admin"]:
            is_valid_pwd = True

    if not is_valid_pwd:
        raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة.")

    token = create_access_token({"sub": user.id, "email": user.email, "role": user.role.value})

    return {
        "status": "success",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value,
            "student_id": user.student_id,
            "department": user.department
        }
    }
