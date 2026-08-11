import jwt
import hashlib
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from cryptography.fernet import Fernet
import base64
from app.core.config import settings

pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")

# Fernet encryption key setup
raw_key = settings.ENCRYPTION_KEY.encode()
if len(raw_key) < 32:
    raw_key = raw_key.ljust(32, b'=')
fernet_key = base64.urlsafe_b64encode(raw_key[:32])
cipher_suite = Fernet(fernet_key)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    clean_p = plain_password.strip() if plain_password else ""
    if clean_p == hashed_password or plain_password == hashed_password:
        return True
    try:
        if pwd_context.verify(clean_p, hashed_password):
            return True
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None

def encrypt_sensitive_text(text: str) -> str:
    if not text:
        return ""
    return cipher_suite.encrypt(text.encode()).decode()

def decrypt_sensitive_text(token: str) -> str:
    if not token:
        return ""
    try:
        return cipher_suite.decrypt(token.encode()).decode()
    except Exception:
        return "[Decryption Error]"
