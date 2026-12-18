import secrets
import time

from google.auth.transport.requests import Request
from google.oauth2 import id_token
from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.user import User
from app.services.auth_service import (
    check_domain,
    hash_password,
    settings,
    verify_password,
)


def google_login(db, data):
    client = settings.google_client_id
    if not client or client.startswith("your_"):
        raise AppError("Google sign-in is not configured", 503)
    try:
        info = id_token.verify_oauth2_token(data.credential, Request(), client)
        email = info["email"].strip().lower()
        sub = info["sub"]
        if (
            not sub
            or not email
            or info["email_verified"] is not True
            or info["exp"] <= time.time()
            or info["aud"] != client
            or info["iss"] not in ("accounts.google.com", "https://accounts.google.com")
        ):
            raise ValueError()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise AppError("Google identity could not be verified", 401)
    except Exception:
        raise AppError("Google verification unavailable. Retry shortly.", 503)
    user = db.scalar(select(User).where(User.google_sub == sub))
    owner = db.scalar(select(User).where(User.email == email))
    if not user and owner:
        if (
            owner.google_sub
            or (settings.production and owner.role == "ADMIN")
            or not data.link_password
            or not verify_password(data.link_password, owner.password_hash)
        ):
            raise AppError("Confirm the existing account password to link Google", 409)
        user = owner
    if owner and user != owner:
        raise AppError("Email already registered", 409)
    if not user:
        user = User(role="STUDENT", password_hash=hash_password(secrets.token_hex(32)))
        db.add(user)
    if user.role == "STUDENT":
        check_domain(email)
    user.google_sub = sub
    user.email = email
    user.name = (info.get("name") or email.split("@")[0])[:120]
    user.picture = (
        info.get("picture") if str(info.get("picture")).startswith("https://") else None
    )
    db.flush()
    return user
