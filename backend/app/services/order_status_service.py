from sqlalchemy import select, update

from app.core.exceptions import AppError
from app.models.menu_item import MenuItem
from app.models.operations import History, now
from app.models.order import Order
from app.models.order_status import VALID_TRANSITIONS
from app.realtime import notify, send
from app.repositories.order_repository import OrderRepository
from app.services.rewards import finish
from app.services.scheduling import expired, settled
from app.services.token_service import enqueue


def paid(order):
    return settled(order)


def lock_order(db, oid):
    # Acquire a write lock before reading the current lifecycle, including on SQLite.
    if not db.execute(
        update(Order).where(Order.id == oid).values(updated_at=Order.updated_at)
    ).rowcount:
        raise AppError("Order not found", 404)
    db.expire_all()
    return OrderRepository(db).get_by_id(oid)


def record(db, o, actor, before=None, reason=None):
    db.add(
        History(
            order=o,
            actor_id=actor.id if actor else None,
            before=before,
            status=o.status,
            reason=reason,
        )
    )
    label = "Awaiting approval" if not before else o.status.replace("_", " ").title()
    if o.status == "APPROVED" and not o.token:
        label += ". Payment required"
    notify(
        db,
        o,
        "ORDER_" + (o.status if before else "CREATED"),
        label + (": " + reason if reason else ""),
    )
    db.flush()


def reserve(db, o):
    for line in sorted(o.items, key=lambda x: x.menu_item_id):
        item = db.scalar(
            select(MenuItem)
            .where(MenuItem.id == line.menu_item_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            item.archived
            or not item.is_available
            or (item.stock is not None and item.stock < line.quantity)
        ):
            raise AppError(f"{item.name} unavailable or insufficient stock", 409)
        if item.stock is not None:
            item.stock -= line.quantity
            line.reserved = True
            send(db, "AVAILABILITY_UPDATED")


def transition(db, oid, actor, target, reason=None):
    o = lock_order(db, oid)
    old = o.status
    if (
        actor
        and actor.role != "ADMIN"
        and (
            actor.id != o.user_id
            or target != "CANCELLED"
            or old == "APPROVED"
            and paid(o)
            and o.total_amount > 0
        )
    ):
        raise AppError("Forbidden", 403)
    if target not in VALID_TRANSITIONS.get(old, ()):
        raise AppError(f"Cannot move {old} to {target}", 409)
    if target == "REJECTED" and not (reason or "").strip():
        raise AppError("Enter a rejection reason", 422)
    if target == "APPROVED":
        if expired(o):
            raise AppError("Reservation expired. Request a new checkout.", 409)
        o.status = target
        o.approved_at = now()
        reserve(db, o)
        if o.method == "COUNTER" or paid(o):
            enqueue(db, o)
        else:
            send(db, "PAYMENT_REQUIRED", o)
    if target == "PREPARING" and not o.queue_entered_at:
        raise AppError("Awaiting payment", 409)
    if target == "COLLECTED":
        if not paid(o) or not o.token or o.token.status != "ACTIVE":
            raise AppError("An active token and confirmed payment are required", 409)
        o.token.status = "REDEEMED"
        o.token.redeemed_at = now()
    if target == "CANCELLED":
        if any(
            p.status in ("PENDING", "SUCCESS")
            and (p.transaction_reference or "").isdigit()
            for p in o.payments
        ):
            raise AppError(
                "Payment submitted. Resolve with staff before cancellation.", 409
            )
        if o.token:
            o.token.status = "CANCELLED"
        for line in sorted(o.items, key=lambda x: x.menu_item_id):
            if line.reserved:
                db.execute(
                    update(MenuItem)
                    .where(MenuItem.id == line.menu_item_id)
                    .values(stock=MenuItem.stock + line.quantity)
                )
                line.reserved = False
                send(db, "AVAILABILITY_UPDATED")
    if target in ("CANCELLED", "REJECTED"):
        o.hold_until = None
        finish(db, o, False, actor.id if actor else None)
        if o.scheduled_pickup_at:
            send(db, "PICKUP_SLOT_UPDATED")
    if target == "REJECTED":
        o.rejection_reason = reason.strip()
    o.status = target
    setattr(o, target.lower() + "_at", now())
    record(db, o, actor, old, reason)
    send(db, "QUEUE_UPDATED")
    return o
