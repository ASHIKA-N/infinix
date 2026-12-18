from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.dependencies import get_db, require_admin, student
from app.core.exceptions import AppError
from app.models.benefits import Coupon, Feedback, Review
from app.models.operations import now, utc
from app.realtime import send
from app.services.order_status_service import lock_order
from app.services.reports import bounds, zone
from app.services.rewards import issue, rules

router = APIRouter(prefix="/api", tags=["Feedback"])
Star = Annotated[int, Field(strict=True, ge=1, le=5)]


class Text(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    comment: str = Field("", max_length=1000)


class Item(Text):
    line_id: int
    stars: Star


class Rating(Text):
    overall: Star
    food: Star | None = None
    service: Star | None = None
    wait: Star | None = None
    reviews: list[Item] = Field(default_factory=list, max_length=20)


def pack(f):
    return dict(
        id=f.id,
        order_id=f.order_id,
        created=utc(f.created),
        updated=utc(f.updated),
        overall=f.overall,
        food=f.food,
        service=f.service,
        wait=f.wait,
        comment=f.comment,
        reward=f.coupon.amount if f.coupon else None,
        reviews=[
            dict(line_id=r.line_id, stars=r.stars, name=r.name, comment=r.comment)
            for r in f.reviews
        ],
    )


@router.post("/orders/{oid}/feedback")
@router.patch("/orders/{oid}/feedback")
def save(oid: int, data: Rating, user=Depends(student), db=Depends(get_db)):
    o = lock_order(db, oid)
    if user.id != o.user_id:
        raise AppError("Forbidden", 403)
    if o.status != "COLLECTED":
        raise AppError("Collect your order before reviewing", 409)
    lines = {i.id: i for i in o.items}
    ids = [i.line_id for i in data.reviews]
    if len(set(ids)) != len(ids) or set(ids) - lines.keys():
        raise AppError("Invalid order lines", 422)
    first = o.feedback is None
    f = o.feedback or Feedback(order_id=o.id, user_id=user.id)
    db.add(f)
    for key, value in data.model_dump(exclude={"reviews"}).items():
        setattr(f, key, value)
    f.updated = now()
    existing = {r.line_id: r for r in f.reviews}
    for i in data.reviews:
        line = lines[i.line_id]
        r = existing.get(i.line_id)
        if not r:
            r = Review(
                line_id=line.id,
                menu_id=line.menu_item_id,
                name=line.name_snapshot or line.menu_item.name,
            )
            f.reviews.append(r)
        r.stars = i.stars
        r.comment = i.comment
    db.flush()
    cfg = rules(db)
    if first and cfg.feedback_rewards:
        issue(db, user.id, cfg.feedback_amount, cfg.feedback_days, feedback=f.id)
    send(db, "FOOD_RATING_UPDATED")
    send(db, "FEEDBACK_UPDATED", o)
    return pack(f)


@router.get("/feedback")
def history(
    offset: int = Query(0, ge=0),
    order_id: int | None = None,
    user=Depends(student),
    db=Depends(get_db),
):
    q = select(Feedback).where(Feedback.user_id == user.id)
    if order_id:
        q = q.where(Feedback.order_id == order_id)
    return [
        pack(f)
        for f in db.scalars(q.order_by(Feedback.id.desc()).offset(offset).limit(20))
    ]


@router.get("/admin/feedback")
def stats(
    start: date | None = None,
    end: date | None = None,
    stars: int | None = Query(None, ge=1, le=5),
    food: str = "",
    search: str = "",
    offset: int = Query(0, ge=0),
    user=Depends(require_admin),
    db=Depends(get_db),
):
    today = now().astimezone(zone).date()
    a, b = bounds(start or today, end or today)
    filters = [Feedback.created >= a, Feedback.created < b]
    if search:
        filters.append(
            Feedback.comment.icontains(search, autoescape=True)
            | Feedback.reviews.any(Review.comment.icontains(search, autoescape=True))
        )
    if stars:
        filters.append(Feedback.overall == stars)
    if food:
        filters.append(
            Feedback.reviews.any(Review.name.icontains(food, autoescape=True))
        )
    fields = ["overall", "food", "service", "wait"]
    avg = dict(
        zip(
            fields,
            db.execute(
                select(*(func.avg(getattr(Feedback, k)) for k in fields)).where(
                    *filters
                )
            ).one(),
        )
    )
    counts = dict(
        zip(
            fields,
            db.execute(
                select(*(func.count(getattr(Feedback, k)) for k in fields)).where(
                    *filters
                )
            ).one(),
        )
    )
    distribution = dict(
        db.execute(
            select(Feedback.overall, func.count())
            .where(*filters)
            .group_by(Feedback.overall)
        ).all()
    )
    q = (
        select(
            Review.menu_id, func.max(Review.name), func.avg(Review.stars), func.count()
        )
        .join(Feedback)
        .where(*filters)
    )
    if food:
        q = q.where(Review.name.icontains(food, autoescape=True))
    items = [
        dict(id=i, name=n, stars=s, count=c)
        for i, n, s, c in db.execute(
            q.group_by(Review.menu_id).order_by(func.avg(Review.stars).desc())
        )
    ]
    rewards = db.scalar(select(func.sum(Coupon.amount)).join(Feedback).where(*filters))
    return dict(
        counts=counts,
        averages=avg,
        distribution=distribution,
        items=items,
        rewards=rewards or 0,
        recent=[
            pack(f)
            for f in db.scalars(
                select(Feedback)
                .where(*filters)
                .order_by(Feedback.id.desc())
                .offset(offset)
                .limit(20)
            )
        ],
    )
