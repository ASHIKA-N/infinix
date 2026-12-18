from datetime import date
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class DailyCalls(Base):
    __tablename__ = "chatbot_daily_calls"
    day: Mapped[date] = mapped_column(primary_key=True)
    calls: Mapped[int]
