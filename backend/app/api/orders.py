from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update

from app.api.dependencies import get_db, student
from app.core.exceptions import AppError
from app.models.order import Order
from app.models.user import User
from app.repositories.menu_repository import MenuRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate, OrderResponse
from app.services.order_service import OrderService, serialize
from app.services.order_status_service import transition
from app.services.payment_service import manual
from app.services.queue_service import opened, options, positions
from app.services.upi import configured

router = APIRouter(prefix="/api/orders", tags=["Orders"])


def owned(db, oid, user):
    return OrderService(OrderRepository(db), MenuRepository(db)).get_for_student(
        oid, user.id
    )


@router.post("", status_code=201)
def create(
    data: OrderCreate, user=Depends(student), db=Depends(get_db)
) -> OrderResponse:
    if data.key:
        db.execute(
            update(User).where(User.id == user.id).values(updated_at=User.updated_at)
        )
        previous = db.scalar(
            select(Order).where(Order.checkout_key == f"{user.id}:{data.key}")
        )
        if previous:
            if previous.method != data.method or sorted(
                (i.menu_item_id, i.quantity) for i in previous.items
            ) != sorted((i.menu_item_id, i.quantity) for i in data.items):
                raise AppError("Checkout key already used for a different order", 409)
            return serialize(previous, positions(db))
    cfg = options(db)
    if not opened(cfg):
        raise AppError("Ordering is closed", 409)
    if data.method == "UPI" and manual() and not configured():
        raise AppError("QR unavailable. Choose counter payment.", 409)
    if not getattr(cfg, data.method.lower()):
        raise AppError("Payment option disabled", 409)
    o = OrderService(OrderRepository(db), MenuRepository(db)).create(user, data)
    return serialize(o, {})


@router.get("")
def orders(
    user=Depends(student),
    db=Depends(get_db),
    view: str = "all",
    status: str | None = None,
    day: date | None = None,
    search: str = "",
    offset: int = Query(0, ge=0),
) -> list[OrderResponse]:
    queue = positions(db)
    return [
        serialize(o, queue)
        for o in OrderRepository(db).listing(user.id, view, offset, status, day, search)
    ]


@router.get("/{oid}")
def detail(oid: int, user=Depends(student), db=Depends(get_db)) -> OrderResponse:
    return serialize(owned(db, oid, user), positions(db))


@router.post("/{oid}/cancel")
def cancel(oid: int, user=Depends(student), db=Depends(get_db)) -> OrderResponse:
    return serialize(transition(db, oid, user, "CANCELLED"), {})
