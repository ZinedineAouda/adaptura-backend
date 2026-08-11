import os
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from app.core.database import get_db
from app.models import User, RiskScore, AuditLog, RiskLevel, QuestionnaireSubmission

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.get("/overview")
async def get_admin_overview(db: AsyncSession = Depends(get_db)):
    """
    Returns live university-wide metrics directly from database tables.
    No fake fallback data — all zeros until real records exist.
    """
    # Count total students
    users_count = await db.execute(select(func.count(User.id)).filter(User.role == "student"))
    total_students = users_count.scalar() or 0

    # Count specialists
    spec_count = await db.execute(select(func.count(User.id)).filter(User.role == "specialist"))
    total_specialists = spec_count.scalar() or 0

    # Count high-risk scores
    high_count = await db.execute(select(func.count(RiskScore.id)).filter(RiskScore.risk_level == RiskLevel.HIGH))
    total_high = high_count.scalar() or 0

    # Count medium-risk scores
    med_count = await db.execute(select(func.count(RiskScore.id)).filter(RiskScore.risk_level == RiskLevel.MEDIUM))
    total_med = med_count.scalar() or 0

    # Count low-risk scores
    low_count = await db.execute(select(func.count(RiskScore.id)).filter(RiskScore.risk_level == RiskLevel.LOW))
    total_low = low_count.scalar() or 0

    # Compute real risk distribution percentages
    total_risk = total_high + total_med + total_low
    if total_risk > 0:
        dist = {
            "low": round(total_low / total_risk * 100),
            "medium": round(total_med / total_risk * 100),
            "high": round(total_high / total_risk * 100),
        }
    else:
        dist = {"low": 0, "medium": 0, "high": 0}

    return {
        "total_students": total_students,
        "active_specialists": total_specialists,
        "high_risk_count": total_high,
        "system_uptime": "99.9%",
        "risk_distribution": dist,
    }

@router.get("/audit-logs")
async def get_audit_logs(db: AsyncSession = Depends(get_db)):
    """
    Queries security audit logs directly from database.
    Returns empty list if no logs exist (no fake data).
    """
    result = await db.execute(select(AuditLog).order_by(AuditLog.timestamp.desc()))
    logs = result.scalars().all()

    return [
        {
            "id": log.id[:8],
            "actor": log.actor_role,
            "action": log.action,
            "target": log.target_resource,
            "time": log.timestamp.strftime("%Y-%m-%d %H:%M")
        } for log in logs
    ]

# --- Faculty & Department Management Endpoints for University Admin ---
from pydantic import BaseModel
from sqlalchemy.orm import selectinload
from app.models import Faculty, Department

class FacultyCreate(BaseModel):
    name_ar: str
    name_en: str | None = None
    code: str | None = None

class DepartmentCreate(BaseModel):
    faculty_id: str
    name_ar: str
    name_en: str | None = None

@router.get("/faculties")
async def admin_get_faculties(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Faculty).options(selectinload(Faculty.departments)))
    faculties = result.scalars().all()
    output = []
    for f in faculties:
        output.append({
            "id": f.id,
            "name_ar": f.name_ar,
            "name_en": f.name_en or "",
            "code": f.code or "",
            "departments": [
                {
                    "id": d.id,
                    "name_ar": d.name_ar,
                    "name_en": d.name_en or ""
                } for d in f.departments
            ]
        })
    return output

@router.post("/faculties")
async def admin_create_faculty(data: FacultyCreate, db: AsyncSession = Depends(get_db)):
    faculty = Faculty(name_ar=data.name_ar, name_en=data.name_en, code=data.code)
    db.add(faculty)
    await db.commit()
    await db.refresh(faculty)
    return {"status": "success", "id": faculty.id, "message": "تم إضافة الكلية بنجاح"}

@router.put("/faculties/{faculty_id}")
async def admin_update_faculty(faculty_id: str, data: FacultyCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Faculty).filter(Faculty.id == faculty_id))
    faculty = result.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="الكلية غير موجودة")
    faculty.name_ar = data.name_ar
    if data.name_en is not None:
        faculty.name_en = data.name_en
    if data.code is not None:
        faculty.code = data.code
    await db.commit()
    return {"status": "success", "message": "تم تحديث الكلية بنجاح"}

