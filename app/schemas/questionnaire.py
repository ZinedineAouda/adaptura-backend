from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class QuestionnaireSubmitRequest(BaseModel):
    study_hours: str
    target_course_bottleneck: Optional[str] = None
    stress_level: int  # 1-5
    sleep_quality: str
    anxiety_level: int # 1-5
    burnout_fatigue_level: Optional[int] = 3
    focus_concentration_score: Optional[int] = 3
    support_satisfaction: Optional[str] = None
    open_text: str

class QuestionnaireResponse(BaseModel):
    id: str
    student_id: str
    study_hours: str
    stress_level: int
    sleep_quality: str
    anxiety_level: int
    submitted_at: datetime

    class Config:
        from_attributes = True
