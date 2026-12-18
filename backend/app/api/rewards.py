from datetime import date
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.api.dependencies import get_current_user, get_db, require_admin, student
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.benefits import Claim, Coupon, Document, Policy
from app.models.operations import now, utc
from app.realtime import send
from app.services.documents import storage
from app.services.policy import Rules, alert, rules
from app.services.queue_service import zone
from app.services.rewards import balance, issue, lock, log, usable

router = APIRouter(prefix="/api", tags=["Rewards"])


@router.get("/reward-settings")
def policy(user=Depends(get_current_user), db=Depends(get_db)):
    cfg = get_settings()
    return dict(
        **rules(db).model_dump(),
        max_files=cfg.max_attachments,
        max_mb=cfg.max_document_size_mb,
        max_pages=cfg.max_pdf_pages,
    )


@router.patch("/admin/reward-settings")
def configure(data: Rules, user=Depends(require_admin), db=Depends(get_db)):
    old = rules(db, True)
    db.get(Policy, 1).data = data.model_dump(mode="json")
    if old.reminder_days != data.reminder_days:
        db.execute(
            update(Coupon)
            .where(Coupon.remaining > Coupon.reserved, Coupon.expires > now())
            .values(next_check=now())
        )
    send(db, "PICKUP_SLOT_UPDATED")
    return data


def pack(c, duplicates=(), related=None):
    return dict(
        id=c.id,
        title=c.title,
        category=c.category,
        activity_date=c.activity_date,
        description=c.description,
        extra=c.extra,
        status=c.status,
        submitted=utc(c.submitted),
        reviewed=utc(c.reviewed),
        notes=c.notes,
        student=c.user.name,
        email=c.user.email,
        audit=c.audit,
        related=related,
        amount=c.coupon.amount if c.coupon else None,
        expires=utc(c.coupon.expires) if c.coupon else None,
        documents=[
            dict(
                id=d.id,
                mime=d.mime,
                name=d.filename,
                size=d.size,
                duplicate=d.digest in duplicates,
            )
            for d in c.documents
            if d.current
        ],
    )


@router.post("/achievements", status_code=201)
@router.post("/achievements/{cid}/resubmit")
def submit(
    title: str = Form(min_length=4, max_length=120),
    category: str = Form(max_length=80),
    description: str = Form(min_length=10, max_length=2000),
    activity_date: date = Form(),
    files: list[UploadFile] = File(),
    extra: str = Form("", max_length=500),
    cid: int | None = None,
    user=Depends(student),
    db=Depends(get_db),
):
    policy = rules(db)
    if not policy.achievements:
        raise AppError("Submissions paused", 409)
    if (
        category not in policy.categories
        or len(title.strip()) < 4
        or len(description.strip()) < 10
    ):
        raise AppError(
            "Choose an activity and give a meaningful title and description", 422
        )
    if activity_date > now().astimezone(zone).date() or activity_date.year < 1900:
        raise AppError("Check the activity date", 422)
    if not 1 <= len(files) <= get_settings().max_attachments:
        raise AppError("Check attachment count", 422)
    t = now()
    if cid is not None:
        c = lock(db, Claim, cid)
        if c.user_id != user.id:
            raise AppError("Forbidden", 403)
        if c.status != "RESUBMISSION_REQUIRED":
            raise AppError("Cannot resubmit", 409)
        for d in c.documents:
            d.current = False
    else:
        c = Claim(user_id=user.id, audit=[])
        db.add(c)
    key = sha256(
        f"{user.id}:{activity_date}:{' '.join(title.casefold().split())}".encode()
    ).hexdigest()
    if db.scalar(
        select(Claim.id).where(Claim.fingerprint == key, Claim.id != (cid or 0))
    ):
        raise AppError("This activity is already on file", 409)
    c.fingerprint = key
    c.title = title.strip()
    c.category = category
    c.description = description.strip()
    c.extra = extra
    c.activity_date = activity_date
    c.submitted = t
    c.status = "PENDING_VERIFICATION"
    c.audit = [*c.audit, dict(status=c.status, at=t.isoformat(), actor=user.id)]
    c.notes = ""
    c.reviewed = None
    c.reviewer = None
    db.flush()
    for file in files:
        c.documents.append(storage.store(db, file))
    db.flush()
    alert(
        db,
        user.id,
        "ACHIEVEMENT_SUBMITTED",
        f"Achievement #{c.id} submitted",
        f"rewards/claims/{c.id}",
        f"requests/{c.id}",
    )
    return pack(c)


