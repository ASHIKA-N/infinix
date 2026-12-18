from datetime import datetime
from sqlalchemy import JSON, DateTime, ForeignKey
from sqlalchemy.orm import mapped_column, Mapped, relationship
from app.db.base import Base
from app.models.operations import now


class MenuImport(Base):
    __tablename__ = "menu_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    administrator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    administrator = relationship("User")
    created: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, index=True
    )
    published: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model: Mapped[str]
    status: Mapped[str]
    images: Mapped[int]
    digest: Mapped[str] = mapped_column(index=True)
    extraction: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None]
    result: Mapped[dict] = mapped_column(JSON, default=dict)
