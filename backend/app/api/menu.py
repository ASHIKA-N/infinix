from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.models.benefits import Review
from app.models.order import Order, OrderItem
from app.repositories.menu_repository import MenuRepository
from app.schemas.menu import MenuItemResponse
from app.services.menu_service import MenuService

router = APIRouter(prefix="/api/menu", tags=["Menu"])


@router.get("", response_model=list[MenuItemResponse])
def list_menu(
    category: str | None = Query(default=None),
    available_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    rows = MenuService(MenuRepository(db)).list_items(
        category=category,
        available_only=available_only,
        search=search,
    )

    return enrich(db, rows)


def enrich(db, rows):
    ratings = {
        i: (a, c)
        for i, a, c in db.execute(
            select(Review.menu_id, func.avg(Review.stars), func.count()).group_by(
                Review.menu_id
            )
        )
    }
    sales = dict(
        db.execute(
            select(OrderItem.menu_item_id, func.sum(OrderItem.quantity))
            .join(Order)
            .where(Order.status == "COLLECTED")
            .group_by(OrderItem.menu_item_id)
        ).all()
    )
    result = []
    for row in rows:
        item = public(row)
        item.rating, item.rating_count = ratings.get(row.id, (None, 0))
        item.ordered = sales.get(row.id, 0)
        result.append(item)
    return result


def public(row):
    item = MenuItemResponse.model_validate(row)
    item.is_available = item.is_available and item.stock != 0 and not item.archived
    return item


@router.get("/{item_id}", response_model=MenuItemResponse)
def get_menu_item(item_id: int, db: Session = Depends(get_db)):
    return enrich(db, [MenuService(MenuRepository(db)).item(item_id)])[0]
