from pydantic import BaseModel
from typing import List, Optional, Dict, Any


class ChatMessageItem(BaseModel):
    sender: str  # "user" or "ai" / "assistant" / "model"
    text: str


class AITutorChatRequest(BaseModel):
    query: str
    course_id: str = "auto-detect"
    session_id: Optional[str] = None  # If provided, continues existing chat session
    attached_image: Optional[str] = None
    messages: List[ChatMessageItem] = []


class ArtifactPayload(BaseModel):
    title: str
    html: str  # Complete self-contained HTML/CSS/SVG animation code


class AITutorResponsePayload(BaseModel):
    text: str
    artifact: Optional[ArtifactPayload] = None


class AITutorChatResponse(BaseModel):
    response: AITutorResponsePayload
    session_id: Optional[str] = None  # Returned session ID for persistence
    explanation: str
    schema_type: str = "none"
    svg_payload: str = ""
    intent_detected: Optional[str] = None
