from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.dependencies import get_current_user, get_db, require_admin
from app.core.exceptions import AppError
from app.models.menu_item import MenuItem
from app.models.operations import now, utc
from app.models.order import Order, OrderItem
from app.realtime import notify
from app.schemas.order import OrderItemRequest
from app.services.order_service import serialize
from app.services.order_status_service import lock_order
from app.services.queue_service import positions
from app.services.reports import bounds
from app.services.scheduling import audit, book, expired, release, slots, validate, zone

router = APIRouter(prefix="/api", tags=["Pickup scheduling"])


class SlotSearch(BaseModel):
    items: list[OrderItemRequest] = Field(min_length=1, max_length=20)


@router.post("/pickup-slots")
def availability(data: SlotSearch, user=Depends(get_current_user), db=Depends(get_db)):
    items = {
        i.id: i
        for i in db.scalars(
            select(MenuItem).where(
                MenuItem.id.in_([line.menu_item_id for line in data.items])
            )
        )
    }
    if any(line.menu_item_id not in items for line in data.items):
        raise AppError("Update menu", 409)
    return slots(
        db, sum(items[i.menu_item_id].prep_minutes * i.quantity for i in data.items)
    )


@router.get("/admin/scheduled-orders")
def scheduled(
    offset: int = Query(0, ge=0),
    archive: bool = False,
    view: str = "",
    user=Depends(require_admin),
    db=Depends(get_db),
):
    q = (
        select(Order)
        .where(Order.order_type == "SCHEDULED")
        .options(
            selectinload(Order.user),
            selectinload(Order.token),
            selectinload(Order.payments),
            selectinload(Order.items).selectinload(OrderItem.menu_item),
        )
    )
    t = now()
    if view == "today":
        day = t.astimezone(zone).date()
        a, b = bounds(day, day)
        q = q.where(Order.scheduled_pickup_at >= a, Order.scheduled_pickup_at < b)
    elif view == "upcoming":
        q = q.where(Order.scheduled_pickup_at > t, Order.released_at.is_(None))
    elif view == "awaiting":
        q = q.where(Order.status == "APPROVED", ~Order.token.has())
    elif view == "confirmed":
        q = q.where(Order.token.has(), Order.released_at.is_(None))
    elif view == "released":
        q = q.where(Order.released_at.is_not(None))
    elif view == "risk":
        q = q.where(
            Order.schedule_risk
            | ((Order.kitchen_release_at <= t) & Order.released_at.is_(None))
        )
    if archive or view == "cancelled":
        q = q.where(Order.status == "CANCELLED").order_by(
            Order.scheduled_pickup_at.desc()
        )
    else:
        q = q.where(
            Order.status.notin_(["CANCELLED", "COLLECTED", "REJECTED"])
        ).order_by(Order.scheduled_pickup_at, Order.kitchen_release_at)
    queue = positions(db)
    return [serialize(o, queue, True) for o in db.scalars(q.offset(offset).limit(50))]


@router.post("/admin/orders/{oid}/release")
def early(oid: int, user=Depends(require_admin), db=Depends(get_db)):
    o = lock_order(db, oid)
    if not o.scheduled_pickup_at or not release(db, o, user.id):
        raise AppError("Cannot release this order", 409)
    return {"released": True}


class Change(BaseModel):
    pickup: AwareDatetime


@router.post("/orders/{oid}/reschedule")
def reschedule(
    oid: int, data: Change, user=Depends(get_current_user), db=Depends(get_db)
):
    o = lock_order(db, oid)
    if user.role != "ADMIN" and o.user_id != user.id:
        raise AppError("Forbidden", 403)
    if (
        not o.scheduled_pickup_at
        or o.status not in ("APPROVED", "PENDING_APPROVAL")
        or o.queue_entered_at
        or expired(o)
    ):
        raise AppError("Schedule can no longer change", 409)
    if o.token and data.pickup.astimezone(zone).date() != o.token.service_date:
        raise AppError("Keep the issued token on its original service date", 409)
    if user.role == "ADMIN":
        validate(db, o, data.pickup)
        o.proposed_pickup_at = data.pickup.astimezone(utc(o.scheduled_pickup_at).tzinfo)
        reason = "New time proposed. Student confirmation needed"
    else:
        before = utc(o.scheduled_pickup_at)
        book(db, o, data.pickup)
        reason = f"Pickup changed from {before.isoformat()} to {o.scheduled_pickup_at.isoformat()}"
    audit(db, o, user.id, reason)
    notify(db, o, "ORDER_RESCHEDULED", reason)
    return {"updated": True}
