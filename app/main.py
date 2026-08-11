import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from datetime import datetime
from sqlalchemy.future import select
from app.core.config import settings
from app.core.database import engine, Base, AsyncSessionLocal
from app.core.security import get_password_hash
from app.models import User, UserRole, Faculty, Department
from app.api.v1 import auth, student, specialist, admin, faculties, assignment, sessions

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB tables on startup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Auto-seed demo accounts if empty
    async with AsyncSessionLocal() as session:
        check = await session.execute(select(User))
        if not check.scalars().first():
            fac1 = Faculty(id="fac-cs-101", name_ar="كلية علوم الحاسب والمعلومات", name_en="College of Computer Science", code="CCIS")
            dept1 = Department(id="dep-cs-1", faculty_id=fac1.id, name_ar="علوم الحاسب", name_en="Computer Science")
            session.add_all([fac1, dept1])
            await session.flush()

            admin_user = User(
                id="usr-admin-101",
                email="admin@adaptura.edu",
                hashed_password=get_password_hash("admin123"),
                full_name="مسؤول النظام",
                role=UserRole.ADMIN,
                department="إدارة الجامعة",
                consent_agreed_at=datetime.utcnow()
            )
            spec_user = User(
                id="usr-spec-201",
                email="specialist@adaptura.edu",
                hashed_password=get_password_hash("specialist123"),
                full_name="مرشد أكاديمي",
                role=UserRole.SPECIALIST,
                department="علوم الحاسب والمعلومات",
                faculty_id=fac1.id,
                department_id=dept1.id,
                consent_agreed_at=datetime.utcnow()
            )
            stud_user = User(
                id="usr-stud-301",
                email="student@adaptura.edu",
                hashed_password=get_password_hash("student123"),
                full_name="طالب تجريبي",
                role=UserRole.STUDENT,
                student_id="00000001",
                department="علوم الحاسب",
                faculty_id=fac1.id,
                department_id=dept1.id,
                assigned_specialist_id=spec_user.id,
                consent_agreed_at=datetime.utcnow()
            )
            session.add_all([admin_user, spec_user, stud_user])
            await session.commit()
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

# CORS middleware to allow Next.js frontend calls from any local origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API v1 Routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(student.router, prefix=settings.API_V1_STR)
app.include_router(specialist.router, prefix=settings.API_V1_STR)
app.include_router(admin.router, prefix=settings.API_V1_STR)
app.include_router(faculties.router, prefix=settings.API_V1_STR)
app.include_router(assignment.router, prefix=settings.API_V1_STR)
app.include_router(sessions.router, prefix=settings.API_V1_STR)

@app.get("/")
async def root():
    return {
        "message": "Adaptura Backend API is running successfully! 🚀",
        "docs_url": "/docs",
        "version": settings.VERSION
    }

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
