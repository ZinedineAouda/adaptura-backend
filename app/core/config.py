from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    PROJECT_NAME: str = "Adaptura API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Security
    SECRET_KEY: str = "adaptura-super-secret-key-change-in-production-2026"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # Field Encryption Key (32-byte URL safe base64 key)
    ENCRYPTION_KEY: str = "c29tZS1zZWNyZXQtZW5jcnlwdGlvbi1rZXktMzJieXRlcw=="
    
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./adaptura.db"
    
    # Gemini AI
    GEMINI_API_KEY: Optional[str] = "placeholder-gemini-key"
    
    class Config:
        case_sensitive = True

settings = Settings()
