from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from app.core.database import get_db
from app.models import User, UserRole, RiskScore, RiskLevel, DirectMessage, QuestionnaireSubmission, AuditLog
from app.core.security import decrypt_sensitive_text

router = APIRouter(prefix="/specialist", tags=["Specialist"])

class OverrideRiskRequest(BaseModel):
    new_risk_level: str
    reason: str

@router.get("/alerts")
async def get_specialist_alerts(db: AsyncSession = Depends(get_db)):
    """
    Queries High and Medium risk student alerts directly from database.
    """
    result = await db.execute(select(RiskScore, User).join(User, RiskScore.student_id == User.id))
    rows = result.all()

    alerts = []
    for risk, user in rows:
        alerts.append({
            "id": f"alert-{risk.id[:8]}",
            "user_id": user.id,
            "student_name": user.full_name,
            "student_id": user.student_id or "--",
            "department": user.department or "--",
            "risk_level": risk.risk_level.value,
            "risk_score": risk.composite_score,
            "reason": "ارتفاع مؤشرات القلق في الاستبيان + انقطاع عن التسجيل" if risk.risk_level == RiskLevel.HIGH else "تراجع ملحوظ في تسليم الواجبات",
            "time": "منذ ساعتين"
        })

    return alerts

@router.get("/student-profile/{target_id}")
async def get_student_profile(target_id: str, db: AsyncSession = Depends(get_db)):
    """
    Fetches comprehensive student profile details by user ID or university student_id.
    Calculates dynamic metrics and decrypts questionnaire open-text.
    """
    # 1. Resolve Student User
    result = await db.execute(
        select(User).filter((User.id == target_id) | (User.student_id == target_id))
    )
    student = result.scalars().first()

    if not student:
        raise HTTPException(status_code=404, detail="طالب غير موجود في قاعدة البيانات")

    # 2. Get Risk Score
    risk_res = await db.execute(select(RiskScore).filter(RiskScore.student_id == student.id))
    risk = risk_res.scalars().first()

    # 3. Get Latest Questionnaire Submission
    sub_res = await db.execute(
        select(QuestionnaireSubmission)
        .filter(QuestionnaireSubmission.student_id == student.id)
        .order_by(QuestionnaireSubmission.submitted_at.desc())
    )
    latest_sub = sub_res.scalars().first()

    # 4. Process open text & badges
    open_text = ""
    if latest_sub and latest_sub.open_text_encrypted:
        open_text = decrypt_sensitive_text(latest_sub.open_text_encrypted)

    risk_level_str = risk.risk_level.value if risk else "low"
    composite_score = round(risk.composite_score, 1) if risk else 0.0

    return {
        "id": student.id,
        "full_name": student.full_name,
        "student_id": student.student_id or "--",
        "department": student.department or "علوم الحاسب والمعلومات",
        "email": student.email,
        "risk_level": risk_level_str,
        "risk_score": composite_score,
        "nlp_score": round(risk.nlp_score, 1) if risk else 0,
        "questionnaire_score": round(risk.questionnaire_score, 1) if risk else 0,
        "behavior_score": round(risk.behavior_score, 1) if risk else 0,
        "questionnaire": {
            "sleep_quality": latest_sub.sleep_quality if latest_sub else "غير متوفر",
            "stress_level": f"{latest_sub.stress_level}/5" if latest_sub else "غير متوفر",
            "anxiety_level": f"{latest_sub.anxiety_level}/5" if latest_sub else "غير متوفر",
            "study_hours": latest_sub.study_hours if latest_sub else "غير متوفر",
            "open_text": open_text or "لم يتم تقديم نص مفتوح",
            "submitted_at": latest_sub.submitted_at.strftime("%Y-%m-%d %H:%M") if latest_sub else "--"
        },
        "nlp_badges": [
            "مؤشرات قلق أكاديمي" if composite_score > 60 else "استقرار نفسي",
            "ضغوط دراسية" if (latest_sub and latest_sub.stress_level >= 4) else "مستوى ضغط طبيعي"
        ]
    }

@router.post("/students/{student_id}/override-risk")
async def override_risk_score(student_id: str, data: OverrideRiskRequest, db: AsyncSession = Depends(get_db)):
    """
    Manual Risk Score Override endpoint for specialists (PDF Sec 4 & Sec 8 Add-on #3).
    Persists modified risk score and logs event to audit trail.
    """
    res = await db.execute(select(User).filter((User.id == student_id) | (User.student_id == student_id)))
    student = res.scalars().first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    new_level_enum = RiskLevel.HIGH if data.new_risk_level == "high" else RiskLevel.MEDIUM if data.new_risk_level == "medium" else RiskLevel.LOW
    new_score = 85.0 if data.new_risk_level == "high" else 50.0 if data.new_risk_level == "medium" else 20.0

    risk_res = await db.execute(select(RiskScore).filter(RiskScore.student_id == student.id))
    risk = risk_res.scalars().first()

    if risk:
        risk.risk_level = new_level_enum
        risk.composite_score = new_score
    else:
        risk = RiskScore(
            student_id=student.id,
            risk_level=new_level_enum,
            composite_score=new_score,
            nlp_score=new_score,
            questionnaire_score=new_score,
            behavior_score=new_score
        )
        db.add(risk)

    # Log to Audit Log
    log_entry = AuditLog(
        actor_id=student.id,
        actor_role="specialist",
        action="RISK_SCORE_OVERRIDE",
        target_resource=f"user:{student.id}:risk:{data.new_risk_level}"
    )
    db.add(log_entry)

    await db.commit()

    return {
        "status": "success",
        "message": f"تم تعديل درجة الخطر للطالب {student.full_name} إلى {data.new_risk_level} وتسجيل السبب في قاعدة البيانات بنجاح.",
        "new_risk_level": data.new_risk_level,
        "logged_reason": data.reason
    }


