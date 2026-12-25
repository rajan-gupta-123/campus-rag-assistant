from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Request, status

from backend.app.config import get_settings

COOKIE_NAME = "rag_session"
_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def create_access_token(user_id: str, role: str, name: str, email: str) -> str:
    settings = get_settings()
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET must be configured with at least 32 characters")
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "role": role,
            "name": name,
            "email": email,
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_expiry_minutes),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def _session_claims(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    secret = get_settings().jwt_secret
    if not token or len(secret) < 32:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue")
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.PyJWTError as error:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Your session has expired. Please sign in again.",
        ) from error
    return claims


def get_session_user_id(request: Request) -> str:
    subject = _session_claims(request).get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    return subject


def get_session_role(request: Request) -> str:
    role = get_session_profile(request)["role"]
    if role not in {"admin", "employee"}:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    return role


def get_session_profile(request: Request) -> dict[str, str]:
    claims = _session_claims(request)
    user_id = claims.get("sub")
    role = claims.get("role")
    name = claims.get("name")
    email = claims.get("email")
    if (
        not isinstance(user_id, str)
        or not user_id
        or role not in {"admin", "employee"}
        or not isinstance(name, str)
        or not isinstance(email, str)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    return {"id": user_id, "role": role, "name": name, "email": email}
