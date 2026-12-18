from datetime import timedelta
from decimal import Decimal
from hashlib import sha256

from app.core.exceptions import AppError
from app.models.operations import now, utc
from app.models.order import Order, OrderItem
from app.repositories.menu_repository import MenuRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate, OrderResponse
from app.services.order_status_service import record
from app.services.payment_service import manual
from app.services.policy import rules
from app.services.queue_service import options
from app.services.rewards import reserve
from app.services.scheduling import book, settled
from app.services.token_service import code
from app.services.upi import configured


def signature(data):
    return sha256(data.model_dump_json().encode()).hexdigest()


class OrderService:
    def __init__(self, orders: OrderRepository, menu: MenuRepository):
        self.orders = orders
        self.menu = menu

    def create(self, user, data: OrderCreate) -> Order:
        ids = [item.menu_item_id for item in data.items]
        if len(ids) != len(set(ids)):
            raise AppError("Each menu item can appear only once", 422)
        menu_by_id = {item.id: item for item in self.menu.get_by_ids(ids)}
        if len(menu_by_id) != len(ids):
            raise AppError("One or more menu items were not found", 404)
        unavailable = [
            item.name for item in menu_by_id.values() if not item.is_available
        ]
        if unavailable:
            raise AppError(f"Menu item unavailable: {', '.join(unavailable)}", 409)
        order = Order(
            user_id=user.id,
            method=data.method,
            checkout_key=f"{user.id}:{data.key}" if data.key else None,
            total_amount=Decimal("0.00"),
        )
        for request_item in data.items:
            menu_item = menu_by_id[request_item.menu_item_id]
            if (
                menu_item.archived
                or menu_item.stock is not None
                and menu_item.stock < request_item.quantity
            ):
                raise AppError("Item unavailable or insufficient stock", 409)
            if (
                request_item.expected_price is not None
                and request_item.expected_price != menu_item.price
            ):
                raise AppError(
                    "Price changed. Review your updated cart and confirm again.", 409
                )
            subtotal = menu_item.price * request_item.quantity
            order.items.append(
                OrderItem(
                    name_snapshot=menu_item.name,
                    menu_item_id=menu_item.id,
                    quantity=request_item.quantity,
                    unit_price=menu_item.price,
                    subtotal=subtotal,
                    menu_item=menu_item,
                )
            )
            order.total_amount += subtotal
        db = self.orders.session
        order.order_type = data.order_type
        order.order_signature = signature(data)
        order.subtotal_amount = order.total_amount
        order.reward_discount_amount = data.reward_amount
        if data.reward_amount > order.total_amount:
            raise AppError("Discount exceeds subtotal", 422)
        order.total_amount -= data.reward_amount
        policy = rules(db, lock=data.order_type == "SCHEDULED")
        cfg = options(db)
        if order.total_amount:
            if data.method == "UPI" and manual() and not configured():
                raise AppError("QR unavailable. Choose counter payment.", 409)
            if not getattr(cfg, data.method.lower()):
                raise AppError("Payment option disabled", 409)
            if (
                data.order_type == "SCHEDULED"
                and data.method == "COUNTER"
                and not policy.scheduled_counter
            ):
                raise AppError("Scheduled pickup requires advance payment", 409)
        if data.order_type == "SCHEDULED":
            book(db, order, data.scheduled_pickup_at)
        elif data.scheduled_pickup_at:
            raise AppError("Choose scheduled pickup", 422)
        if order.scheduled_pickup_at or data.reward_amount:
            order.hold_until = now() + timedelta(minutes=policy.hold_minutes)
        self.orders.create(order)
        reserve(db, order, data.reward_amount, policy)
        record(self.orders.session, order, user)
        return order

    def get_for_student(self, order_id: int, user_id: int) -> Order:
        order = self.orders.get_by_id(order_id)
        if not order:
            raise AppError("Order not found", 404)
        if order.user_id != user_id:
            raise AppError("Forbidden", 403)
        return order


def serialize(o, queue, admin=False):
    p = o.payments[-1] if o.payments else None
    return OrderResponse(
        id=o.id,
        user_id=o.user_id,
        customer_name=o.user.name,
        customer_email=o.user.email,
        status=o.status,
        total_amount=o.total_amount,
        subtotal_amount=o.subtotal_amount,
        reward_discount_amount=o.reward_discount_amount,
        rewards=[
            dict(
                source=a.coupon.source,
                code=a.coupon.public_id,
                amount=a.amount,
                state=a.state,
            )
            for a in o.allocations
        ],
        feedback_id=o.feedback.id if o.feedback else None,
        order_type=o.order_type,
        scheduled_pickup_at=utc(o.scheduled_pickup_at),
        kitchen_release_at=utc(o.kitchen_release_at),
        released_at=utc(o.released_at),
        hold_until=utc(o.hold_until),
        proposed_pickup_at=utc(o.proposed_pickup_at),
        schedule_risk=o.schedule_risk,
        method=o.method,
        payment_id=p.id if p else None,
        payment_status="REWARDS"
        if o.total_amount == 0 and settled(o) and o.status != "CANCELLED"
        else p.status
        if p
        else "UNPAID",
        transaction_reference=p.transaction_reference if p else None,
        token_code=code(o.token),
        service_date=str(o.token.service_date) if o.token else None,
        queue=queue.get(o.id),
        created_at=o.created_at,
        rejection_reason=o.rejection_reason,
        history=[
            dict(
                status=h.status,
                at=utc(h.at),
                reason=h.reason,
                actor_id=h.actor_id if admin else None,
            )
            for h in o.history
        ],
        items=[
            dict(
                id=i.id,
                menu_item_id=i.menu_item_id,
                item_name=i.name_snapshot or i.menu_item.name,
                quantity=i.quantity,
                unit_price=i.unit_price,
                subtotal=i.subtotal,
                available=i.menu_item.is_available
                and not i.menu_item.archived
                and (i.menu_item.stock is None or i.menu_item.stock >= i.quantity),
            )
            for i in o.items
        ],
    )
