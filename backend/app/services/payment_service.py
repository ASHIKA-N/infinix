import re

from sqlalchemy import select

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.gateways.dummy_upi_gateway import DummyUPIGateway
from app.models.operations import now
from app.models.payment import Payment
from app.realtime import notify
from app.services.order_status_service import lock_order, paid
from app.services.token_service import enqueue


def manual():
    return get_settings().payment_mode == "manual"


def submitted(order):
    return any(
        p.status == "PENDING" and (p.transaction_reference or "").isdigit()
        for p in order.payments
    )


def pay(db, oid, user, request=None):
    order = lock_order(db, oid)
    from app.services.scheduling import expired

    if order.total_amount == 0 or expired(order):
        raise AppError("No payment due or reservation expired", 409)
    counter = request is None
    if counter and user.role != "ADMIN" or not counter and order.user_id != user.id:
        raise AppError("Forbidden", 403)
    if order.status in ("CANCELLED", "REJECTED", "PENDING_APPROVAL"):
        raise AppError("Order is not eligible for payment", 409)
    method = "COUNTER" if counter else "UPI"
    if (
        method != order.method
        or not counter
        and request.payment_method.upper() != "UPI"
    ):
        raise AppError("Incorrect payment method", 422)
    if paid(order):
        return next(p for p in order.payments if p.status == "SUCCESS")
    if order.status == "COLLECTED" or counter and order.status != "READY":
        raise AppError("Cannot confirm payment now", 409)
    if not counter and manual():
        if not request.utr or request.upi_id:
            raise AppError("Enter the 12-digit UPI bank reference", 422)
        existing = db.scalar(
            select(Payment).where(Payment.transaction_reference == request.utr)
        )
        if existing:
            if existing.order_id == oid and existing.status == "PENDING":
                return existing
            raise AppError(
                "Reference already submitted. Contact the counter before paying again.",
                409,
            )
        if submitted(order):
            raise AppError("Already waiting for staff verification", 409)
        payment = Payment(
            order=order,
            amount=order.total_amount,
            payment_method="UPI",
            status="PENDING",
            transaction_reference=request.utr,
            upi_id="",
        )
        db.add(payment)
        order.hold_until = None
        notify(
            db, order, "PAYMENT_UPDATED", "UPI reference awaiting staff verification"
        )
        db.flush()
        return payment
    if counter:
        success, ref = True, f"COUNTER-{oid}"
    else:
        vpa = (request.upi_id or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]+@[a-z0-9._-]+", vpa):
            raise AppError("Invalid demo UPI ID", 422)
        result = DummyUPIGateway().charge_upi(oid, order.total_amount, vpa)
        success, ref = result.success, result.transaction_reference
    payment = Payment(
        order=order,
        amount=order.total_amount,
        payment_method=method,
        status="SUCCESS" if success else "FAILED",
        transaction_reference=ref,
        upi_id="",
    )
    db.add(payment)
    if success:
        enqueue(db, order)
    notify(
        db,
        order,
        "PAYMENT_UPDATED",
        "Payment confirmed" if success else "Payment failed. Retry when ready",
    )
    db.flush()
    return payment


def review(db, oid, admin, data):
    order = lock_order(db, oid)
    if admin.role != "ADMIN":
        raise AppError("Forbidden", 403)
    if (
        order.status not in ("APPROVED", "PREPARING", "READY")
        or order.method != "UPI"
        or paid(order)
    ):
        raise AppError("Order no longer eligible for review", 409)
    payment = next((p for p in order.payments if p.id == data.payment_id), None)
    if (
        not payment
        or payment.status != "PENDING"
        or not (payment.transaction_reference or "").isdigit()
        or payment.amount != order.total_amount
    ):
        raise AppError(
            "Payment has changed. Refresh and check the reference again.", 409
        )
    payment.reviewed_by = admin.id
    payment.reviewed_at = now()
    payment.status = "SUCCESS" if data.received else "FAILED"
    if data.received:
        enqueue(db, order)
    elif order.reward_discount_amount or order.scheduled_pickup_at:
        from datetime import timedelta

        from app.services.policy import rules

        order.hold_until = now() + timedelta(minutes=rules(db).hold_minutes)
    notify(
        db,
        order,
        "PAYMENT_UPDATED",
        "Payment verified"
        if data.received
        else "Credit not found. Check your reference with staff before paying again.",
    )
    db.flush()
    return payment
