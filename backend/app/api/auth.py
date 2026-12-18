from fastapi import APIRouter, Depends, Request, Response

from app.api.dependencies import credential, get_current_user, get_db
from app.core.exceptions import AppError
from app.models.operations import LoginSession
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    GoogleRequest,
    LoginRequest,
    StudentRegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService, digest, issue, settings
from app.services.google_auth_service import google_login

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def session(db, user, request, response):
    previous = credential(request)
    if previous:
        existing = db.get(LoginSession, digest(previous))
        if existing:
            db.delete(existing)
    token = issue(db, user)
    response.headers["Cache-Control"] = "no-store"
    result = {"user": UserResponse.model_validate(user, from_attributes=True)}
    if request.headers.get("x-trayline") == "1":
        response.set_cookie(
            "trayline",
            token,
            max_age=settings.session_hours * 3600,
            secure=settings.production,
            httponly=True,
            samesite="lax",
        )
    else:
        result.update(access_token=token, token_type="bearer")
    return result


@router.post("/login")
def login(data: LoginRequest, request: Request, response: Response, db=Depends(get_db)):
    if settings.production:
        raise AppError("Use Google sign-in", 403)
    return session(
        db,
        AuthService(UserRepository(db)).login(data.email, data.password),
        request,
        response,
    )


@router.post("/register", status_code=201)
def register(
    data: StudentRegisterRequest,
    request: Request,
    response: Response,
    db=Depends(get_db),
):
    if settings.production:
        raise AppError("Use Google sign-in", 403)
    return session(
        db,
        AuthService(UserRepository(db)).register_student(
            data.name, data.email, data.password
        ),
        request,
        response,
    )


@router.post("/google")
def google(
    data: GoogleRequest, request: Request, response: Response, db=Depends(get_db)
):
    return session(db, google_login(db, data), request, response)


@router.get("/me", response_model=UserResponse)
def me(user=Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(get_db)):
    row = db.get(LoginSession, digest(credential(request) or ""))
    if row:
        db.delete(row)
    response.delete_cookie(
        "trayline", secure=settings.production, httponly=True, samesite="lax"
    )
