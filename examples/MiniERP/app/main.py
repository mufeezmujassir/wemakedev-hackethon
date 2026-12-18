from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routes import router
from .config import ALLOWED_ORIGINS
from .policies import MiniERPError

app = FastAPI(title="MiniERP", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=True, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"])


@app.exception_handler(MiniERPError)
async def domain_error(_request: Request, exc: MiniERPError):
    return JSONResponse(status_code=401 if str(exc).endswith("required") or "session" in str(exc).lower() else 400, content={"error": {"code": "BUSINESS_RULE_VIOLATION", "message": str(exc)}})


app.include_router(router)
