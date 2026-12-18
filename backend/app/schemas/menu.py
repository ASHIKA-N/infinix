from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Extra(BaseModel):
    stock: int | None = Field(default=None, ge=0, le=100000)
    prep_minutes: int = Field(default=5, ge=1, le=180)
    image_url: str | None = Field(
        default=None, pattern=r"^https://[^\s]+$", max_length=1024
    )
    diet: Literal["Veg", "Non-veg"] | None = None
    archived: bool = False


class MenuItemCreate(Extra):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    category: str = Field(min_length=1, max_length=80)
    is_available: bool = True


class MenuItemUpdate(Extra):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    is_available: bool | None = None


class AvailabilityUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    is_available: bool


class MenuItemResponse(Extra):
    rating: float | None = None
    rating_count: int = 0
    ordered: int = 0
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    price: Decimal
    category: str
    is_available: bool
