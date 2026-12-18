from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.order import OrderItem


class MenuItem(Base):
    __table_args__ = (
        CheckConstraint("stock IS NULL OR stock >= 0", name="ck_stock_nonnegative"),
    )
    __tablename__ = "menu_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(
        String(120), unique=True, index=True, nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="menu_item")

    image_url: Mapped[str | None]
    diet: Mapped[str | None]
    prep_minutes: Mapped[int] = mapped_column(default=5, server_default="5")
    stock: Mapped[int | None]
    archived: Mapped[bool] = mapped_column(default=False, server_default="0")
