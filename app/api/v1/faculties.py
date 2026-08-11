from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models import Faculty, Department

router = APIRouter(prefix="/faculties", tags=["Faculties"])

@router.get("")
async def get_all_faculties(db: AsyncSession = Depends(get_db)):
    """
    Public endpoint to fetch all active faculties with their nested departments/classes
    for student registration dropdowns and general university view.
    """
    result = await db.execute(
        select(Faculty).options(selectinload(Faculty.departments))
    )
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
                }
                for d in f.departments
            ]
        })
    return output