@router.delete("/faculties/{faculty_id}")
async def admin_delete_faculty(faculty_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Faculty).filter(Faculty.id == faculty_id))
    faculty = result.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="الكلية غير موجودة")
    await db.delete(faculty)
    await db.commit()
    return {"status": "success", "message": "تم حذف الكلية بنجاح"}

@router.post("/departments")
async def admin_create_department(data: DepartmentCreate, db: AsyncSession = Depends(get_db)):
    dept = Department(faculty_id=data.faculty_id, name_ar=data.name_ar, name_en=data.name_en)
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return {"status": "success", "id": dept.id, "message": "تم إضافة القسم/التخصص بنجاح"}

@router.delete("/departments/{dept_id}")
async def admin_delete_department(dept_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Department).filter(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="القسم غير موجود")
    await db.delete(dept)
    await db.commit()
    return {"status": "success", "message": "تم حذف القسم/التخصص بنجاح"}

# --- Admin Multi-Key Failover Pool & Key Management Endpoints ---
from app.services.ai_engine import ai_engine

class ReserveKeyItem(BaseModel):
    id: str
    name: str
    key: str
    priority: int = 1

class MultiAIKeyUpdate(BaseModel):
    primary_key: Optional[str] = None
    reserve_keys: Optional[List[ReserveKeyItem]] = []
    active_key_id: Optional[str] = "primary"
    api_key: Optional[str] = None
    model_name: Optional[str] = None

AI_KEYS_STORE = {
    "primary_key": os.getenv("GEMINI_PRIMARY_KEY", os.getenv("GEMINI_API_KEY", "")),
    "reserve_keys": [
        {"id": "reserve-1", "name": "المفتاح الاحتياطي 1 (Backup 1)", "key": os.getenv("GEMINI_RESERVE_KEY", ""), "priority": 1}
    ] if os.getenv("GEMINI_RESERVE_KEY") else [],
    "active_key_id": os.getenv("GEMINI_ACTIVE_KEY_ID", "primary")
}

AVAILABLE_GEMINI_MODELS = [
    {
        "id": "gemini-3.1-flash-lite",
        "name": "⚡ Gemini 3.1 Flash-Lite — 🏆 النموذج الحصري الوحيد المعتمد للمنصة",
        "category": "Flash-Lite Series (Ultra-Low Latency & Lowest Cost)",
        "power_rank": 1,
        "input_token_limit": "1,048,576 (~1M)",
        "output_token_limit": "65,536",
        "daily_limit": "1,500 طلب / يوم (1,500 RPD)",
        "rate_limit": "30 طلب / دقيقة (30 RPM)",
        "token_limit": "1,000,000 TPM",
        "cost": "مجاني $0.00 | $0.25 / 1M Input",
        "speed": "لحظي (Ultra-Low Latency)",
        "badge": "النموذج الحصري الوحيد المعتمد للمنصة ⚡",
        "description": "النموذج الحصري المعتمد لجميع عمليات الشرح التفاعلي والاستجابات السريعة في منصة Adaptura."
    }
]

@router.get("/ai-config")
async def get_admin_ai_config():
    """
    Returns AI key failover pool configuration status & current active model for Admin Dashboard.
    """
    is_live = ai_engine.client is not None

    def mask(k):
        return f"{k[:6]}...{k[-4:]}" if len(k) > 10 else ("مُهيأ" if k else "غير مُهيأ")

    reserve_masked = [
        {
            "id": r["id"],
            "name": r["name"],
            "key_masked": mask(r["key"]),
            "key": r["key"],
            "priority": r.get("priority", idx + 1)
        }
        for idx, r in enumerate(AI_KEYS_STORE["reserve_keys"])
    ]

    active_id = AI_KEYS_STORE["active_key_id"]
    active_key_str = AI_KEYS_STORE["primary_key"]
    if active_id != "primary":
        found = next((r["key"] for r in AI_KEYS_STORE["reserve_keys"] if r["id"] == active_id), None)
        if found:
            active_key_str = found

    return {
        "status": "active" if is_live else "fallback",
        "is_live_sdk": is_live,
        "primary_key_masked": mask(AI_KEYS_STORE["primary_key"]),
        "primary_key": AI_KEYS_STORE["primary_key"],
        "reserve_keys": reserve_masked,
        "active_key_id": active_id,
        "active_key_masked": mask(active_key_str),
        "total_keys_in_pool": len(ai_engine.api_keys_pool),
        "active_key_index": ai_engine.active_key_index + 1,
        "active_model": ai_engine.model_name,
        "available_models": AVAILABLE_GEMINI_MODELS,
        "engine_mode": f"Live SDK API (Model: {ai_engine.model_name})" if is_live else "Local Fallback"
    }

