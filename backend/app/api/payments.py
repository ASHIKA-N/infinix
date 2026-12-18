from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.api.dependencies import get_db, require_admin, student
from app.api.orders import owned
from app.core.exceptions import AppError
from app.schemas.payment import PaymentRequest, PaymentResponse, Review
from app.services.payment_service import manual, pay, review, submitted
from app.services.scheduling import expired
from app.services.token_service import code
from app.services.upi import order_qr

router = APIRouter(tags=["Payments"])


def response(p):
    return PaymentResponse(
        id=p.id,
        order_id=p.order_id,
        amount=p.amount,
        payment_method=p.payment_method,
        status=p.status,
        transaction_reference=p.transaction_reference,
        token_code=code(p.order.token),
    )


@router.post("/api/orders/{oid}/payment")
def payment(
    oid: int, data: PaymentRequest, user=Depends(student), db=Depends(get_db)
) -> PaymentResponse:
    return response(pay(db, oid, user, data))


@router.post("/api/admin/orders/{oid}/counter")
def confirm(
    oid: int, user=Depends(require_admin), db=Depends(get_db)
) -> PaymentResponse:
    return response(pay(db, oid, user))


@router.get("/api/orders/{oid}/payment")
def latest(oid: int, user=Depends(student), db=Depends(get_db)) -> PaymentResponse:
    payments = owned(db, oid, user).payments
    if not payments:
        raise AppError("No payments", 404)
    return response(payments[-1])


@router.get("/api/orders/{oid}/qr")
def qr(oid: int, user=Depends(student), db=Depends(get_db)):
    order = owned(db, oid, user)
    if (
        not manual()
        or order.total_amount == 0
        or expired(order)
        or order.method != "UPI"
        or order.status not in ("APPROVED", "PREPARING", "READY")
        or submitted(order)
        or any(p.status == "SUCCESS" for p in order.payments)
    ):
        raise AppError("QR unavailable for this order", 409)
    return Response(
        order_qr(order),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/api/admin/orders/{oid}/payment/review")
def verify(
    oid: int, data: Review, user=Depends(require_admin), db=Depends(get_db)
) -> PaymentResponse:
    return response(review(db, oid, user, data))
