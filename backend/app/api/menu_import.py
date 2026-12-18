from datetime import timedelta
from hashlib import sha256

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_admin
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.menu_import import MenuImport
from app.models.operations import now, utc
from app.services import menu_extraction
from app.services.gemini_service import reserve
from app.services.menu_import_service import (
    Confirmation,
    Proposal,
    catalog,
    compare,
    digest,
    publish,
    review,
)
from app.services.policy import rules
from app.services.rewards import lock

router = APIRouter(
    prefix="/api/admin/menu/imports",
    tags=["Smart menu import"],
    dependencies=[Depends(require_admin)],
)


def owned(db, uid, i, write=False):
    r = lock(db, MenuImport, i) if write else db.get(MenuImport, i)
    if not r or r.administrator_id != uid:
        raise AppError("Import not found", 404)
    return r


def info(r):
    return dict(
        id=r.id,
        administrator=r.administrator.name,
        created=utc(r.created),
        published=utc(r.published),
        model=r.model,
        status=r.status,
        images=r.images,
        error=r.error,
        count=len(r.extraction.get("menu_items", [])),
        warnings=r.extraction.get("warnings", []),
        quality=r.extraction.get("image_quality"),
        **{k: r.result.get(k, 0) for k in ("new", "updated", "ignored", "unchanged")},
    )


def detail(db, r):
    data = dict(**info(r), original=r.extraction, result=r.result)
    if r.status == "READY_FOR_REVIEW":
        menu = catalog(db)
        data.update(menu=menu, version=digest(menu), rows=compare(r.extraction, menu))
    return data


@router.get("")
def history(
    offset: int = Query(0, ge=0), user=Depends(require_admin), db=Depends(get_db)
):
    cfg = get_settings()
    rows = db.scalars(
        select(MenuImport)
        .where(MenuImport.administrator_id == user.id)
        .order_by(MenuImport.id.desc())
        .offset(offset)
        .limit(20)
    )
    return dict(
        enabled=cfg.menu_ai_import_enabled,
        max_images=cfg.menu_ai_max_images,
        max_mb=cfg.menu_ai_max_image_size_mb,
        history=[info(r) for r in rows],
    )


@router.get("/{i}")
def read(i: int, user=Depends(require_admin), db=Depends(get_db)):
    return detail(db, owned(db, user.id, i))


@router.post("")
def start(
    files: list[UploadFile] = File(), user=Depends(require_admin), db=Depends(get_db)
):
    cfg = get_settings()
    if not cfg.menu_ai_import_enabled:
        raise AppError("Menu extraction is disabled", 403)
    if not 1 <= len(files) <= cfg.menu_ai_max_images:
        raise AppError("Check the image count", 422)
    images = list(
        dict.fromkeys(
            menu_extraction.clean_image(f, cfg.menu_ai_max_image_size_mb) for f in files
        )
    )
    if sum(map(len, images)) > 14000000:
        raise AppError("Upload smaller images or fewer boards", 413)
    fingerprint = sha256(
        b"".join(sorted(sha256(image).digest() for image in images))
    ).hexdigest()
    # Persist the attempt and release database locks before calling the provider.
    with Session(db.get_bind(), expire_on_commit=False) as session:
        result = process(session, user.id, images, fingerprint, cfg)
        session.commit()
        return result


def process(db, uid, images, fingerprint, cfg):
    rules(db, True)
    recent = select(MenuImport).where(MenuImport.administrator_id == uid)
    cached = db.scalar(
        recent.where(
            MenuImport.digest == fingerprint,
            MenuImport.status.in_(["READY_FOR_REVIEW", "EXTRACTING"]),
        ).order_by(MenuImport.id.desc())
    )
    if cached:
        if cached.status == "READY_FOR_REVIEW":
            return detail(db, cached)
        if utc(cached.created) > now() - timedelta(minutes=2):
            raise AppError("Extraction already running. Check history shortly.", 409)
        cached.status = "FAILED"
        cached.error = "Extraction interrupted"
    if (
        db.scalar(
            select(func.count(MenuImport.id)).where(
                MenuImport.administrator_id == uid,
                MenuImport.created > now() - timedelta(minutes=1),
            )
        )
        >= cfg.menu_ai_per_minute
    ):
        raise AppError("Too many imports. Wait a minute before retrying.", 429)
    r = MenuImport(
        administrator_id=uid,
        status="EXTRACTING",
        model=cfg.gemini_model,
        images=len(images),
        digest=fingerprint,
    )
    db.add(r)
    db.flush()
    error = None
    if not cfg.gemini_api_key or not cfg.gemini_api_key.get_secret_value():
        error = "Gemini key unavailable. Check backend configuration or add dishes manually."
    elif not reserve(db, cfg.chatbot_daily_limit):
        error = "Daily AI limit reached. Use manual entry or retry tomorrow."
    else:
        try:
            extracted = menu_extraction.extract(images, cfg)
            r.extraction = extracted.model_dump(mode="json")
            if not extracted.menu_items or extracted.image_quality == "UNREADABLE":
                error = "No readable menu. Try a clearer image."
        except Exception as exc:
            error = {
                429: "Gemini quota reached. Retry later.",
                403: "Gemini access denied. Check backend configuration.",
                401: "Gemini credentials rejected.",
            }.get(
                getattr(exc, "code", None),
                "Could not read a valid Gemini response. Check the image and service, then retry.",
            )
    r.error = error
    r.status = "FAILED" if error else "READY_FOR_REVIEW"
    db.flush()
    return detail(db, r)


@router.post("/{i}/preview")
def preview(i: int, data: Proposal, user=Depends(require_admin), db=Depends(get_db)):
    return review(owned(db, user.id, i), data, catalog(db))


@router.post("/{i}/publish")
def apply_import(
    i: int, data: Confirmation, user=Depends(require_admin), db=Depends(get_db)
):
    rules(db, True)
    return publish(db, owned(db, user.id, i, True), data)


@router.post("/{i}/discard")
def discard(i: int, user=Depends(require_admin), db=Depends(get_db)):
    r = owned(db, user.id, i, True)
    if r.status not in ["READY_FOR_REVIEW", "FAILED", "DISCARDED"]:
        raise AppError("Cannot discard this import", 409)
    r.status = "DISCARDED"
    return info(r)