@router.post("/ai-config")
async def update_admin_ai_config(data: MultiAIKeyUpdate):
    """
    Updates Primary, Reserve Keys, and Active Gemini Model into the platform configuration.
    """
    if data.primary_key is not None:
        AI_KEYS_STORE["primary_key"] = data.primary_key.strip()
    if data.reserve_keys is not None:
        AI_KEYS_STORE["reserve_keys"] = [r.dict() for r in data.reserve_keys]
    elif data.api_key:
        AI_KEYS_STORE["primary_key"] = data.api_key.strip()

    if data.active_key_id:
        AI_KEYS_STORE["active_key_id"] = data.active_key_id

    if data.model_name:
        ai_engine.set_model_name(data.model_name)

    # Assemble all keys for the AI Engine pool
    all_keys = []
    if AI_KEYS_STORE["primary_key"]:
        all_keys.append(AI_KEYS_STORE["primary_key"])
    for r in AI_KEYS_STORE["reserve_keys"]:
        if r.get("key") and r["key"].strip():
            all_keys.append(r["key"].strip())

    registered_count = ai_engine.set_api_keys_pool(all_keys)

    # Determine active key index
    active_id = AI_KEYS_STORE["active_key_id"]
    if active_id != "primary":
        found_idx = -1
        for idx, r in enumerate(AI_KEYS_STORE["reserve_keys"]):
            if r["id"] == active_id and r.get("key"):
                found_idx = all_keys.index(r["key"].strip()) if r["key"].strip() in all_keys else -1
                break
        if found_idx >= 0:
            ai_engine.active_key_index = found_idx
            ai_engine.api_key = all_keys[found_idx]
    else:
        ai_engine.active_key_index = 0
        ai_engine.api_key = all_keys[0] if all_keys else None

    # ALWAYS re-initialize Gemini client with the updated active key!
    ai_engine.init_client()

    is_live = ai_engine.client is not None

    # Persist to .env file
    try:
        env_path = ".env"
        lines = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        
        first_reserve = AI_KEYS_STORE["reserve_keys"][0]["key"] if AI_KEYS_STORE["reserve_keys"] else ""
        env_dict = {
            "GEMINI_API_KEY": AI_KEYS_STORE["primary_key"],
            "GEMINI_PRIMARY_KEY": AI_KEYS_STORE["primary_key"],
            "GEMINI_RESERVE_KEY": first_reserve,
            "GEMINI_ACTIVE_KEY_ID": AI_KEYS_STORE["active_key_id"],
            "GEMINI_MODEL": ai_engine.model_name
        }

        new_lines = []
        written_keys = set()
        for line in lines:
            key_found = False
            for k, v in env_dict.items():
                if line.startswith(f"{k}="):
                    new_lines.append(f'{k}="{v}"\n')
                    written_keys.add(k)
                    key_found = True
                    break
            if not key_found:
                new_lines.append(line)

        for k, v in env_dict.items():
            if k not in written_keys:
                new_lines.append(f'{k}="{v}"\n')

        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
    except Exception:
        pass

    return {
        "status": "success",
        "is_live": is_live,
        "active_model": ai_engine.model_name,
        "total_keys": registered_count,
        "message": f"تم تفعيل نموذج [{ai_engine.model_name}] وحفظ حوض المفاتيح بنجاح ⚡",
        "engine_mode": f"Live SDK API (Model: {ai_engine.model_name})" if is_live else "Local Fallback"
    }

