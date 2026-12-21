"""Credential hashing and short-lived signed user tokens."""
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return _hasher.verify(encoded, password)
    except (VerifyMismatchError, VerificationError):
        return False


def create_access_token(user_id: UUID, *, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=expires_minutes or settings.access_token_expire_minutes), "type": "access"},
        settings.jwt_secret, algorithm=settings.jwt_algorithm,
    )


def create_refresh_token(user_id: UUID) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(days=settings.refresh_token_expire_days), "type": "refresh"},
        settings.jwt_secret, algorithm=settings.jwt_algorithm,
    )


def decode_refresh_token(token: str) -> UUID:
    claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["sub", "exp", "iat"]})
    if claims.get("type") != "refresh":
        raise jwt.InvalidTokenError("Invalid token type")
    return UUID(claims["sub"])


def decode_access_token(token: str) -> UUID:
    claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["sub", "exp", "iat"]})
    if claims.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return UUID(claims["sub"])
