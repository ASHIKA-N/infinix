from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, user_id: int):
        return self.session.get(User, user_id)

    def get_by_email(self, email: str):
        return self.session.scalar(select(User).where(User.email == email))

    def create(self, user: User):
        self.session.add(user)
        self.session.flush()
        return user
