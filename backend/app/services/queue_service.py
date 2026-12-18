from math import ceil
from statistics import median
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models.operations import Canteen, now, utc
from app.models.order import Order, OrderItem

zone = ZoneInfo(get_settings().app_timezone)


class Options(BaseModel):
    model_config = {"str_strip_whitespace": True, "from_attributes": True}
    name: str = Field(default="Campus Canteen", min_length=1, max_length=80)
    opens: str = Field(default="00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    closes: str = Field(default="00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    paused: bool = False
    capacity: int = Field(default=2, ge=1, le=50)
    upi: bool = True
    counter: bool = True

    @model_validator(mode="after")
    def mode(self):
        if not (self.upi or self.counter):
            raise ValueError("Enable a payment option")
        return self


def options(db):
    row = db.get(Canteen, 1)
    return Options.model_validate(row) if row else Options()


def opened(cfg):
    t = now().astimezone(zone).strftime("%H:%M")
    a, b = cfg.opens, cfg.closes
    return not cfg.paused and (a <= t < b if a < b else t >= a or t < b)


def positions(db):
    active = db.scalars(
        select(Order)
        .where(
            Order.queue_entered_at.is_not(None),
            Order.status.in_(["APPROVED", "PREPARING"]),
        )
        .options(selectinload(Order.items).selectinload(OrderItem.menu_item))
        .order_by(Order.queue_entered_at, Order.id)
    ).all()
    if not active:
        return {}
    durations = [
        (utc(b) - utc(a)).total_seconds() / 60
        for a, b in db.execute(
            select(Order.preparing_at, Order.ready_at)
            .where(Order.ready_at.is_not(None), Order.preparing_at.is_not(None))
            .order_by(Order.ready_at.desc())
            .limit(50)
        )
    ]
    lanes = [0.0] * options(db).capacity
    result = {}
    for i, o in enumerate(active):
        work = sum(it.menu_item.prep_minutes * it.quantity for it in o.items)
        if len(durations) >= 5:
            work = max(work, median(durations))
        elapsed = (
            (now() - utc(o.preparing_at)).total_seconds() / 60 if o.preparing_at else 0
        )
        lane = lanes.index(min(lanes))
        lanes[lane] += max(1, work - elapsed)
        result[o.id] = {"position": i + 1, "ahead": i, "minutes": ceil(lanes[lane])}
    return result
