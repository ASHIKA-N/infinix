from app.core.exceptions import AppError
from app.models.menu_item import MenuItem
from app.realtime import send
from app.repositories.menu_repository import MenuRepository
from app.schemas.menu import MenuItemCreate, MenuItemUpdate


class MenuService:
    def __init__(self, menu: MenuRepository):
        self.menu = menu

    def list_items(
        self,
        category: str | None = None,
        available_only: bool = False,
        search: str | None = None,
    ):
        return self.menu.list_all(
            category=category,
            available_only=available_only,
            search=search,
        )

    def create(self, data: MenuItemCreate):
        if any(
            item.name.lower() == data.name.lower()
            for item in self.menu.list_all(include_archived=True)
        ):
            raise AppError("A menu item with this name already exists", 409)
        send(self.menu.session, "MENU_UPDATED")
        return self.menu.create(MenuItem(**data.model_dump()))

    def update(self, item_id: int, data: MenuItemUpdate):
        send(self.menu.session, "MENU_UPDATED")
        item = self.item(item_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            if value is None and field not in ("stock", "diet", "image_url"):
                raise AppError(f"{field} cannot be null", 422)
            if field == "name" and any(
                i.id != item_id and i.name.lower() == value.lower()
                for i in self.menu.list_all(include_archived=True)
            ):
                raise AppError("A menu item with this name already exists", 409)
            setattr(item, field, value)
        return item

    def set_availability(self, item_id: int, is_available: bool):
        send(self.menu.session, "MENU_UPDATED")
        item = self.item(item_id)
        item.is_available = is_available
        return item

    def delete(self, item_id: int):
        from sqlalchemy import select

        from app.models.order import OrderItem

        send(self.menu.session, "MENU_UPDATED")
        item = self.item(item_id)
        if self.menu.session.scalar(
            select(OrderItem.id).where(OrderItem.menu_item_id == item_id)
        ):
            raise AppError("Item has order history. Mark it unavailable instead.", 409)
        self.menu.delete(item)

    def item(self, item_id: int):
        item = self.menu.get_by_id(item_id)
        if not item:
            raise AppError("Menu item not found", 404)
        return item
