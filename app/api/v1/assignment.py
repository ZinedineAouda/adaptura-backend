from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from app.core.database import get_db
from app.models import User, UserRole

router = APIRouter(prefix="/assignment", tags=["Assignment"])


@router.post("/auto-assign")
async def auto_assign_students(db: AsyncSession = Depends(get_db)):
    """
    Round-robin assigns all unassigned students to available specialists.
    """
    # Get all specialists
    spec_result = await db.execute(
        select(User).filter(User.role == UserRole.SPECIALIST).order_by(User.created_at.asc())
    )
    specialists = spec_result.scalars().all()

    if not specialists:
        raise HTTPException(status_code=400, detail="No specialists available in the system.")

    # Get all unassigned students
    stu_result = await db.execute(
        select(User).filter(User.role == UserRole.STUDENT, User.assigned_specialist_id == None).order_by(User.created_at.asc())
    )
    unassigned_students = stu_result.scalars().all()

    assigned_count = 0
    num_specialists = len(specialists)

    for i, student in enumerate(unassigned_students):
        spec = specialists[i % num_specialists]
        student.assigned_specialist_id = spec.id
        assigned_count += 1

    await db.commit()

    return {
        "status": "success",
        "assigned_count": assigned_count,
        "specialists_count": num_specialists,
        "message": f"Successfully assigned {assigned_count} students across {num_specialists} specialists."
    }


@router.get("/status")
async def get_assignment_status(db: AsyncSession = Depends(get_db)):
    """
    Returns assignment stats: count of students per specialist and total unassigned.
    """
    spec_result = await db.execute(
        select(User).filter(User.role == UserRole.SPECIALIST).order_by(User.full_name.asc())
    )
    specialists = spec_result.scalars().all()

    specs_data = []
    for spec in specialists:
        count_res = await db.execute(
            select(func.count(User.id)).filter(User.assigned_specialist_id == spec.id)
        )
        count = count_res.scalar() or 0
        specs_data.append({
            "specialist_id": spec.id,
            "specialist_name": spec.full_name,
            "specialist_email": spec.email,
            "department": spec.department or "--",
            "assigned_students_count": count
        })

    unassigned_res = await db.execute(
        select(func.count(User.id)).filter(User.role == UserRole.STUDENT, User.assigned_specialist_id == None)
    )
    unassigned_count = unassigned_res.scalar() or 0

    total_students_res = await db.execute(
        select(func.count(User.id)).filter(User.role == UserRole.STUDENT)
    )
    total_students = total_students_res.scalar() or 0

    return {
        "total_students": total_students,
        "unassigned_students": unassigned_count,
        "specialists": specs_data
    }
