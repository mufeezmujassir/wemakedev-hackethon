"""Public errors contain no implementation details."""
import uuid

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError


class DomainError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


def error(request: Request, status: int, code: str, message: str, details=None):
    return JSONResponse(status_code=status, content={
        "success": False, "error": {"code": code, "message": message, "details": details or []},
        "correlation_id": getattr(request.state, "correlation_id", str(uuid.uuid4())),
    })


def install_handlers(app):
    @app.exception_handler(DomainError)
    async def domain(request, exc):
        return error(request, exc.status, exc.code, exc.message)

    @app.exception_handler(HTTPException)
    async def http(request, exc):
        return error(request, exc.status_code, "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        details = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return error(request, 422, "VALIDATION_ERROR", "Invalid request", details)

    @app.exception_handler(IntegrityError)
    async def integrity(request, exc):
        return error(request, 409, "CONFLICT", "Resource conflicts with existing data")

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        return error(request, 500, "INTERNAL_ERROR", "Internal server error")
