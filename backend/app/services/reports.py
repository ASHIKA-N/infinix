from collections import Counter
from datetime import datetime, time, timedelta
from statistics import mean

from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.models.benefits import Claim, Coupon, Entry, Feedback, Review
from app.models.menu_item import MenuItem
from app.models.operations import now, utc
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.services.queue_service import zone


def bounds(start, end):
    if end < start or (end - start).days > 365:
        raise AppError("Select a range of 1 to 366 days", 422)
    return (
        datetime.combine(start, time(), zone).astimezone(now().tzinfo),
        datetime.combine(end + timedelta(days=1), time(), zone).astimezone(
            now().tzinfo
        ),
    )


def revenue(db, a, b):
    return {
        m: str(total)
        for m, total in db.execute(
            select(Payment.payment_method, func.sum(Payment.amount))
            .where(
                Payment.status == "SUCCESS",
                (Payment.payment_method == "COUNTER")
                | Payment.reviewed_at.is_not(None),
                func.coalesce(Payment.reviewed_at, Payment.created_at) >= a,
                func.coalesce(Payment.reviewed_at, Payment.created_at) < b,
            )
            .group_by(Payment.payment_method)
        )
    }


def summary(db):
    day = now().astimezone(zone).date()
    a, b = bounds(day, day)
    counts = dict(
        db.execute(select(Order.status, func.count()).group_by(Order.status)).all()
    )
    total = db.scalar(select(func.count(MenuItem.id)).where(~MenuItem.archived))
    available = db.scalar(
        select(func.count(MenuItem.id)).where(
            ~MenuItem.archived,
            MenuItem.is_available,
            MenuItem.stock.is_distinct_from(0),
        )
    )
    waiting = db.scalar(
        select(func.count(Order.id)).where(
            Order.status == "APPROVED",
            Order.queue_entered_at.is_(None),
            ~Order.token.has(),
        )
    )
    completed = db.scalar(
        select(func.count(Order.id)).where(
            Order.collected_at >= a, Order.collected_at < b
        )
    )
    return dict(
        total_orders=sum(counts.values()),
        placed_orders=counts.get("PENDING_APPROVAL", 0),
        awaiting_payment=waiting,
        queued=db.scalar(
            select(func.count(Order.id)).where(
                Order.status == "APPROVED", Order.queue_entered_at.is_not(None)
            )
        ),
        preparing_orders=counts.get("PREPARING", 0),
        ready_orders=counts.get("READY", 0),
        collected_orders=counts.get("COLLECTED", 0),
        completed_today=completed,
        cancelled_orders=counts.get("CANCELLED", 0),
        rejected=counts.get("REJECTED", 0),
        available_menu_items=available,
        unavailable_menu_items=total - available,
        total_menu_items=total,
        today=day,
        revenue=revenue(db, a, b),
    )


