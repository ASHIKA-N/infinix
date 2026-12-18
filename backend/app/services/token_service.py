from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.exceptions import AppError
from app.models.digital_token import DigitalToken
from app.models.operations import Counter, now, utc
from app.realtime import send
from app.services.queue_service import zone
from app.services.rewards import finish
from app.services.scheduling import release


def code(token):
    return token.token_code.split(":")[-1] if token else None


def issue_token(db, order):
    if order.token:
        return order.token
    day = (utc(order.scheduled_pickup_at) or now()).astimezone(zone).date()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    n = db.scalar(
        insert(Counter)
        .values(day=day, number=1)
        .on_conflict_do_update(
            index_elements=[Counter.day], set_={"number": Counter.number + 1}
        )
        .returning(Counter.number)
    )
    order.token = DigitalToken(
        service_date=day, token_code=f"{day}:C{n:03d}", status="ACTIVE"
    )

    db.flush()
    send(db, "TOKEN_GENERATED", order)

    return order.token


def lookup(db, value, day=None):
    day = day or now().astimezone(zone).date()
    value = value.strip().upper()
    token = db.scalar(
        select(DigitalToken).where(
            DigitalToken.token_code.in_(
                [value if value.startswith("CANT-") else "", f"{day}:{value}"]
            )
        )
    )
    if not token:
        raise AppError("No pickup token for that date", 404)
    return token


def enqueue(db, order):
    order.hold_until = None
    if order.total_amount == 0 or any(p.status == "SUCCESS" for p in order.payments):
        finish(db, order, True)
    token = issue_token(db, order)
    if order.scheduled_pickup_at and not order.queue_entered_at:
        send(db, "ORDER_SCHEDULED", order)
    release(db, order)
    return token
