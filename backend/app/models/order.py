from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import OrderStatus

if TYPE_CHECKING:
    from app.models.digital_token import DigitalToken
    from app.models.menu_item import MenuItem
    from app.models.operations import History
    from app.models.payment import Payment
    from app.models.user import User


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    __table_args__ = (
        CheckConstraint(
            "total_amount>=0 AND reward_discount_amount>=0 AND subtotal_amount>=reward_discount_amount",
            name="ck_order_money",
        ),
        CheckConstraint("order_type IN ('ASAP','SCHEDULED')", name="ck_order_type"),
    )
    subtotal_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        default=lambda context: context.get_current_parameters()["total_amount"],
        server_default="0",
    )
    reward_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=0, server_default="0"
    )
    allocations = relationship("Allocation", lazy="selectin", order_by="Allocation.id")
    feedback = relationship("Feedback", lazy="selectin", uselist=False)
    order_type: Mapped[str] = mapped_column(default="ASAP", server_default="ASAP")
    order_signature: Mapped[str | None]
    schedule_risk: Mapped[bool] = mapped_column(default=False, server_default="0")
    scheduled_pickup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    kitchen_release_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    hold_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    proposed_pickup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus),
        default=OrderStatus.PENDING_APPROVAL,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    method: Mapped[str] = mapped_column(default="UPI", server_default="UPI")
    checkout_key: Mapped[str | None] = mapped_column(unique=True, index=True)
    rejection_reason: Mapped[str | None]
    history: Mapped[list["History"]] = relationship(
        order_by="History.id", back_populates="order", lazy="selectin"
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    preparing_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    ready_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    collected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=False
    )
    queue_entered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    user: Mapped["User"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="order", order_by="Payment.id"
    )
    token: Mapped["DigitalToken | None"] = relationship(
        back_populates="order", uselist=False
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id"), index=True, nullable=False
    )
    menu_item_id: Mapped[int] = mapped_column(
        ForeignKey("menu_items.id"), index=True, nullable=False
    )
    name_snapshot: Mapped[str | None]
    reserved: Mapped[bool] = mapped_column(default=False, server_default="0")
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    order: Mapped[Order] = relationship(back_populates="items")
    menu_item: Mapped["MenuItem"] = relationship(back_populates="order_items")
