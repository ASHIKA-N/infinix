import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app import realtime
from app.api import menu_import
from app.api import chatbot
from app.api import (
    activity,
    admin,
    auth,
    feedback,
    menu,
    orders,
    payments,
    rewards,
    scheduling,
    tokens,
)
from app.core.config import get_settings
from app.core.exceptions import AppError, app_error_handler
from app.core.logging import configure_logging
from app.services.scheduler import lifespan

configure_logging()
settings = get_settings()
logger = logging.getLogger(__name__)

app = FastAPI(lifespan=lifespan, title=settings.app_name, version="1.0.0")
app.add_exception_handler(AppError, app_error_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(menu_import.router)
app.include_router(chatbot.router)
app.include_router(feedback.router)
app.include_router(rewards.router)
app.include_router(scheduling.router)
app.include_router(auth.router)
app.include_router(menu.router)
app.include_router(orders.router)
app.include_router(admin.router)
app.include_router(payments.router)
app.include_router(tokens.router)


app.include_router(activity.router)
app.include_router(realtime.router)
attempts = defaultdict(deque)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    err = exc.errors()[0]
    return JSONResponse(
        {"detail": str((err["loc"] or ["request"])[-1]) + ": " + err["msg"]}, 422
    )


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        {"detail": "Data changed or already exists. Refresh and retry."}, 409
    )


@app.middleware("http")
async def security(request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if origin and origin not in settings.origins:
            return JSONResponse({"detail": "Origin refused"}, 403)
        if (origin or request.cookies.get("trayline")) and request.headers.get(
            "x-trayline"
        ) != "1":
            return JSONResponse({"detail": "Missing request verification"}, 403)
        if request.url.path in (
            "/api/auth/login",
            "/api/auth/google",
            "/api/auth/register",
        ):
            if request.client:
                ip = request.client.host
                t = time.monotonic()
                if len(attempts) > 4096:
                    for host in list(attempts):
                        if attempts[host][-1] < t - 60:
                            del attempts[host]
                    if ip not in attempts and len(attempts) > 4096:
                        return JSONResponse({"detail": "Retry later"}, 429)
                bucket = attempts[ip]
                while bucket and bucket[0] < t - 60:
                    bucket.popleft()
                if len(bucket) >= (
                    15
                    if settings.production
                    else 100
                    if settings.app_env == "development"
                    else 1000
                ):
                    return JSONResponse(
                        {"detail": "Too many attempts. Wait a minute."}, 429
                    )
                bucket.append(t)
    result = await call_next(request)
    result.headers["Cache-Control"] = "no-store"
    return result


@app.middleware("http")
async def log_request(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled request error",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
            },
        )
        return JSONResponse(
            status_code=500, content={"detail": "Internal server error"}
        )

    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "HTTP request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "event": "http_request",
        },
    )
    return response


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
