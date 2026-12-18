from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.order import Order, OrderItem


class OrderRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, order_id: int):
        return self.session.scalar(
            select(Order)
            .options(
                selectinload(Order.items).selectinload(OrderItem.menu_item),
                selectinload(Order.user),
                selectinload(Order.payments),
                selectinload(Order.token),
            )
            .where(Order.id == order_id)
        )

    def listing(self, uid=None, view="all", offset=0, status=None, day=None, search=""):
        stmt = select(Order).options(
            selectinload(Order.user),
            selectinload(Order.token),
            selectinload(Order.payments),
            selectinload(Order.items).selectinload(OrderItem.menu_item),
        )
        if uid:
            stmt = stmt.where(Order.user_id == uid)
        if status:
            stmt = stmt.where(Order.status == status)
        if day:
            from app.services.reports import bounds

            a, b = bounds(day, day)
            stmt = stmt.where(Order.created_at >= a, Order.created_at < b)
        if search:
            from sqlalchemy import String, cast, or_

            from app.models.digital_token import DigitalToken

            text = search.lstrip("#").upper()
            stmt = stmt.where(
                or_(
                    cast(Order.id, String) == text,
                    Order.token.has(
                        DigitalToken.token_code.endswith(text, autoescape=True)
                    ),
                )
            )
        terminal = Order.status.in_(["CANCELLED", "COLLECTED", "REJECTED"])
        if view == "active":
            stmt = stmt.where(~terminal)
        else:
            if view == "history":
                stmt = stmt.where(terminal)
            stmt = stmt.offset(offset).limit(50)
        return self.session.scalars(
            stmt.order_by(Order.created_at.desc(), Order.id.desc())
        ).all()

    def create(self, order):
        self.session.add(order)
        self.session.flush()
        return order