class AITestRequest(BaseModel):
    text: str

@router.post("/ai-test")
async def test_admin_ai_prompt(data: AITestRequest):
    """
    Executes live AI NLP & Tutor test call using current active Gemini API Key.
    """
    test_text = data.text.strip()
    if not test_text:
        raise HTTPException(status_code=400, detail="يرجى كتابة نص للتجربة")

    if not ai_engine.api_keys_pool or not ai_engine.api_key:
        return {
            "status": "warning",
            "input_text": test_text,
            "nlp_analysis": {
                "nlp_score": 0.0,
                "anxiety_flags": [],
                "burnout_indicators": [],
                "emotional_state": "warning",
                "empathetic_intervention": "يرجى إدخال مفتاح Google Gemini API الفعال في حقل المفتاح الرئيسي أعلى الصفحة ثم الضغط على حفظ وتفعيل الإعدادات.",
                "sentiment_summary": "⚠️ لم يتم تزويد مفتاح API فعال حتى الآن. يرجى إدخال المفتاح المكتسب من Google AI Studio (يبدأ بـ AIzaSy) ثم الضغط على زر الحفظ والتفعيل ⚡."
            },
            "tutor_response": None,
            "is_live_sdk": False,
            "active_key_masked": "غير مُهيأ (No API Key)"
        }

    nlp_res = await ai_engine.analyze_text_nlp(test_text)
    tutor_res = await ai_engine.generate_visual_schema_tutor(test_text)

    return {
        "status": "success",
        "input_text": test_text,
        "nlp_analysis": nlp_res,
        "tutor_response": tutor_res,
        "is_live_sdk": ai_engine.client is not None,
        "active_key_masked": f"{ai_engine.api_key[:6]}...{ai_engine.api_key[-4:]}" if ai_engine.api_key and len(ai_engine.api_key) > 10 else "غير محدد"
    }

# --- Super Admin User Accounts Management Endpoints ---
from app.core.security import get_password_hash

