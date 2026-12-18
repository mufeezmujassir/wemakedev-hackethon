"""Common API serialization and error handling helpers."""
from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID


def json_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC).isoformat() if value.tzinfo is None else value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def model_dict(entity, fields):
    return {field: json_value(getattr(entity, field)) for field in fields}


def ok(data, message="Operation completed successfully"):
    return {"success": True, "message": message, "data": data}


def page(data, total, page_number, page_size):
    return {"success": True, "data": data, "pagination": {"page": page_number, "page_size": page_size, "total": total}}
