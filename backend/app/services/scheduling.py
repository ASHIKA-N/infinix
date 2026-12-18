from datetime import UTC, datetime, time, timedelta
from math import ceil

from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.models.operations import History, now, utc
from app.models.order import Order
from app.realtime import notify, send
from app.services.policy import rules
from app.services.queue_service import options, zone


def allowed(cfg, point):
    h = point.strftime("%H:%M")
    return (
        cfg.opens <= h < cfg.closes
        if cfg.opens < cfg.closes
        else h >= cfg.opens or h < cfg.closes
    )


def slots(db, work, exclude=0, lock=False):
    policy = rules(db, lock)
    cfg = options(db)
    if not policy.scheduling or cfg.paused:
        return []
    t = now().astimezone(UTC)
    start = datetime.combine(t.astimezone(zone).date(), time(), zone)
    stop = start + timedelta(days=policy.horizon_days + 1)
    current = dict(
        db.execute(
            select(Order.scheduled_pickup_at, func.count())
            .where(
                Order.scheduled_pickup_at.between(t, stop.astimezone(UTC)),
                Order.id != exclude,
                Order.status.notin_(["CANCELLED", "REJECTED"]),
            )
            .group_by(Order.scheduled_pickup_at)
        ).all()
    )
    used = {utc(k): v for k, v in current.items()}
    result = []
    point = start
    while point < stop:
        pickup = point.astimezone(UTC)
        n = used.get(pickup, 0)
        lead = max(policy.buffer_minutes, ceil((work + n * 5) / cfg.capacity))
        release = pickup - timedelta(minutes=lead)
        local = release.astimezone(zone)
        same_service = cfg.opens == cfg.closes or (
            local.date() - timedelta(days=int(local.strftime("%H:%M") < cfg.opens))
            == point.date() - timedelta(days=int(point.strftime("%H:%M") < cfg.opens))
        )
        if (
            pickup >= t + timedelta(minutes=policy.lead_minutes)
            and release > t
            and allowed(cfg, point)
            and allowed(cfg, local)
            and same_service
            and point.strftime("%Y-%m-%dT%H:%M") not in policy.blocked
        ):
            result.append(
                dict(
                    pickup=pickup,
                    release=release,
                    remaining=max(0, policy.slot_capacity - n),
                )
            )
        point += timedelta(minutes=policy.slot_minutes)
    return result


def validate(db, o, pickup):
    if not pickup or not pickup.tzinfo:
        raise AppError("Choose a pickup time with a timezone", 422)
    work = sum(i.quantity * i.menu_item.prep_minutes for i in o.items)
    for s in slots(db, work, o.id or 0, True):
        if s["pickup"] == pickup and s["remaining"]:
            return s
    raise AppError("Pickup unavailable or full. Choose another time.", 409)


def book(db, o, pickup):
    slot = validate(db, o, pickup)
    o.scheduled_pickup_at = slot["pickup"]
    o.kitchen_release_at = slot["release"]
    o.proposed_pickup_at = None
    o.schedule_risk = False
    send(db, "PICKUP_SLOT_UPDATED")


def settled(o):
    return (
        o.total_amount == 0
        and o.reward_discount_amount > 0
        and o.approved_at is not None
    ) or any(p.status == "SUCCESS" for p in o.payments)


def eligible(o):
    return o.status == "APPROVED" and (o.method == "COUNTER" or settled(o))


def expired(o):
    return o.hold_until and utc(o.hold_until) <= now()


def audit(db, o, actor, reason):
    db.add(
        History(
            order_id=o.id,
            actor_id=actor,
            before=o.status,
            status=o.status,
            reason=reason,
        )
    )


def release(db, o, actor=None, at=None):
    t = at or now()
    if (
        not eligible(o)
        or not o.token
        or o.token.status != "ACTIVE"
        or o.queue_entered_at
    ):
        return False
    if o.kitchen_release_at:
        if not actor and utc(o.kitchen_release_at) > t:
            return False
        if utc(o.scheduled_pickup_at) <= t:
            if not o.schedule_risk:
                o.schedule_risk = True
                notify(
                    db,
                    o,
                    "SCHEDULED_ORDER_OVERDUE",
                    "Pickup overdue. Arrange another time with staff.",
                )
            return False
        if t > utc(o.kitchen_release_at) + timedelta(minutes=1):
            o.schedule_risk = True
        audit(
            db,
            o,
            actor,
            "Early kitchen release" if actor else "Scheduled kitchen release",
        )
        notify(
            db,
            o,
            "SCHEDULED_ORDER_RELEASED",
            "Kitchen queue entered"
            + (". Pickup may be delayed" if o.schedule_risk else ""),
        )
    o.queue_entered_at = t
    o.released_at = t
    send(db, "QUEUE_UPDATED")
    db.flush()
    return True