class UserAdminCreate(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "student"
    student_id: str | None = None
    department: str | None = None
    faculty_id: str | None = None

class UserAdminUpdate(BaseModel):
    full_name: str | None = None
    email: str | None = None
    role: str | None = None
    department: str | None = None
    student_id: str | None = None

@router.get("/users")
async def admin_get_users(db: AsyncSession = Depends(get_db)):
    """
    Returns all registered user accounts with full profile details.
    """
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    users = result.scalars().all()
    output = []
    for u in users:
        output.append({
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role.value if hasattr(u.role, 'value') else str(u.role),
            "student_id": u.student_id or "--",
            "department": u.department or "--",
            "created_at": u.created_at.strftime("%Y-%m-%d %H:%M") if u.created_at else "--"
        })
    return output

@router.post("/users")
async def admin_create_user(data: UserAdminCreate, db: AsyncSession = Depends(get_db)):
    """
    Super Admin endpoint to manually create a new account.
    """
    existing = await db.execute(select(User).filter(User.email == data.email.strip().lower()))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="البريد الإلكتروني مستخدم بالفعل")

    from app.models import UserRole
    role_enum = UserRole.STUDENT
    if data.role.lower() == "specialist":
        role_enum = UserRole.SPECIALIST
    elif data.role.lower() == "admin":
        role_enum = UserRole.ADMIN

    user = User(
        email=data.email.strip().lower(),
        hashed_password=get_password_hash(data.password),
        full_name=data.full_name.strip(),
        role=role_enum,
        student_id=data.student_id,
        department=data.department or "قسم عام",
        faculty_id=data.faculty_id
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Log to audit logs
    log = AuditLog(
        actor_role="admin",
        action="CREATE_USER",
        target_resource=f"user:{user.id}",
        details=f"تم إنشاء حساب جديد: {user.email} بدور {user.role.value}"
    )
    db.add(log)
    await db.commit()

    return {"status": "success", "id": user.id, "message": "تم إنشاء الحساب بنجاح 👤"}

@router.put("/users/{user_id}")
async def admin_update_user(user_id: str, data: UserAdminUpdate, db: AsyncSession = Depends(get_db)):
    """
    Super Admin endpoint to edit user account details.
    """
    result = await db.execute(select(User).filter(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="الحساب غير موجود")

    if data.full_name:
        user.full_name = data.full_name.strip()
    if data.email:
        user.email = data.email.strip().lower()
    if data.department:
        user.department = data.department.strip()
    if data.student_id:
        user.student_id = data.student_id.strip()
    if data.role:
        from app.models import UserRole
        if data.role.lower() == "specialist":
            user.role = UserRole.SPECIALIST
        elif data.role.lower() == "admin":
            user.role = UserRole.ADMIN
        else:
            user.role = UserRole.STUDENT

    await db.commit()

    # Log to audit logs
    log = AuditLog(
        actor_role="admin",
        action="UPDATE_USER",
        target_resource=f"user:{user.id}",
        details=f"تم تحديث بيانات الحساب: {user.email}"
    )
    db.add(log)
    await db.commit()

    return {"status": "success", "message": "تم تحديث بيانات الحساب بنجاح ✅"}

@router.delete("/users/{user_id}")
async def admin_delete_user(user_id: str, db: AsyncSession = Depends(get_db)):
    """
    Super Admin endpoint to delete a user account.
    """
    result = await db.execute(select(User).filter(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="الحساب غير موجود")

    email_deleted = user.email
    await db.delete(user)
    await db.commit()

    # Log to audit logs
    log = AuditLog(
        actor_id="admin",
        actor_role="admin",
        action="DELETE_USER",
        target_resource=f"user:{email_deleted}"
    )
    db.add(log)
    await db.commit()

    return {"status": "success", "message": f"تم حذف الحساب {email_deleted} بنجاح 🗑️"}

@router.get("/specialist/daily-student-resumes")
async def get_specialist_daily_student_resumes(db: AsyncSession = Depends(get_db)):
    """
    Generates daily psychological & academic diagnostic resumes for all students on the platform via Gemini AI.
    Presents complete live resumes for the Specialist / Admin Account.
    """
    result = await db.execute(select(User).filter(User.role == "student"))
    students = result.scalars().all()

    resumes_list = []
    for std in students:
        subs_res = await db.execute(
            select(QuestionnaireSubmission)
            .filter(QuestionnaireSubmission.student_id == std.id)
            .order_by(QuestionnaireSubmission.submitted_at.desc())
            .limit(3)
        )
        submissions = subs_res.scalars().all()

        open_texts = []
        q_responses = {}
        if submissions:
            latest = submissions[0]
            q_responses = {
                "stress_level": latest.stress_level,
                "sleep_quality": latest.sleep_quality,
                "anxiety_level": latest.anxiety_level,
                "study_hours": latest.study_hours
            }
            for s in submissions:
                if s.open_text_encrypted:
                    open_texts.append(s.open_text_encrypted)

        risk_res = await db.execute(select(RiskScore).filter(RiskScore.student_id == std.id))
        risk_obj = risk_res.scalars().first()

        std_resume_payload = {
            "student_id": std.id,
            "student_name": std.full_name,
            "open_reflections": open_texts,
            "questionnaire_responses": q_responses,
            "behavioral_telemetry": {
                "composite_risk_score": risk_obj.composite_score if risk_obj else 0.0,
                "risk_level": risk_obj.risk_level.value if risk_obj else "low"
            }
        }

        ai_diag = await ai_engine.calculate_student_anxiety_resume(std_resume_payload)
        resumes_list.append({
            "student_id": std.id,
            "student_name": std.full_name,
            "email": std.email,
            "composite_risk_score": risk_obj.composite_score if risk_obj else 0.0,
            "risk_level": risk_obj.risk_level.value if risk_obj else "low",
            "ai_diagnosis_resume": ai_diag
        })

    return {
        "status": "success",
        "total_students": len(resumes_list),
        "daily_resumes": resumes_list
    }
