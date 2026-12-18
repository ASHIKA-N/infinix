from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_admin
from app.core.exceptions import AppError
from app.models.operations import Canteen
from app.realtime import send
from app.repositories.menu_repository import MenuRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.menu import (
    AvailabilityUpdate,
    MenuItemCreate,
    MenuItemResponse,
    MenuItemUpdate,
)
from app.schemas.order import OrderResponse, OrderStatusUpdate
from app.services.menu_service import MenuService
from app.services.order_service import serialize
from app.services.order_status_service import transition
from app.services.queue_service import Options, options, positions
from app.services.reports import reports, summary

router = APIRouter(
    prefix="/api/admin", tags=["Admin"], dependencies=[Depends(require_admin)]
)


@router.get("/reports")
def report(start: date, end: date, db=Depends(get_db)):
    return reports(db, start, end)


@router.get("/summary")
def metrics(db=Depends(get_db)):
    return summary(db)


@router.get("/settings")
def settings(db=Depends(get_db)):
    return options(db)


@router.patch("/settings")
def configure(data: Options, db=Depends(get_db)):
    from app.services.policy import rules

    rules(db, True)
    db.merge(Canteen(id=1, **data.model_dump()))
    send(db, "MENU_UPDATED")
    return data


@router.get("/orders")
def listing(
    status: str | None = None,
    view: str = "all",
    day: date | None = None,
    search: str = "",
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
) -> list[OrderResponse]:
    queue = positions(db)
    return [
        serialize(o, queue, admin=True)
        for o in OrderRepository(db).listing(None, view, offset, status, day, search)
    ]


@router.get("/orders/{oid}")
def detail(oid: int, db=Depends(get_db)) -> OrderResponse:
    o = OrderRepository(db).get_by_id(oid)
    if not o:
        raise AppError("Order not found", 404)
    return serialize(o, positions(db), admin=True)


@router.patch("/orders/{oid}/status")
def change(
    oid: int, data: OrderStatusUpdate, user=Depends(require_admin), db=Depends(get_db)
) -> OrderResponse:
    return serialize(
        transition(db, oid, user, data.status, data.reason), positions(db), admin=True
    )


@router.get("/menu", response_model=list[MenuItemResponse])
def menu(
    category: str | None = Query(default=None),
    available_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return MenuRepository(db).list_all(
        include_archived=True,
        category=category,
        available_only=available_only,
        search=search,
    )


@router.post(
    "/menu", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED
)
def create_menu(data: MenuItemCreate, db: Session = Depends(get_db)):
    from app.services.policy import rules
    rules(db,True)
    return MenuService(MenuRepository(db)).create(data)


@router.put("/menu/{item_id}", response_model=MenuItemResponse)
@router.patch("/menu/{item_id}", response_model=MenuItemResponse)
def update_menu(item_id: int, data: MenuItemUpdate, db: Session = Depends(get_db)):
    return MenuService(MenuRepository(db)).update(item_id, data)


@router.patch("/menu/{item_id}/availability", response_model=MenuItemResponse)
def update_availability(
    item_id: int, data: AvailabilityUpdate, db: Session = Depends(get_db)
):
    return MenuService(MenuRepository(db)).set_availability(item_id, data.is_available)


@router.delete("/menu/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_menu(item_id: int, db: Session = Depends(get_db)):
    MenuService(MenuRepository(db)).delete(item_id)
