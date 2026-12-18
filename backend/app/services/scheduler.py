import asyncio
import logging
from contextlib import asynccontextmanager

from sqlalchemy import or_, select

from app.db.session import SessionLocal, settings
from app.models.benefits import Coupon
from app.models.operations import now, utc
from app.models.order import Order
from app.realtime import notify
from app.services.order_status_service import lock_order, transition
from app.services.rewards import lock, maintain, rules
from app.services.scheduling import release

logger = logging.getLogger(__name__)


def tick(factory=SessionLocal, at=None):
    t = at or now()
    with factory() as db:
        orders = list(
            db.scalars(
                select(Order.id)
                .where(
                    Order.status.in_(["PENDING_APPROVAL", "APPROVED"]),
                    Order.queue_entered_at.is_(None),
                    or_(
                        Order.hold_until <= t,
                        (Order.kitchen_release_at <= t) & (~Order.schedule_risk),
                    ),
                )
                .order_by(Order.kitchen_release_at)
                .limit(200)
            )
        )
        coupons = list(
            db.scalars(
                select(Coupon.id)
                .where(Coupon.next_check <= t)
                .order_by(Coupon.next_check)
                .limit(500)
            )
        )
    for oid in orders:
        try:
            with factory.begin() as db:
                o = lock_order(db, oid)
                if o.queue_entered_at or o.status not in (
                    "PENDING_APPROVAL",
                    "APPROVED",
                ):
                    continue
                if o.hold_until and utc(o.hold_until) <= t and not o.token:
                    transition(
                        db,
                        oid,
                        None,
                        "CANCELLED",
                        "Checkout reservation expired. Please order again.",
                    )
                elif (
                    o.kitchen_release_at
                    and utc(o.kitchen_release_at) <= t
                    and not release(db, o, at=t)
                    and not o.schedule_risk
                ):
                    o.schedule_risk = True
                    notify(
                        db,
                        o,
                        "PICKUP_AT_RISK",
                        "Approval or payment outstanding. Pickup may be delayed.",
                    )
        except Exception:
            logger.exception("Scheduled order processing failed for %s", oid)
    for cid in coupons:
        try:
            with factory.begin() as db:
                c = lock(db, Coupon, cid)
                if c.next_check and utc(c.next_check) <= t:
                    maintain(db, c, t, rules(db))
        except Exception:
            logger.exception("Coupon processing failed for %s", cid)


@asynccontextmanager
async def lifespan(app):
    if settings.app_env == "test" or not settings.enable_background_scheduler:
        yield
        return
    stop = asyncio.Event()

    async def worker():
        while not stop.is_set():
            try:
                await asyncio.to_thread(tick)
            except Exception:
                logger.exception("Scheduler failed. Retrying next interval.")
            try:
                await asyncio.wait_for(
                    stop.wait(), timeout=settings.scheduler_interval_seconds
                )
            except TimeoutError:
                pass

    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        stop.set()
        await task