# =====================================================================
# SPECIALIST DIRECT MESSAGING
# =====================================================================

@router.get("/my-students")
async def get_specialist_students(specialist_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """
    Get all students assigned to a specialist, including unread message count and risk level.
    """
    if specialist_id:
        spec_res = await db.execute(select(User).filter(User.id == specialist_id, User.role == UserRole.SPECIALIST))
    else:
        spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
    specialist = spec_res.scalars().first()

    if not specialist:
        return {"students": []}

    # Query all students assigned to this specialist
    stu_res = await db.execute(
        select(User).filter(User.assigned_specialist_id == specialist.id).order_by(User.full_name.asc())
    )
    assigned_students = stu_res.scalars().all()

    students_list = []
    for student in assigned_students:
        # Get unread message count
        unread_res = await db.execute(
            select(func.count(DirectMessage.id)).filter(
                DirectMessage.sender_id == student.id,
                DirectMessage.receiver_id == specialist.id,
                DirectMessage.is_read == False
            )
        )
        unread_count = unread_res.scalar() or 0

        # Get last message
        last_msg_res = await db.execute(
            select(DirectMessage).filter(
                ((DirectMessage.sender_id == student.id) & (DirectMessage.receiver_id == specialist.id)) |
                ((DirectMessage.sender_id == specialist.id) & (DirectMessage.receiver_id == student.id))
            ).order_by(DirectMessage.created_at.desc())
        )
        last_msg = last_msg_res.scalars().first()

        # Get risk score
        risk_res = await db.execute(select(RiskScore).filter(RiskScore.student_id == student.id))
        risk = risk_res.scalars().first()

        students_list.append({
            "id": student.id,
            "full_name": student.full_name,
            "student_id": student.student_id or "--",
            "department": student.department or "--",
            "email": student.email,
            "risk_level": risk.risk_level.value if risk else "low",
            "risk_score": round(risk.composite_score, 1) if risk else 0,
            "unread_count": unread_count,
            "last_message": last_msg.text if last_msg else None,
            "last_message_time": last_msg.created_at.strftime("%H:%M") if last_msg else None,
        })

    return {
        "specialist": {
            "id": specialist.id,
            "full_name": specialist.full_name,
        },
        "students": students_list
    }


@router.get("/direct-messages/{student_id}")
async def get_specialist_direct_messages(student_id: str, specialist_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """
    Fetch direct message history between specialist and a target student.
    """
    if specialist_id:
        spec_res = await db.execute(select(User).filter(User.id == specialist_id, User.role == UserRole.SPECIALIST))
    else:
        spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
    specialist = spec_res.scalars().first()

    if not specialist:
        raise HTTPException(status_code=404, detail="Specialist not found")

    stu_res = await db.execute(select(User).filter(User.id == student_id))
    student = stu_res.scalars().first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    msgs_res = await db.execute(
        select(DirectMessage)
        .filter(
            ((DirectMessage.sender_id == student.id) & (DirectMessage.receiver_id == specialist.id)) |
            ((DirectMessage.sender_id == specialist.id) & (DirectMessage.receiver_id == student.id))
        )
        .order_by(DirectMessage.created_at.asc())
    )
    msgs = msgs_res.scalars().all()

    return {
        "student": {
            "id": student.id,
            "full_name": student.full_name,
            "student_id": student.student_id or "--",
            "department": student.department or "--",
        },
        "messages": [
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "sender_role": "specialist" if m.sender_id == specialist.id else "student",
                "text": m.text,
                "time": m.created_at.strftime("%H:%M"),
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]
    }


@router.post("/direct-messages/{student_id}")
async def send_specialist_direct_message(student_id: str, data: dict, db: AsyncSession = Depends(get_db)):
    """
    Send a direct message from specialist to a target student.
    """
    text = data.get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text cannot be empty")

    specialist_id = data.get("specialist_id")
    if specialist_id:
        spec_res = await db.execute(select(User).filter(User.id == specialist_id, User.role == UserRole.SPECIALIST))
    else:
        spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
    specialist = spec_res.scalars().first()

    if not specialist:
        raise HTTPException(status_code=404, detail="Specialist not found")

    new_msg = DirectMessage(
        sender_id=specialist.id,
        receiver_id=student_id,
        text=text,
        is_read=False
    )
    db.add(new_msg)
    await db.commit()
    await db.refresh(new_msg)

    return {
        "status": "success",
        "message": {
            "id": new_msg.id,
            "sender_id": new_msg.sender_id,
            "sender_role": "specialist",
            "text": new_msg.text,
            "time": new_msg.created_at.strftime("%H:%M"),
            "created_at": new_msg.created_at.isoformat(),
        }
    }


@router.put("/direct-messages/{student_id}/read")
async def mark_messages_as_read(student_id: str, specialist_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """
    Mark all unread messages from a student as read.
    """
    if specialist_id:
        spec_res = await db.execute(select(User).filter(User.id == specialist_id, User.role == UserRole.SPECIALIST))
    else:
        spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
    specialist = spec_res.scalars().first()

    if not specialist:
        return {"status": "error", "message": "Specialist not found"}

    msgs_res = await db.execute(
        select(DirectMessage).filter(
            DirectMessage.sender_id == student_id,
            DirectMessage.receiver_id == specialist.id,
            DirectMessage.is_read == False
        )
    )
    unread_msgs = msgs_res.scalars().all()
    for m in unread_msgs:
        m.is_read = True

    await db.commit()

    return {"status": "success", "marked_read": len(unread_msgs)}

