import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.database import get_db
from app.models import User, UserRole, CounselingSession

router = APIRouter(prefix="/sessions", tags=["Counseling Sessions"])


class BookSessionRequest(BaseModel):
    student_id: str | None = None
    specialist_id: str | None = None
    session_date: str  # YYYY-MM-DD
    session_time: str  # e.g., "10:00 AM"
    session_type: str = "جلسة إرشاد أكاديمي"
    notes: str | None = None


class UpdateStatusRequest(BaseModel):
    status: str  # scheduled, completed, cancelled


@router.post("/book")
async def book_counseling_session(data: BookSessionRequest, db: AsyncSession = Depends(get_db)):
    """
    Book a counseling session between a student and a specialist.
    Generates a unique virtual meeting link.
    """
    student_id = data.student_id
    specialist_id = data.specialist_id

    # If student_id provided but no specialist_id, get student's assigned specialist
    if student_id and not specialist_id:
        stu_res = await db.execute(select(User).filter(User.id == student_id, User.role == UserRole.STUDENT))
        student = stu_res.scalars().first()
        if student and student.assigned_specialist_id:
            specialist_id = student.assigned_specialist_id
        else:
            # Fallback to first specialist in system
            spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
            first_spec = spec_res.scalars().first()
            if first_spec:
                specialist_id = first_spec.id

    # If specialist_id provided but no student_id, fallback to first assigned student
    if specialist_id and not student_id:
        stu_res = await db.execute(select(User).filter(User.assigned_specialist_id == specialist_id))
        first_stu = stu_res.scalars().first()
        if first_stu:
            student_id = first_stu.id

    # Default fallbacks if neither provided
    if not student_id or not specialist_id:
        stu_res = await db.execute(select(User).filter(User.role == UserRole.STUDENT))
        student = stu_res.scalars().first()
        spec_res = await db.execute(select(User).filter(User.role == UserRole.SPECIALIST))
        specialist = spec_res.scalars().first()
        if student and specialist:
            student_id = student.id
            specialist_id = specialist.id
        else:
            raise HTTPException(status_code=400, detail="Cannot resolve student and specialist for session booking.")

    # Validate existence
    stu_check = await db.execute(select(User).filter(User.id == student_id))
    stu_obj = stu_check.scalars().first()
    spec_check = await db.execute(select(User).filter(User.id == specialist_id))
    spec_obj = spec_check.scalars().first()

    if not stu_obj or not spec_obj:
        raise HTTPException(status_code=404, detail="Student or Specialist account not found.")

    session_uuid = str(uuid.uuid4())
    meeting_link = f"https://meet.jit.si/adaptura-session-{session_uuid[:8]}"

    new_session = CounselingSession(
        id=session_uuid,
        student_id=stu_obj.id,
        specialist_id=spec_obj.id,
        session_date=data.session_date,
        session_time=data.session_time,
        session_type=data.session_type,
        status="scheduled",
        meeting_link=meeting_link,
        notes=data.notes
    )

    db.add(new_session)
    await db.commit()
    await db.refresh(new_session)

    return {
        "status": "success",
        "message": "تم حجز الجلسة الإرشادية بنجاح ومزامنتها في جدول المواعيد.",
        "session": {
            "id": new_session.id,
            "student_name": stu_obj.full_name,
            "specialist_name": spec_obj.full_name,
            "session_date": new_session.session_date,
            "session_time": new_session.session_time,
            "session_type": new_session.session_type,
            "status": new_session.status,
            "meeting_link": new_session.meeting_link,
            "notes": new_session.notes
        }
    }


@router.get("/my-sessions")
async def get_my_sessions(user_id: str | None = None, role: str | None = None, db: AsyncSession = Depends(get_db)):
    """
    Retrieve all scheduled and past counseling sessions for a student or specialist.
    """
    user_obj = None
    if user_id:
        u_res = await db.execute(select(User).filter(User.id == user_id))
        user_obj = u_res.scalars().first()

    if not user_obj:
        # Fallback to current logged role
        target_role = UserRole.SPECIALIST if role == "specialist" else UserRole.STUDENT
        u_res = await db.execute(select(User).filter(User.role == target_role))
        user_obj = u_res.scalars().first()

    if not user_obj:
        return {"sessions": []}

    if user_obj.role == UserRole.SPECIALIST:
        query = select(CounselingSession, User).join(
            User, CounselingSession.student_id == User.id
        ).filter(CounselingSession.specialist_id == user_obj.id).order_by(CounselingSession.created_at.desc())
        res = await db.execute(query)
        rows = res.all()

        sessions_list = []
        for sess, stu in rows:
            sessions_list.append({
                "id": sess.id,
                "student_name": stu.full_name,
                "student_id": stu.student_id or "--",
                "department": stu.department or "--",
                "session_date": sess.session_date,
                "session_time": sess.session_time,
                "session_type": sess.session_type,
                "status": sess.status,
                "meeting_link": sess.meeting_link,
                "notes": sess.notes
            })
        return {"role": "specialist", "sessions": sessions_list}

    else:
        query = select(CounselingSession, User).join(
            User, CounselingSession.specialist_id == User.id
        ).filter(CounselingSession.student_id == user_obj.id).order_by(CounselingSession.created_at.desc())
        res = await db.execute(query)
        rows = res.all()

        sessions_list = []
        for sess, spec in rows:
            sessions_list.append({
                "id": sess.id,
                "specialist_name": spec.full_name,
                "department": spec.department or "الإرشاد الأكاديمي والنفسي",
                "session_date": sess.session_date,
                "session_time": sess.session_time,
                "session_type": sess.session_type,
                "status": sess.status,
                "meeting_link": sess.meeting_link,
                "notes": sess.notes
            })
        return {"role": "student", "sessions": sessions_list}


@router.put("/{session_id}/status")
async def update_session_status(session_id: str, data: UpdateStatusRequest, db: AsyncSession = Depends(get_db)):
    """
    Update status of a counseling session (e.g., completed or cancelled).
    """
    res = await db.execute(select(CounselingSession).filter(CounselingSession.id == session_id))
    session = res.scalars().first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.status = data.status
    await db.commit()

    return {"status": "success", "message": f"تم تحديث حالة الجلسة إلى {data.status}."}
