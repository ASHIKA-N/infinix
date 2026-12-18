from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg
from sqlalchemy.dialects.sqlite import insert as sqlite

from app.models.benefits import Policy
from app.models.operations import Notice
from app.models.user import User


class Rules(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    categories: list[str] = [
        "NSS volunteering",
        "Community service",
        "Environmental activities",
        "Event volunteering",
        "Academic achievements",
        "Technical competitions",
        "Hackathon achievements",
        "Sports achievements",
        "Cultural activities",
        "Other approved activities",
    ]
    achievement_days: int = Field(90, ge=1, le=3650)
    feedback_days: int = Field(30, ge=1, le=3650)
    special_days: int = Field(90, ge=1, le=3650)
    feedback_amount: Decimal = Field(Decimal("0.30"), gt=0, le=1000, decimal_places=2)
    maximum_reward: Decimal = Field(Decimal("1000"), gt=0, le=1000000, decimal_places=2)
    reminder_days: list[int] = [7, 1]
    partial: bool = True
    combined: bool = True
    hold_minutes: int = Field(30, ge=1, le=1440)
    achievements: bool = True
    feedback_rewards: bool = True
    scheduling: bool = True
    slot_minutes: int = Field(15, ge=5, le=120)
    slot_capacity: int = Field(10, ge=1, le=500)
    buffer_minutes: int = Field(20, ge=1, le=720)
    horizon_days: int = Field(0, ge=0, le=30)
    lead_minutes: int = Field(25, ge=1, le=1440)
    scheduled_counter: bool = False
    blocked: list[str] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def valid(self):
        if (
            not self.categories
            or len(self.categories) > 60
            or any(not 2 <= len(c) <= 80 for c in self.categories)
            or len(self.categories) != len(set(self.categories))
        ):
            raise ValueError("Choose distinct category names")
        if len(self.reminder_days) > 10 or any(
            d < 1 or d > 365 for d in self.reminder_days
        ):
            raise ValueError("Use reminder days between 1 and 365")
        if 1440 % self.slot_minutes:
            raise ValueError("Slot interval must divide a day evenly")
        for x in self.blocked:
            datetime.strptime(x, "%Y-%m-%dT%H:%M")
        return self


def rules(db, lock=False):
    if lock:
        insert = sqlite if db.get_bind().dialect.name == "sqlite" else pg
        # Serialize capacity checks, even when the slot has no orders yet.
        db.execute(
            insert(Policy)
            .values(id=1, data={})
            .on_conflict_do_update(index_elements=[Policy.id], set_={"id": 1})
        )
    row = db.get(Policy, 1, populate_existing=lock)
    return Rules(**(row.data if row else {}))


def alert(db, uid, kind, message, route, staff=None):
    if route:
        db.add(Notice(user_id=uid, message=message, route=route))
    if staff:
        for admin in db.scalars(select(User.id).where(User.role == "ADMIN")):
            db.add(Notice(user_id=admin, message=message, route=staff))
    db.info.setdefault("events", set()).add((kind, uid, None))
