"""Signed MiniERP session tokens."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from .config import JWT_SECRET


def create_token(actor_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode({"sub": str(actor_id), "iat": now, "exp": now + timedelta(hours=8), "type": "minierp-session"}, JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> UUID:
    claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"], options={"require": ["sub", "exp", "iat"]})
    if claims.get("type") != "minierp-session":
        raise jwt.InvalidTokenError("Invalid MiniERP token type")
    return UUID(claims["sub"])