@router.get("/achievements")
@router.get("/admin/achievements", dependencies=[Depends(require_admin)])
def claims(
    status: str = "",
    search: str = "",
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    from app.models.user import User

    admin = user.role == "ADMIN"
    q = select(Claim).join(User, User.id == Claim.user_id)
    if not admin:
        q = q.where(Claim.user_id == user.id)
    if status:
        q = q.where(Claim.status == status)
    if search:
        q = q.where(
            Claim.title.ilike(f"%{search}%")
            | User.name.ilike(f"%{search}%")
            | User.email.ilike(f"%{search}%")
        )
    rows = db.scalars(
        q.order_by(Claim.submitted if admin else Claim.submitted.desc(), Claim.id)
        .limit(20)
        .offset(offset)
    ).all()
    return details(db, rows, admin)


def details(db, rows, admin):
    if not admin:
        return [pack(c) for c in rows]
    hashes = [d.digest for c in rows for d in c.documents]
    dup = set(
        db.scalars(
            select(Document.digest)
            .where(Document.digest.in_(hashes))
            .group_by(Document.digest)
            .having(func.count(func.distinct(Document.claim_id)) > 1)
        )
    )
    related = {}
    for uid, cid, title, status in db.execute(
        select(Claim.user_id, Claim.id, Claim.title, Claim.status)
        .where(Claim.user_id.in_([c.user_id for c in rows]))
        .order_by(Claim.id.desc())
    ):
        related.setdefault(uid, []).append(dict(id=cid, title=title, status=status))
    return [
        pack(c, dup, [r for r in related[c.user_id] if r["id"] != c.id][:8])
        for c in rows
    ]


def authorized(db, user, cid):
    c = db.get(Claim, cid)
    if not c or user.role != "ADMIN" and user.id != c.user_id:
        raise AppError("Application not found", 404)
    return c


@router.get("/achievements/{cid}")
def detail(cid: int, user=Depends(get_current_user), db=Depends(get_db)):
    return details(db, [authorized(db, user, cid)], user.role == "ADMIN")[0]


@router.get("/achievements/{cid}/documents/{did}")
def download(cid: int, did: int, user=Depends(get_current_user), db=Depends(get_db)):
    c = authorized(db, user, cid)
    d = next((d for d in c.documents if d.id == did), None)
    if not d or not storage.path(d.storage_key).is_file():
        raise AppError("Document unavailable", 404)
    return FileResponse(
        storage.path(d.storage_key),
        filename=d.filename,
        media_type=d.mime,
        headers={
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/admin/achievements/{cid}/documents/{did}/preview")
def preview(cid: int, did: int, user=Depends(require_admin), db=Depends(get_db)):
    from io import BytesIO

    from fastapi.responses import Response
    from PIL import Image

    c = authorized(db, user, cid)
    d = next((d for d in c.documents if d.id == did and d.current), None)
    if (
        not d
        or not d.mime.startswith("image/")
        or not storage.path(d.storage_key).is_file()
    ):
        raise AppError("Image preview unavailable", 404)
    with Image.open(storage.path(d.storage_key)) as image:
        image.thumbnail((1200, 1200))
        output = BytesIO()
        image.convert("RGB").save(output, "JPEG")
    return Response(
        output.getvalue(),
        media_type="image/jpeg",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


def action(db, c, user, status, notes):
    t = now()
    c.status = status
    c.notes = notes
    c.audit = [
        *c.audit,
        dict(status=status, at=t.isoformat(), actor=user.id, notes=notes),
    ]
    if user.role == "ADMIN":
        c.reviewed = t
        c.reviewer = user.id
    alert(
        db,
        c.user_id,
        "ACHIEVEMENT_" + status,
        f"Achievement #{c.id}: {status.replace('_', ' ').lower()}",
        f"rewards/claims/{c.id}",
    )


@router.post("/achievements/{cid}/withdraw")
def withdraw(cid: int, user=Depends(student), db=Depends(get_db)):
    c = lock(db, Claim, cid)
    if c.user_id != user.id:
        raise AppError("Forbidden", 403)
    if c.status not in ["PENDING_VERIFICATION", "RESUBMISSION_REQUIRED"]:
        raise AppError("Cannot withdraw", 409)
    action(db, c, user, "WITHDRAWN", "")
    return pack(c)


class Decision(BaseModel):
    status: Literal["APPROVED", "REJECTED", "RESUBMISSION_REQUIRED"]
    notes: str = Field("", max_length=500)
    amount: Decimal | None = Field(None, gt=0, decimal_places=2)
    days: int | None = Field(None, ge=1, le=3650)


@router.post("/admin/achievements/{cid}/review")
def review(cid: int, data: Decision, user=Depends(require_admin), db=Depends(get_db)):
    c = lock(db, Claim, cid)
    if c.user_id == user.id:
        raise AppError("Cannot review your own claim", 403)
    if c.status == data.status == "APPROVED":
        return pack(c)
    if c.status != "PENDING_VERIFICATION":
        raise AppError("Already reviewed", 409)
    cfg = rules(db)
    if data.status == "APPROVED":
        if not data.amount or data.amount > cfg.maximum_reward:
            raise AppError("Enter an eligible reward amount", 422)
        c.coupon = issue(
            db,
            c.user_id,
            data.amount,
            data.days or cfg.achievement_days,
            claim=c.id,
            actor=user.id,
        )
    elif len(data.notes.strip()) < 5:
        raise AppError("Explain your decision", 422)
    action(db, c, user, data.status, data.notes.strip())
    return pack(c)


@router.get("/rewards/estimate")
def estimate(
    amount: Decimal = Query(gt=0, decimal_places=2, max_digits=10),
    user=Depends(student),
    db=Depends(get_db),
):
    from app.services.rewards import plan

    parts = plan(db, user.id, amount, rules(db))
    return [
        dict(source=c.source, amount=value, expires=utc(c.expires), code=c.public_id)
        for c, value in parts
    ]


@router.get("/rewards/wallet")
def wallet(
    status: str = "",
    offset: int = Query(0, ge=0),
    user=Depends(student),
    db=Depends(get_db),
):
    return balance(db, user.id, status=status, offset=offset)


@router.get("/admin/rewards")
def management(
    source: str = "",
    status: str = "",
    search: str = "",
    start: date | None = None,
    end: date | None = None,
    offset: int = Query(0, ge=0),
    user=Depends(require_admin),
    db=Depends(get_db),
):
    return balance(db, None, source, start, end, search, status, offset)


class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


@router.post("/admin/rewards/{cid}/revoke")
def revoke(cid: int, data: Reason, user=Depends(require_admin), db=Depends(get_db)):
    c = lock(db, Coupon, cid)
    amount = usable(c, now())
    if not amount or c.reserved or len(data.reason.strip()) < 5:
        raise AppError(
            "Only unreserved active credit may be revoked with a reason", 409
        )
    c.reason = data.reason.strip()
    c.remaining = 0
    c.next_check = None
    log(db, c, "REVOKE", amount, c.reason, actor=user.id)
    alert(
        db,
        c.user_id,
        "REWARD_REVOKED",
        "Reward revoked. View the reason in Rewards.",
        "rewards",
    )
    return {"revoked": amount}
