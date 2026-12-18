from fastapi import Depends, Request

from app.core.exceptions import AppError
from app.db.session import get_db
from app.services.auth_service import authenticate


def credential(request: Request):
    auth = request.headers.get("authorization")
    if auth:
        parts = auth.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AppError("Unauthorized", 401)
        return parts[1]
    return request.cookies.get("trayline")


def get_current_user(request: Request, db=Depends(get_db)):
    return authenticate(db, credential(request))


def require_admin(user=Depends(get_current_user)):
    if user.role != "ADMIN":
        raise AppError("Forbidden", 403)
    return user


def student(user=Depends(get_current_user)):
    if user.role != "STUDENT":
        raise AppError("Forbidden", 403)
    return user
