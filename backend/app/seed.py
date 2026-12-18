from app.services.auth_service import hash_password

"""Run after migrations: python -m app.seed"""
from decimal import Decimal

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.enums import (
    UserRole,
)
from app.models.menu_item import MenuItem
from app.models.user import User

MENU = [
    ("Idli", "Steamed rice cakes with chutney.", "35", "Breakfast", True),
    ("Dosa", "Crisp dosa with sambar.", "50", "Breakfast", True),
    ("Veg Meals", "Rice, vegetables and dal.", "40", "Lunch", True),
    ("Chicken Rice", "Chicken rice.", "90", "Lunch", False),
    ("Lemon Rice", "Tangy lemon rice.", "35", "Lunch", True),
    ("Samosa", "Vegetable samosa.", "15", "Snacks", True),
    ("Tea", "Fresh tea.", "15", "Beverages", True),
    ("Coffee", "Filter coffee.", "20", "Beverages", True),
    ("Juice", "Seasonal fruit juice.", "30", "Beverages", False),
]


def seed():
    from app.core.config import get_settings

    if get_settings().app_env != "development":
        raise RuntimeError("Demo seeding is development only")
    with SessionLocal() as session:
        if session.scalar(select(User.id).limit(1)):
            print("Seed skipped: database already contains users.")
            return
        session.add_all(
            [
                User(
                    name="Demo Student",
                    email="student@example.com",
                    password_hash=hash_password("prototype-password"),
                    role=UserRole.STUDENT,
                ),
                User(
                    name="Canteen Admin",
                    email="admin@example.com",
                    password_hash=hash_password("prototype-password"),
                    role=UserRole.ADMIN,
                ),
            ]
        )
        session.add_all(
            [
                MenuItem(
                    name=name,
                    description=description,
                    price=Decimal(price),
                    category=category,
                    is_available=available,
                )
                for name, description, price, category, available in MENU
            ]
        )
        session.flush()

        session.commit()
        print("Development accounts and menu ready")


if __name__ == "__main__":
    seed()
