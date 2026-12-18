from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, relationship
from sqlalchemy.orm import mapped_column as col

from app.db.base import Base
from app.models.operations import now

money = Numeric(12, 2)
stamp = DateTime(timezone=True)


class Policy(Base):
    __tablename__ = "reward_settings"
    id: Mapped[int] = col(primary_key=True)
    data: Mapped[dict] = col(JSON)


class Claim(Base):
    __tablename__ = "achievement_submissions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING_VERIFICATION','RESUBMISSION_REQUIRED','APPROVED','REJECTED','WITHDRAWN')"
        ),
    )
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    user = relationship("User", foreign_keys=[user_id], lazy="joined")
    title: Mapped[str]
    category: Mapped[str]
    activity_date: Mapped[date]
    description: Mapped[str]
    extra: Mapped[str]
    fingerprint: Mapped[str] = col(unique=True)
    status: Mapped[str] = col(default="PENDING_VERIFICATION", index=True)
    submitted: Mapped[datetime] = col(stamp, default=now, index=True)
    reviewed: Mapped[datetime | None] = col(stamp)
    reviewer: Mapped[int | None] = col(ForeignKey("users.id"))
    notes: Mapped[str] = col(default="")
    audit: Mapped[list] = col(JSON, default=list)
    documents = relationship("Document", lazy="selectin")
    coupon = relationship("Coupon", uselist=False, lazy="selectin")


class Document(Base):
    __tablename__ = "achievement_documents"
    id: Mapped[int] = col(primary_key=True)
    claim_id: Mapped[int] = col(ForeignKey("achievement_submissions.id"), index=True)
    filename: Mapped[str]
    storage_key: Mapped[str] = col(unique=True)
    mime: Mapped[str]
    size: Mapped[int]
    digest: Mapped[str] = col(index=True)
    current: Mapped[bool] = col(default=True)


class Feedback(Base):
    __tablename__ = "order_feedback"
    __table_args__ = tuple(
        CheckConstraint(f"{field} BETWEEN 1 AND 5")
        for field in ("overall", "food", "service", "wait")
    )
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    order_id: Mapped[int] = col(ForeignKey("orders.id"), unique=True)
    overall: Mapped[int]
    food: Mapped[int | None]
    service: Mapped[int | None]
    wait: Mapped[int | None]
    comment: Mapped[str]
    created: Mapped[datetime] = col(stamp, default=now, index=True)
    updated: Mapped[datetime] = col(stamp, default=now, onupdate=now)
    reviews = relationship("Review", lazy="selectin")
    coupon = relationship("Coupon", uselist=False, lazy="selectin")


class Review(Base):
    __tablename__ = "food_reviews"
    __table_args__ = (CheckConstraint("stars BETWEEN 1 AND 5"),)
    id: Mapped[int] = col(primary_key=True)
    feedback_id: Mapped[int] = col(ForeignKey("order_feedback.id"), index=True)
    line_id: Mapped[int] = col(ForeignKey("order_items.id"), unique=True)
    menu_id: Mapped[int] = col(ForeignKey("menu_items.id"), index=True)
    name: Mapped[str]
    stars: Mapped[int]
    comment: Mapped[str]


class Coupon(Base):
    __tablename__ = "reward_coupons"
    __table_args__ = (
        CheckConstraint(
            "amount > 0 AND remaining >= reserved AND reserved >= 0 AND remaining <= amount"
        ),
        CheckConstraint(
            "source IN ('ACHIEVEMENT','FEEDBACK','ADMIN_ADJUSTMENT','PROMOTIONAL')"
        ),
    )
    id: Mapped[int] = col(primary_key=True)
    public_id: Mapped[str] = col(unique=True, default=lambda: uuid4().hex)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    source: Mapped[str] = col(index=True)
    claim_id: Mapped[int | None] = col(
        ForeignKey("achievement_submissions.id"), unique=True
    )
    feedback_id: Mapped[int | None] = col(ForeignKey("order_feedback.id"), unique=True)
    reviewer: Mapped[int | None] = col(ForeignKey("users.id"))
    amount: Mapped[Decimal] = col(money)
    remaining: Mapped[Decimal] = col(money)
    reserved: Mapped[Decimal] = col(money, default=0)
    issued: Mapped[datetime] = col(stamp, default=now, index=True)
    expires: Mapped[datetime] = col(stamp, index=True)
    reason: Mapped[str | None]
    reminders: Mapped[list] = col(JSON, default=list)
    next_check: Mapped[datetime | None] = col(stamp, index=True)


class Entry(Base):
    __tablename__ = "reward_transactions"
    __table_args__ = (
        CheckConstraint("amount > 0"),
        CheckConstraint(
            "kind IN ('CREDIT','RESERVE','RELEASE','REDEEM','EXPIRE','REVOKE','RESTORE')"
        ),
    )
    id: Mapped[int] = col(primary_key=True)
    coupon_id: Mapped[int] = col(ForeignKey("reward_coupons.id"), index=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    actor_id: Mapped[int | None] = col(ForeignKey("users.id"))
    order_id: Mapped[int | None] = col(ForeignKey("orders.id"), index=True)
    kind: Mapped[str]
    reason: Mapped[str]
    amount: Mapped[Decimal] = col(money)
    at: Mapped[datetime] = col(stamp, default=now, index=True)


class Allocation(Base):
    __tablename__ = "order_reward_redemptions"
    __table_args__ = (
        UniqueConstraint("order_id", "coupon_id"),
        CheckConstraint(
            "amount > 0 AND state IN ('RESERVED','REDEEMED','RELEASED','RESTORED')"
        ),
    )
    id: Mapped[int] = col(primary_key=True)
    order_id: Mapped[int] = col(ForeignKey("orders.id"), index=True)
    coupon_id: Mapped[int] = col(ForeignKey("reward_coupons.id"), index=True)
    coupon = relationship("Coupon", lazy="joined")
    state: Mapped[str] = col(default="RESERVED")
    amount: Mapped[Decimal] = col(money)
