from fastapi import APIRouter, Depends
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import check_ready, get_db
from app.core.exceptions import DomainError

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "healthy", "service": "promisegate-backend"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        check_ready(db)
    except SQLAlchemyError:
        raise DomainError("DATABASE_UNAVAILABLE", "Database unavailable", 503) from None
    return {"status": "ready"}
