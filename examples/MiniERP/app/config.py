"""Environment-backed MiniERP API settings."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def value(name: str, default: str) -> str:
    return os.getenv(name, default)


def promisegate_tenant_map() -> dict[str, str]:
    raw = os.getenv("PROMISEGATE_TENANT_MAP", "{}")
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


DATABASE_URL = value("MINIERP_DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'minierp.sqlite').as_posix()}")
HOST = value("MINIERP_HOST", "127.0.0.1")
PORT = int(value("MINIERP_PORT", "8001"))
JWT_SECRET = value("MINIERP_JWT_SECRET", "local-only-minierp-jwt-secret-change-me-2026")
PROMISEGATE_BASE_URL = value("PROMISEGATE_BASE_URL", "http://127.0.0.1:8000")
PROMISEGATE_SUPPORT_TOKEN = os.getenv("PROMISEGATE_SUPPORT_TOKEN")
PROMISEGATE_PROJECT_ID = os.getenv("PROMISEGATE_PROJECT_ID")
ALLOWED_ORIGINS = [
    item.strip()
    for item in value("MINIERP_ALLOWED_ORIGINS", "http://localhost:5174,http://127.0.0.1:5174").split(",")
    if item.strip()
]
