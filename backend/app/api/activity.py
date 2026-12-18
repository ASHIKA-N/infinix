from fastapi import APIRouter, Depends
from sqlalchemy import select, update

from app.api.dependencies import get_current_user, get_db
from app.core.config import get_settings
from app.models.operations import Notice, utc
from app.services.queue_service import now, opened, options, zone

router = APIRouter(prefix="/api")


@router.get("/canteen")
def canteen(db=Depends(get_db)):
    cfg = options(db)
    return dict(
        **cfg.model_dump(),
        open=opened(cfg),
        date=now().astimezone(zone).date(),
        zone=str(zone),
        local=not get_settings().production,
        chatbot=get_settings().chatbot_enabled,
        google=bool(get_settings().google_client_id),
    )


@router.get("/notifications")
def notices(db=Depends(get_db), user=Depends(get_current_user)):
    return [
        dict(
            route=n.route,
            id=n.id,
            order_id=n.order_id,
            message=n.message,
            read=n.read,
            at=utc(n.at),
        )
        for n in db.scalars(
            select(Notice)
            .where(Notice.user_id == user.id)
            .order_by(Notice.id.desc())
            .limit(50)
        )
    ]


@router.post("/notifications/read-all")
@router.patch("/notifications/{nid}/read")
def mark(nid: int | None = None, db=Depends(get_db), user=Depends(get_current_user)):
    stmt = update(Notice).where(Notice.user_id == user.id)
    if nid:
        stmt = stmt.where(Notice.id == nid)
    db.execute(stmt.values(read=True))
    return {"read": True}
