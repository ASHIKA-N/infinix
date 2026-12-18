from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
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

    return [public(row) for row in rows]


def public(row):
    item = MenuItemResponse.model_validate(row)
    item.is_available = item.is_available and item.stock != 0 and not item.archived
    return item


@router.get("/{item_id}", response_model=MenuItemResponse)
def get_menu_item(item_id: int, db: Session = Depends(get_db)):
    return public(MenuService(MenuRepository(db)).item(item_id))
