import asyncio
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import settings
from app.core.security import get_password_hash
from app.models import Base, User, UserRole, Faculty, Department

async def init_and_seed_db():
    print("[+] Initializing database schema...")
    engine = create_async_engine(settings.DATABASE_URL, echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    print("[+] Database tables created successfully!")

    AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with AsyncSessionLocal() as session:
        print("[+] Seeding default faculties and departments...")
        
        fac1 = Faculty(id="fac-cs-101", name_ar="كلية علوم الحاسب والمعلومات", name_en="College of Computer Science", code="CCIS")
        fac2 = Faculty(id="fac-eng-102", name_ar="كلية الهندسة", name_en="College of Engineering", code="ENG")
        fac3 = Faculty(id="fac-med-103", name_ar="كلية الطب والصيدلة", name_en="College of Medicine", code="MED")

        session.add_all([fac1, fac2, fac3])
        await session.flush()

        dept1 = Department(id="dep-cs-1", faculty_id=fac1.id, name_ar="علوم الحاسب", name_en="Computer Science")
        dept2 = Department(id="dep-ai-2", faculty_id=fac1.id, name_ar="الذكاء الاصطناعي", name_en="Artificial Intelligence")
        dept3 = Department(id="dep-se-3", faculty_id=fac1.id, name_ar="هندسة البرمجيات", name_en="Software Engineering")

        dept4 = Department(id="dep-ce-4", faculty_id=fac2.id, name_ar="الهندسة المدنية", name_en="Civil Engineering")
        dept5 = Department(id="dep-ee-5", faculty_id=fac2.id, name_ar="الهندسة الكهربائية", name_en="Electrical Engineering")

        dept6 = Department(id="dep-md-6", faculty_id=fac3.id, name_ar="الطب البشري", name_en="General Medicine")
        dept7 = Department(id="dep-ph-7", faculty_id=fac3.id, name_ar="الصيدلة الكلينيكية", name_en="Pharmacy")

        session.add_all([dept1, dept2, dept3, dept4, dept5, dept6, dept7])

        print("[+] Seeding demo accounts (zeroed — no fake metrics)...")

        # Demo accounts
        admin_user = User(
            id="usr-admin-101",
            email="admin@adaptura.edu",
            hashed_password=get_password_hash("admin123"),
            full_name="مسؤول النظام",
            role=UserRole.ADMIN,
            department="إدارة الجامعة",
            consent_agreed_at=datetime.utcnow()
        )

        specialist_user = User(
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

        student_user = User(
            id="usr-stud-301",
            email="student@adaptura.edu",
            hashed_password=get_password_hash("student123"),
            full_name="طالب تجريبي",
            role=UserRole.STUDENT,
            student_id="00000001",
            department="علوم الحاسب",
            faculty_id=fac1.id,
            department_id=dept1.id,
            consent_agreed_at=datetime.utcnow()
        )

        session.add_all([admin_user, specialist_user, student_user])
        await session.commit()

        print("[+] Demo accounts created (zeroed):")
        print("    Admin:      admin@adaptura.edu / admin123")
        print("    Specialist: specialist@adaptura.edu / specialist123")
        print("    Student:    student@adaptura.edu / student123")
        print("")
        print("[+] No fake questionnaires, risk scores, or audit logs seeded.")
        print("[SUCCESS] Database initialized — all accounts start from zero!")

if __name__ == "__main__":
    asyncio.run(init_and_seed_db())
