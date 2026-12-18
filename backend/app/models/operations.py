from datetime import UTC, date, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def now():
    return datetime.now(UTC)


def utc(value):
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


class LoginSession(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class History(Base):
    __tablename__ = "order_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    order = relationship("Order", back_populates="history")
    before: Mapped[str | None]
    status: Mapped[str]
    reason: Mapped[str | None]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Counter(Base):
    __tablename__ = "daily_token_counters"
    day: Mapped[date] = mapped_column(primary_key=True)
    number: Mapped[int]


class Notice(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    route: Mapped[str | None]
    message: Mapped[str]
    read: Mapped[bool] = mapped_column(default=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Canteen(Base):
    __tablename__ = "canteen_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    opens: Mapped[str]
    closes: Mapped[str]
    paused: Mapped[bool]
    capacity: Mapped[int]
    upi: Mapped[bool]
    counter: Mapped[bool]
