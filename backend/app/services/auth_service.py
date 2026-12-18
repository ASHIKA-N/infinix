import hashlib
import hmac
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.operations import LoginSession, now, utc
from app.models.user import User
from app.repositories.user_repository import UserRepository

settings = get_settings()
hasher = PasswordHasher()
hash_password = hasher.hash
dummy = hash_password(secrets.token_hex())
key = settings.session_secret or secrets.token_hex(32)


def verify_password(password, encoded):
    # Upgrade the previous salted PBKDF2 hashes on successful local login.
    if ":" in encoded:
        salt, value = encoded.split(":", 1)
        return hmac.compare_digest(
            hashlib.pbkdf2_hmac(
                "sha256", password.encode(), salt.encode(), 100000
            ).hex(),
            value,
        )
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def check_domain(email):
    allowed = {
        d.strip().lower()
        for d in settings.allowed_student_email_domains.split(",")
        if d.strip()
    }
    if allowed and email.split("@")[-1] not in allowed:
        raise AppError("Use a supported university email address", 403)


def digest(token):
    return hmac.digest(key.encode(), token.encode(), "sha256").hex()


def issue(db, user):
    token = secrets.token_urlsafe(32)
    user.last_login = now()
    db.execute(delete(LoginSession).where(LoginSession.expires <= now()))
    db.add(
        LoginSession(
            digest=digest(token),
            user_id=user.id,
            expires=now() + timedelta(hours=settings.session_hours),
        )
    )
    db.flush()
    return token


def authenticate(db, token):
    session = db.get(LoginSession, digest(token)) if token else None
    if not session or utc(session.expires) <= now():
        raise AppError("Session expired. Sign in again.", 401)
    return db.get(User, session.user_id)


class AuthService:
    def __init__(self, users: UserRepository):
        self.users = users

    def login(self, email, password):
        user = self.users.get_by_email(email)
        if (
            not verify_password(password, user.password_hash if user else dummy)
            or not user
        ):
            raise AppError("Invalid email or password", 401)
        if user.role == "STUDENT":
            check_domain(email)
        if ":" in user.password_hash or hasher.check_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        return user

    def register_student(self, name, email, password):
        check_domain(email)
        if self.users.get_by_email(email):
            raise AppError("An account already exists for this email address", 409)
        return self.users.create(
            User(
                name=name,
                email=email,
                password_hash=hash_password(password),
                role="STUDENT",
            )
        )
