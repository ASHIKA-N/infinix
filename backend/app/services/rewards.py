from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select, update

from app.core.exceptions import AppError
from app.models.benefits import Allocation, Coupon, Entry
from app.models.operations import now, utc
from app.services.policy import alert, rules
from app.services.queue_service import zone

ZERO = Decimal("0.00")


def lock(db, model, key):
    if not db.execute(update(model).where(model.id == key).values(id=key)).rowcount:
        raise AppError("Record not found", 404)
    return db.get(model, key, populate_existing=True)


def log(db, c, kind, value, reason, order=None, actor=None):
    db.add(
        Entry(
            coupon_id=c.id,
            user_id=c.user_id,
            kind=kind,
            amount=value,
            reason=reason,
            order_id=order.id if order else None,
            actor_id=actor,
        )
    )
    db.info.setdefault("events", set()).add(("REWARD_" + kind, c.user_id, None))


def issue(db, uid, amount, days, claim=None, feedback=None, actor=None):
    source = "ACHIEVEMENT" if claim else "FEEDBACK"
    t = now()
    c = Coupon(
        user_id=uid,
        source=source,
        claim_id=claim,
        feedback_id=feedback,
        amount=amount,
        remaining=amount,
        issued=t,
        expires=t + timedelta(days=days),
        next_check=t,
        reviewer=actor,
    )
    db.add(c)
    db.flush()
    log(db, c, "CREDIT", amount, source, actor=actor)
    alert(
        db,
        uid,
        "REWARD_CREDITED",
        f"{source.title()} reward of INR {amount:.2f} credited",
        "rewards",
    )
    db.flush()
    return c


def usable(c, t):
    return c.remaining - c.reserved if not c.reason and utc(c.expires) > t else ZERO


def maintain(db, c, t, cfg):
    free = c.remaining - c.reserved
    c.next_check = None
    if not free or c.reason:
        return
    if utc(c.expires) <= t:
        c.remaining -= free
        log(db, c, "EXPIRE", free, "Validity ended")
        alert(
            db,
            c.user_id,
            "REWARD_EXPIRED",
            f"INR {free:.2f} in rewards expired",
            "rewards",
        )
        return
    c.next_check = utc(c.expires)
    for days in sorted(set(cfg.reminder_days)):
        due = utc(c.expires) - timedelta(days=days)
        if due > t:
            c.next_check = min(c.next_check, due)
        elif days not in c.reminders and utc(c.issued) <= due:
            c.reminders = [*c.reminders, days]
            if t < due + timedelta(days=1):
                alert(
                    db,
                    c.user_id,
                    "REWARD_EXPIRING",
                    f"INR {free:.2f} expires {utc(c.expires).astimezone(zone):%d %b %H:%M}",
                    "rewards",
                )


def plan(db, uid, amount, cfg, lock=False):
    parts = []
    t = now()
    left = amount
    query = (
        select(Coupon)
        .where(
            Coupon.user_id == uid,
            Coupon.expires > t,
            Coupon.reason.is_(None),
            Coupon.remaining > Coupon.reserved,
        )
        .order_by(Coupon.expires, Coupon.id)
    )
    rows = db.scalars(
        query.with_for_update().execution_options(populate_existing=True)
        if lock
        else query
    )
    for c in rows:
        free = usable(c, t)
        if not cfg.combined and free < left:
            continue
        if not cfg.partial and free > left:
            continue
        part = min(free, left)
        if part <= 0:
            continue
        parts.append((c, part))
        left -= part
        if not left:
            break
    if left:
        raise AppError(
            "Insufficient eligible rewards. Review the balance and redemption rules.",
            409,
        )
    return parts


def reserve(db, o, amount, cfg):
    if amount > o.subtotal_amount:
        raise AppError("Discount exceeds subtotal", 422)
    if not amount:
        return
    for c, part in plan(db, o.user_id, amount, cfg, True):
        c.reserved += part
        o.allocations.append(Allocation(coupon=c, amount=part))
        log(db, c, "RESERVE", part, "Checkout", o, o.user_id)
    db.flush()


def finish(db, o, commit, actor=None):
    if not o.reward_discount_amount:
        return
    for a in sorted(o.allocations, key=lambda x: x.coupon_id):
        if a.state not in (["RESERVED"] if commit else ["RESERVED", "REDEEMED"]):
            continue
        c = lock(db, Coupon, a.coupon_id)
        if a.state == "REDEEMED":
            c.remaining += a.amount
            a.state = "RESTORED"
            log(db, c, "RESTORE", a.amount, "Cancelled order", o, actor)
        else:
            c.reserved -= a.amount
            if commit:
                c.remaining -= a.amount
            a.state = "REDEEMED" if commit else "RELEASED"
            log(
                db,
                c,
                "REDEEM" if commit else "RELEASE",
                a.amount,
                "Order settled" if commit else "Order closed",
                o,
                actor,
            )
        if not commit:
            if c.reason:
                c.remaining -= a.amount
                log(db, c, "REVOKE", a.amount, "Original coupon revoked", o, actor)
            else:
                maintain(db, c, now(), rules(db))
        db.flush()


