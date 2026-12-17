"""Persistence queries shared by transactional workflow services."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Requirement, TestCase


def requirement_by_key(db: Session, key: str):
    return db.scalar(select(Requirement.id).where(Requirement.requirement_key == key))


def latest_requirement_version(db: Session, key: str) -> int:
    return db.scalar(select(func.max(Requirement.version)).where(Requirement.requirement_key == key)) or 0


def active_requirement(db: Session, key: str):
    return db.scalar(select(Requirement).where(Requirement.requirement_key == key, Requirement.status == "ACTIVE"))


def latest_test_version(db: Session, key: str) -> int:
    return db.scalar(select(func.max(TestCase.version)).where(TestCase.test_case_key == key)) or 0


def test_key_exists(db: Session, key: str) -> bool:
    return db.scalar(select(TestCase.id).where(TestCase.test_case_key == key)) is not None
