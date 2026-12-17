"""Stable API envelope and bounded list pagination."""
from datetime import UTC, datetime
from enum import Enum
from math import ceil
from uuid import UUID

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.inspection import inspect

PRIVATE = {"password_hash", "lease_token", "input_payload", "error_message"}


def serialize(entity):
    result = {}
    for column in inspect(type(entity)).columns:
        key = column.key
        if key in PRIVATE:
            continue
        value = getattr(entity, key)
        if isinstance(value, UUID):
            value = str(value)
        elif isinstance(value, Enum):
            value = value.value
        elif isinstance(value, datetime):
            value = value.replace(tzinfo=UTC).isoformat() if value.tzinfo is None else value.isoformat()
        result[key] = value
    return result


def ok(entity, message="Operation completed successfully"):
    return {"success": True, "message": message, "data": serialize(entity) if entity is not None else {}}


def page_params(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    return page, page_size


def listing(db, stmt, model, page=1, size=20):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    return {"success": True, "data": [serialize(row) for row in rows],
            "pagination": {"page": page, "page_size": size, "total": total, "total_pages": ceil(total / size)}}