def state(c, t):
    if c.reason:
        return "REVOKED"
    if c.reserved:
        return "RESERVED"
    if utc(c.expires) <= t and (c.remaining or c.next_check is None):
        return "EXPIRED"
    return "ACTIVE" if c.remaining else "USED"


def balance(
    db, uid=None, source=None, start=None, end=None, search="", status="", offset=0
):
    from app.models.user import User
    from app.services.reports import bounds

    t = now()
    query = select(Coupon, User.email).join(User, User.id == Coupon.user_id)
    if uid:
        query = query.where(Coupon.user_id == uid)
    if source:
        query = query.where(Coupon.source == source)
    if search:
        query = query.where(
            User.email.ilike(f"%{search}%") | User.name.ilike(f"%{search}%")
        )
    if start:
        query = query.where(Coupon.issued >= bounds(start, start)[0])
    if end:
        query = query.where(Coupon.issued < bounds(end, end)[1])
    expired = select(Entry.coupon_id).where(Entry.kind == "EXPIRE")
    if status:
        filters = {
            "ACTIVE": (Coupon.remaining > 0)
            & (Coupon.expires > t)
            & (Coupon.reserved == 0),
            "RESERVED": Coupon.reserved > 0,
            "REVOKED": Coupon.reason.is_not(None),
            "USED": (Coupon.remaining == 0)
            & Coupon.reason.is_(None)
            & ~Coupon.id.in_(expired),
            "EXPIRED": (Coupon.expires <= t)
            & Coupon.reason.is_(None)
            & (Coupon.reserved == 0)
            & ((Coupon.remaining > 0) | Coupon.id.in_(expired)),
        }
        if status not in filters:
            raise AppError("Invalid coupon filter", 422)
        query = query.where(filters[status])
    ids = query.with_only_columns(Coupon.id)
    totals = dict(
        db.execute(
            select(Entry.kind, func.sum(Entry.amount))
            .where(Entry.coupon_id.in_(ids))
            .group_by(Entry.kind)
        ).all()
    )
    sources = db.execute(
        select(Coupon.source, func.sum(Coupon.amount), func.sum(Coupon.reserved))
        .where(Coupon.id.in_(ids))
        .group_by(Coupon.source)
    ).all()
    free = dict(
        db.execute(
            select(Coupon.source, func.sum(Coupon.remaining - Coupon.reserved))
            .where(Coupon.id.in_(ids), Coupon.expires > t, Coupon.reason.is_(None))
            .group_by(Coupon.source)
        ).all()
    )
    rows = db.execute(
        query.order_by(Coupon.expires.desc(), Coupon.id.desc()).offset(offset).limit(30)
    ).all()
    ledger = {}
    for e in db.scalars(
        select(Entry)
        .where(Entry.coupon_id.in_([c.id for c, _ in rows]))
        .order_by(Entry.id.desc())
    ):
        ledger.setdefault(e.coupon_id, []).append(
            dict(
                id=e.id,
                kind=e.kind,
                amount=e.amount,
                order_id=e.order_id,
                at=utc(e.at),
                reason=e.reason,
            )
        )
    coupons = []
    for c, email in rows:
        entries = ledger.get(c.id, [])
        label = state(c, t)
        if (
            label == "EXPIRED"
            and not c.remaining
            and not any(e["kind"] == "EXPIRE" for e in entries)
        ):
            label = "USED"
        coupons.append(
            dict(
                id=c.id,
                code=c.public_id,
                email=email,
                source=c.source,
                reference=c.claim_id or c.feedback_id,
                status=label,
                amount=c.amount,
                available=usable(c, t),
                reserved=c.reserved,
                expires=utc(c.expires),
                issued=utc(c.issued),
                reason=c.reason,
                ledger=entries,
            )
        )
    return dict(
        available=sum(free.values(), ZERO),
        reserved=sum((s[2] for s in sources), ZERO),
        balances=free,
        issued={s[0]: s[1] for s in sources},
        earned=totals.get("CREDIT", 0),
        redeemed=totals.get("REDEEM", 0) - totals.get("RESTORE", 0),
        expired=totals.get("EXPIRE", 0),
        revoked=totals.get("REVOKE", 0),
        coupons=coupons,
    )
