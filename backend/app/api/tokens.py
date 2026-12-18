from datetime import date

from fastapi import APIRouter, Depends

from app.api.dependencies import get_db, require_admin, student
from app.api.orders import owned
from app.core.exceptions import AppError
from app.models.operations import utc
from app.services.order_status_service import paid, transition
from app.services.token_service import code, lookup

router = APIRouter(tags=["Pickup"])


def details(token):
    if not token:
        raise AppError("Token not issued", 404)
    o = token.order
    return dict(
        order_id=o.id,
        token_code=code(token),
        service_date=token.service_date,
        status=token.status,
        token_status=token.status,
        redeemed_at=token.redeemed_at,
        order_status=o.status,
        payment_status="REWARDS"
        if o.total_amount == 0 and paid(o)
        else "SUCCESS"
        if paid(o)
        else "UNPAID",
        subtotal_amount=str(o.subtotal_amount),
        reward_discount_amount=str(o.reward_discount_amount),
        scheduled_pickup_at=utc(o.scheduled_pickup_at),
        total_amount=str(o.total_amount),
        method=o.method,
    )


@router.get("/api/orders/{oid}/token")
def token(oid: int, user=Depends(student), db=Depends(get_db)):
    return details(owned(db, oid, user).token)


@router.get("/api/admin/tokens/{value}")
def verify(
    value: str, day: date | None = None, user=Depends(require_admin), db=Depends(get_db)
):
    return details(lookup(db, value, day))


@router.post("/api/tokens/{value}/redeem")
def redeem(
    value: str, day: date | None = None, user=Depends(require_admin), db=Depends(get_db)
):
    token = lookup(db, value, day)
    return details(transition(db, token.order_id, user, "COLLECTED").token)
