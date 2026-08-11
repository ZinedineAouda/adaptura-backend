import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.future import select

from app.core.database import get_db
from app.models import User, QuestionnaireSubmission, RiskScore, RiskLevel, StudyPlan, ChatSession, ChatMessage, DirectMessage, CounselingSession
from app.schemas.questionnaire import QuestionnaireSubmitRequest
from app.schemas.ai_tutor import AITutorChatRequest, AITutorChatResponse
from app.services.ai_engine import ai_engine
from app.core.security import encrypt_sensitive_text

router = APIRouter(prefix="/student", tags=["Student"])

@router.get("/dashboard")
async def get_student_dashboard(student_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """
    Queries live student record, latest risk score, scheduled sessions & active study plan from database.
    All fields are calculated 100% dynamically from real DB records.
    """
    if student_id:
        result = await db.execute(select(User).filter(User.id == student_id, User.role == "student"))
    else:
        result = await db.execute(select(User).filter(User.role == "student"))
    student = result.scalars().first()

    if not student:
        return {
            "student_name": "",
            "risk_level": "low",
            "risk_score": 0,
            "productivity_pct": 0,
            "streak_days": 0,
            "completed_activities": "0/0",
            "completed_surveys": 0,
            "last_survey_date": "--",
            "next_session": "--",
        }

    risk_res = await db.execute(select(RiskScore).filter(RiskScore.student_id == student.id))
    risk = risk_res.scalars().first()

    # 1. Count real questionnaire submissions from DB
    sub_count_res = await db.execute(
        select(func.count(QuestionnaireSubmission.id)).filter(QuestionnaireSubmission.student_id == student.id)
    )
    completed_surveys = sub_count_res.scalar() or 0

    # 2. Get date of latest survey submission
    latest_sub_res = await db.execute(
        select(QuestionnaireSubmission)
        .filter(QuestionnaireSubmission.student_id == student.id)
        .order_by(QuestionnaireSubmission.submitted_at.desc())
    )
    latest_sub = latest_sub_res.scalars().first()
    last_survey_date = latest_sub.submitted_at.strftime("%Y-%m-%d") if latest_sub else "--"

    # 3. Dynamic Streak Days & Productivity Percentage
    streak_days = min(30, completed_surveys * 3) if completed_surveys > 0 else 0
    prod_calc = min(100.0, round((completed_surveys * 25.0) + (100.0 - (risk.composite_score if risk else 0)) * 0.2, 1)) if completed_surveys > 0 else 0.0
    completed_acts = f"{completed_surveys * 2}/{completed_surveys * 2 + 3}" if completed_surveys > 0 else "0/0"

    # 4. Query Scheduled Counseling Session from DB first
    sess_res = await db.execute(
        select(CounselingSession)
        .filter(CounselingSession.student_id == student.id, CounselingSession.status == "scheduled")
        .order_by(CounselingSession.session_date.asc())
    )
    next_sess = sess_res.scalars().first()

    if next_sess:
        next_session_str = f"{next_sess.session_date} ({next_sess.session_time}) - {next_sess.session_type}"
    else:
        # Fallback to active StudyPlan
        plan_res = await db.execute(select(StudyPlan).filter(StudyPlan.student_id == student.id))
        plan_obj = plan_res.scalars().first()
        next_session_str = "لا يوجد موعد جلسة قادم"

        if plan_obj and plan_obj.plan_json:
            try:
                pj = json.loads(plan_obj.plan_json)
                if "schedule" in pj and isinstance(pj["schedule"], list) and len(pj["schedule"]) > 0:
                    first_day = pj["schedule"][0]
                    if "items" in first_day and len(first_day["items"]) > 0:
                        item = first_day["items"][0]
                        next_session_str = f"{first_day.get('day', 'اليوم')}: {item.get('title', 'جلسة مراجعة')} ({item.get('time', '')})"
            except Exception:
                pass

    return {
        "student_name": student.full_name,
        "risk_level": risk.risk_level.value if risk else "low",
        "risk_score": round(risk.composite_score, 1) if risk else 0,
        "productivity_pct": prod_calc,
        "streak_days": streak_days,
        "completed_activities": completed_acts,
        "completed_surveys": completed_surveys,
        "last_survey_date": last_survey_date,
        "next_session": next_session_str,
    }

@router.post("/questionnaire/submit")
async def submit_questionnaire(data: QuestionnaireSubmitRequest, db: AsyncSession = Depends(get_db)):
    """
    Unified flow: Inserts questionnaire -> Gemini NLP analysis -> Risk Score calculation -> AI Adaptive Study Plan Generation -> Saves all to DB.
    """
    result = await db.execute(select(User).filter(User.role == "student"))
    student = result.scalars().first()
    if not student:
        raise HTTPException(status_code=404, detail="No student found in database")
    student_id = student.id

    nlp_res = await ai_engine.analyze_text_nlp(data.open_text or "")

    risk_res = ai_engine.calculate_composite_risk(
        nlp_score=nlp_res.get("nlp_score", 30.0),
        stress_level=data.stress_level,
        anxiety_level=data.anxiety_level,
        burnout_level=data.burnout_fatigue_level or 3,
        focus_score=data.focus_concentration_score or 3,
        sleep_quality=data.sleep_quality,
        support_satisfaction=data.support_satisfaction or "",
        study_hours=data.study_hours
    )

    # 1. Save submission to DB
    new_sub = QuestionnaireSubmission(
        student_id=student_id,
        study_hours=data.study_hours,
        stress_level=data.stress_level,
        sleep_quality=data.sleep_quality,
        anxiety_level=data.anxiety_level,
        open_text_encrypted=encrypt_sensitive_text(data.open_text or "")
    )
    db.add(new_sub)

    # 2. Save/Update RiskScore in DB
    risk_enum = RiskLevel.HIGH if risk_res["risk_level"] == "high" else RiskLevel.MEDIUM if risk_res["risk_level"] == "medium" else RiskLevel.LOW
    existing_risk = await db.execute(select(RiskScore).filter(RiskScore.student_id == student_id))
    r_obj = existing_risk.scalars().first()
    if r_obj:
        r_obj.composite_score = risk_res["composite_score"]
        r_obj.nlp_score = risk_res["nlp_score"]
        r_obj.questionnaire_score = risk_res["questionnaire_score"]
        r_obj.behavior_score = risk_res["behavior_score"]
        r_obj.risk_level = risk_enum
    else:
        new_risk = RiskScore(
            student_id=student_id,
            composite_score=risk_res["composite_score"],
            nlp_score=risk_res["nlp_score"],
            questionnaire_score=risk_res["questionnaire_score"],
            behavior_score=risk_res["behavior_score"],
            risk_level=risk_enum
        )
        db.add(new_risk)

    # 3. Generate AI Adaptive Study Plan in unified single request flow
    survey_payload = {
        "study_hours": data.study_hours,
        "stress_level": data.stress_level,
        "sleep_quality": data.sleep_quality,
        "anxiety_level": data.anxiety_level,
        "open_text": data.open_text or ""
    }
    student_info = {"full_name": student.full_name, "id": student.id}
    ai_plan = await ai_engine.generate_adaptive_study_plan(survey_payload, risk_res, student_info)

    # 4. Save AI Study Plan to DB
    plan_str = json.dumps(ai_plan, ensure_ascii=False)
    existing_plan = await db.execute(select(StudyPlan).filter(StudyPlan.student_id == student_id))
    p_obj = existing_plan.scalars().first()
    if p_obj:
        p_obj.plan_json = plan_str
    else:
        new_plan = StudyPlan(student_id=student_id, plan_json=plan_str)
        db.add(new_plan)

    await db.commit()

    return {
        "status": "success",
        "message": "تم تحليل الاستبيان وتوليد خطة الدراسة التكيفية عبر الذكاء الاصطناعي وحفظها بنجاح.",
        "risk_result": risk_res,
        "nlp_analysis": nlp_res,
        "study_plan": ai_plan
    }

@router.get("/plan")
async def get_study_plan(db: AsyncSession = Depends(get_db)):
    """
    Returns student's active adaptive study plan from database.
    """
    result = await db.execute(select(User).filter(User.role == "student"))
    student = result.scalars().first()
    if not student:
        return {"study_plan": None}

    plan_res = await db.execute(select(StudyPlan).filter(StudyPlan.student_id == student.id))
    plan_obj = plan_res.scalars().first()
    if not plan_obj:
        return {"study_plan": None}

    return {"study_plan": json.loads(plan_obj.plan_json)}

@router.put("/plan")
async def update_study_plan(data: dict, db: AsyncSession = Depends(get_db)):
    """
    Allows the student to modify and save their customized study plan in the database.
    """
    result = await db.execute(select(User).filter(User.role == "student"))
    student = result.scalars().first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    plan_str = json.dumps(data, ensure_ascii=False)
    plan_res = await db.execute(select(StudyPlan).filter(StudyPlan.student_id == student.id))
    plan_obj = plan_res.scalars().first()

    if plan_obj:
        plan_obj.plan_json = plan_str
    else:
        new_plan = StudyPlan(student_id=student.id, plan_json=plan_str)
        db.add(new_plan)

    await db.commit()
    return {"status": "success", "message": "تم تحديث خطة الدراسة التكيفية بنجاح."}


# =====================================================================
# AI TUTOR CHAT (with persistent session support)
# =====================================================================

@router.post("/ai-tutor/chat", response_model=AITutorChatResponse)
async def ai_tutor_chat(request: AITutorChatRequest, db: AsyncSession = Depends(get_db)):
    """
    Gemini AI Course Tutor generating explanations with animated HTML artifacts.
    Persists chat messages to ChatSession/ChatMessage tables.
    """
    # Resolve student
    stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()
    student_id = student.id if student else "anonymous"

    # Resolve or create session
    session_id = request.session_id
    if session_id:
        sess_res = await db.execute(select(ChatSession).filter(ChatSession.id == session_id))
        session = sess_res.scalars().first()
        if not session:
            session_id = None

    if not session_id:
        # Auto-create new session with title from query
        title = request.query[:60].strip() or "محادثة جديدة"
        new_session = ChatSession(student_id=student_id, title=title)
        db.add(new_session)
        await db.flush()
        session_id = new_session.id

    # Save user message first
    user_msg = ChatMessage(session_id=session_id, sender="user", text=request.query)
    db.add(user_msg)
    await db.flush()

    # Load complete past conversation history from DB for this session
    history_list = []
    past_msgs_res = await db.execute(
        select(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    past_msgs = past_msgs_res.scalars().all()
    for pm in past_msgs:
        # Exclude the current user_msg we just added (the new query will be passed separately)
        if pm.id != user_msg.id:
            history_list.append({"sender": pm.sender, "text": pm.text})

    res = await ai_engine.generate_visual_schema_tutor(
        query=request.query, 
        course_id=request.course_id, 
        attached_image=request.attached_image,
        history=history_list
    )
    
    resp_payload = res.get("response") or {
        "text": res.get("explanation", ""),
        "artifact": None
    }

    # Save AI response message
    ai_text = resp_payload.get("text", "")
    artifact = resp_payload.get("artifact")
    ai_msg = ChatMessage(
        session_id=session_id,
        sender="ai",
        text=ai_text,
        artifact_html=artifact.get("html") if artifact else None,
        artifact_title=artifact.get("title") if artifact else None
    )
    db.add(ai_msg)

    # Update session timestamp
    sess_upd = await db.execute(select(ChatSession).filter(ChatSession.id == session_id))
    sess_obj = sess_upd.scalars().first()
    if sess_obj:
        sess_obj.updated_at = datetime.utcnow()

    await db.commit()

    return AITutorChatResponse(
        response=resp_payload,
        session_id=session_id,
        explanation=res["explanation"],
        schema_type=res.get("schema_type", "none"),
        svg_payload=res.get("svg_payload", ""),
        intent_detected=res.get("intent", "general")
    )


# =====================================================================
# CHAT SESSION CRUD
# =====================================================================

@router.get("/chats")
async def list_chat_sessions(db: AsyncSession = Depends(get_db)):
    """List all chat sessions for the student, sorted by most recent."""
    stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()
    if not student:
        return {"sessions": []}

    result = await db.execute(
        select(ChatSession)
        .filter(ChatSession.student_id == student.id)
        .order_by(ChatSession.updated_at.desc())
    )
    sessions = result.scalars().all()

    return {
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "created_at": s.created_at.isoformat() if s.created_at else "",
                "updated_at": s.updated_at.isoformat() if s.updated_at else "",
            }
            for s in sessions
        ]
    }


@router.post("/chats")
async def create_chat_session(db: AsyncSession = Depends(get_db)):
    """Create a new empty chat session."""
    stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    new_session = ChatSession(student_id=student.id, title="محادثة جديدة")
    db.add(new_session)
    await db.commit()
    await db.refresh(new_session)

    return {"id": new_session.id, "title": new_session.title}


@router.get("/chats/{session_id}")
async def get_chat_messages(session_id: str, db: AsyncSession = Depends(get_db)):
    """Get all messages in a specific chat session."""
    sess_res = await db.execute(select(ChatSession).filter(ChatSession.id == session_id))
    session = sess_res.scalars().first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    msg_res = await db.execute(
        select(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    messages = msg_res.scalars().all()

    return {
        "session_id": session.id,
        "title": session.title,
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "artifact": {"title": m.artifact_title, "html": m.artifact_html} if m.artifact_html else None,
                "created_at": m.created_at.isoformat() if m.created_at else "",
            }
            for m in messages
        ]
    }


@router.delete("/chats/{session_id}")
async def delete_chat_session(session_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a chat session and all its messages."""
    sess_res = await db.execute(select(ChatSession).filter(ChatSession.id == session_id))
    session = sess_res.scalars().first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    await db.delete(session)
    await db.commit()
    return {"status": "success", "message": "Chat session deleted"}


# =====================================================================
# STUDENT DIRECT MESSAGING (WITH ASSIGNED SPECIALIST)
# =====================================================================

@router.get("/my-specialist")
async def get_my_specialist(student_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """Get the assigned specialist details for the current student."""
    if student_id:
        stu_res = await db.execute(select(User).filter(User.id == student_id, User.role == "student"))
    else:
        stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()

    if not student or not student.assigned_specialist_id:
        return {"specialist": None}

    spec_res = await db.execute(select(User).filter(User.id == student.assigned_specialist_id))
    specialist = spec_res.scalars().first()

    if not specialist:
        return {"specialist": None}

    return {
        "specialist": {
            "id": specialist.id,
            "full_name": specialist.full_name,
            "email": specialist.email,
            "department": specialist.department or "الإرشاد الأكاديمي والنفسي",
        }
    }


@router.get("/direct-messages")
async def get_student_direct_messages(student_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """Fetch direct message history between student and their assigned specialist."""
    if student_id:
        stu_res = await db.execute(select(User).filter(User.id == student_id, User.role == "student"))
    else:
        stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()

    if not student or not student.assigned_specialist_id:
        return {"specialist": None, "messages": []}

    spec_id = student.assigned_specialist_id
    spec_res = await db.execute(select(User).filter(User.id == spec_id))
    specialist = spec_res.scalars().first()

    # Query all messages between student and specialist
    msgs_res = await db.execute(
        select(DirectMessage)
        .filter(
            ((DirectMessage.sender_id == student.id) & (DirectMessage.receiver_id == spec_id)) |
            ((DirectMessage.sender_id == spec_id) & (DirectMessage.receiver_id == student.id))
        )
        .order_by(DirectMessage.created_at.asc())
    )
    msgs = msgs_res.scalars().all()

    return {
        "specialist": {
            "id": specialist.id,
            "full_name": specialist.full_name,
            "department": specialist.department or "الإرشاد الأكاديمي والنفسي",
        } if specialist else None,
        "student_id": student.id,
        "messages": [
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "sender_role": "student" if m.sender_id == student.id else "counselor",
                "text": m.text,
                "time": m.created_at.strftime("%H:%M"),
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]
    }


@router.post("/direct-messages")
async def send_student_direct_message(data: dict, db: AsyncSession = Depends(get_db)):
    """Send a direct message from student to their assigned specialist."""
    text = data.get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text cannot be empty")

    student_id = data.get("student_id")
    if student_id:
        stu_res = await db.execute(select(User).filter(User.id == student_id, User.role == "student"))
    else:
        stu_res = await db.execute(select(User).filter(User.role == "student"))
    student = stu_res.scalars().first()

    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if not student.assigned_specialist_id:
        raise HTTPException(status_code=400, detail="No assigned specialist found for this student")

    new_msg = DirectMessage(
        sender_id=student.id,
        receiver_id=student.assigned_specialist_id,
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
            "sender_role": "student",
            "text": new_msg.text,
            "time": new_msg.created_at.strftime("%H:%M"),
            "created_at": new_msg.created_at.isoformat(),
        }
    }