def reports(db, start, end):
    a, b = bounds(start, end)
    orders = db.execute(
        select(
            Order.status,
            Order.created_at,
            Order.approved_at,
            Order.preparing_at,
            Order.ready_at,
            Order.collected_at,
            Order.subtotal_amount,
            Order.reward_discount_amount,
            Order.total_amount,
            Order.scheduled_pickup_at,
            Order.kitchen_release_at,
            Order.released_at,
            Order.schedule_risk,
        ).where(Order.created_at >= a, Order.created_at < b)
    ).all()

    def avg(i, j):
        times = [
            (utc(o[j]) - utc(o[i])).total_seconds() / 60
            for o in orders
            if o[j] and o[i] and o[j] >= o[i]
        ]
        return round(mean(times), 1) if times else None

    popular = db.execute(
        select(OrderItem.name_snapshot, func.sum(OrderItem.quantity))
        .join(Order)
        .where(Order.status == "COLLECTED", Order.created_at >= a, Order.created_at < b)
        .group_by(OrderItem.name_snapshot)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(10)
    )
    scheduled = [o for o in orders if o.scheduled_pickup_at]
    completed = [o for o in orders if o.status == "COLLECTED"]
    deltas = [
        (utc(o.ready_at) - utc(o.scheduled_pickup_at)).total_seconds() / 60
        for o in scheduled
        if o.ready_at
    ]
    claims = db.execute(
        select(Claim.status, Claim.submitted, Claim.reviewed).where(
            Claim.submitted >= a, Claim.submitted < b
        )
    ).all()
    delays = [
        (utc(c.reviewed) - utc(c.submitted)).total_seconds() / 3600
        for c in claims
        if c.reviewed
    ]
    issued = dict(
        db.execute(
            select(Coupon.source, func.sum(Coupon.amount))
            .where(Coupon.issued >= a, Coupon.issued < b)
            .group_by(Coupon.source)
        ).all()
    )
    ledger = dict(
        db.execute(
            select(Entry.kind, func.sum(Entry.amount))
            .where(Entry.at >= a, Entry.at < b)
            .group_by(Entry.kind)
        ).all()
    )
    count, score = db.execute(
        select(func.count(Feedback.id), func.avg(Feedback.overall))
        .join(Order)
        .where(Order.created_at >= a, Order.created_at < b)
    ).one()
    food = db.scalar(
        select(func.avg(Review.stars))
        .join(Feedback)
        .join(Order, Feedback.order_id == Order.id)
        .where(Order.created_at >= a, Order.created_at < b)
    )
    return dict(
        amounts={
            "Submitted gross": sum(o.subtotal_amount for o in orders),
            "Collected gross": sum(o.subtotal_amount for o in completed),
            "Collected discounts": sum(o.reward_discount_amount for o in completed),
            "Collected net": sum(o.total_amount for o in completed),
            "Reward-only collections": sum(o.total_amount == 0 for o in completed),
        },
        rewards={
            "Achievement issued": issued.get("ACHIEVEMENT", 0),
            "Feedback issued": issued.get("FEEDBACK", 0),
            "Redeemed": ledger.get("REDEEM", 0) - ledger.get("RESTORE", 0),
            "Expired": ledger.get("EXPIRE", 0),
            "Revoked": ledger.get("REVOKE", 0),
        },
        applications={
            **Counter(c.status for c in claims),
            "Mean review hours": round(mean(delays), 2) if delays else None,
        },
        feedback={
            "Responses": count,
            "Response rate (%)": round(100 * count / len(completed), 1)
            if completed
            else None,
            "Average overall": round(score, 2) if score else None,
            "Mean dish rating": round(food, 2) if food else None,
        },
        scheduled={
            "Submitted": len(scheduled),
            "Collected": sum(o.status == "COLLECTED" for o in scheduled),
            "Cancelled": sum(o.status == "CANCELLED" for o in scheduled),
            "At risk": sum(o.schedule_risk for o in scheduled),
            "Late releases": sum(
                bool(
                    o.released_at
                    and utc(o.released_at)
                    > utc(o.kitchen_release_at) + timedelta(minutes=1)
                )
                for o in scheduled
            ),
            "Ready by pickup": sum(x <= 0 for x in deltas),
            "Mean minutes after target": round(mean(deltas), 1) if deltas else None,
        },
        slots=dict(
            Counter(
                utc(o.scheduled_pickup_at).astimezone(zone).strftime("%H:%M")
                for o in scheduled
            ).most_common()
        ),
        total=len(orders),
        statuses=Counter(o.status for o in orders),
        payments=revenue(db, a, b),
        minutes={
            "Approval": avg(1, 2),
            "Preparation": avg(3, 4),
            "Completion": avg(1, 5),
        },
        hours=dict(
            Counter(
                utc(o.created_at).astimezone(zone).strftime("%H:00") for o in orders
            ).most_common()
        ),
        popular=dict(popular.all()),
    )
