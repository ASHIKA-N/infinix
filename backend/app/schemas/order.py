from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderItemRequest(BaseModel):
    expected_price: Decimal | None = None
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=20)


class OrderCreate(BaseModel):
    method: Literal["UPI", "COUNTER"] = "UPI"
    key: str | None = Field(default=None, min_length=8, max_length=80)
    items: list[OrderItemRequest] = Field(min_length=1, max_length=20)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    menu_item_id: int
    available: bool
    item_name: str | None = None
    quantity: int
    unit_price: Decimal
    subtotal: Decimal


class TimestampResponse(BaseModel):
    @field_validator("created_at", "updated_at", check_fields=False)
    @classmethod
    def utc_timestamp(cls, value):
        # SQLite returns naive UTC values even for timezone-aware columns.
        return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


class OrderResponse(TimestampResponse):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    customer_name: str
    customer_email: str
    method: str
    rejection_reason: str | None
    queue: dict | None
    service_date: str | None
    history: list[dict]
    total_amount: Decimal
    status: str
    payment_id: int | None = None
    payment_status: str | None = None
    token_code: str | None = None
    transaction_reference: str | None = None
    created_at: datetime | None = None
    items: list[OrderItemResponse] = []


class OrderStatusUpdate(BaseModel):
    status: str

    reason: str | None = Field(default=None, max_length=300)
