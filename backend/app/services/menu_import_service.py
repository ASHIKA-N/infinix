import hmac
import json
import re
import unicodedata
from collections import Counter
from decimal import Decimal
from difflib import SequenceMatcher
from hashlib import sha256
from typing import Literal

from pydantic import Field, StrictBool, StrictInt
from sqlalchemy import select

from app.core.exceptions import AppError
from app.models.menu_item import MenuItem
from app.models.operations import now
from app.repositories.menu_repository import MenuRepository
from app.schemas.menu import MenuItemCreate, MenuItemUpdate
from app.services.auth_service import digest as sign
from app.services.menu_extraction import Extraction, Strict, price_of
from app.services.menu_service import MenuService


def key(name):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", name).casefold())
    )


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def catalog(db, lock=False):
    q = select(MenuItem).order_by(MenuItem.id)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    return [
        dict(
            id=i.id,
            name=i.name,
            price=str(i.price),
            category=i.category,
            is_available=i.is_available,
            stock=i.stock,
            archived=i.archived,
        )
        for i in db.scalars(q)
    ]


def compare(original, menu):
    data = Extraction.model_validate(original)
    rows = []
    names = [
        (i.name or "") + (" - " + i.portion if i.portion else "")
        for i in data.menu_items
    ]
    counts = Counter(map(key, names))
    for index, (name, i) in enumerate(zip(names, data.menu_items)):
        k = key(name)
        exact = [m for m in menu if key(m["name"]) == k]
        matched = exact[0] if len(exact) == 1 and not exact[0]["archived"] else None
        suggested = (
            []
            if matched
            else [
                m["id"]
                for m in menu
                if not m["archived"]
                and k
                and SequenceMatcher(None, k, key(m["name"])).ratio() >= 0.84
            ][:4]
        )
        price = price_of(i)
        warnings = []
        if i.review_reason:
            warnings.append(i.review_reason)
        if i.needs_review or data.image_quality != "READABLE":
            warnings.append("Check against the board")
        if not price:
            warnings.append("Missing or unverifiable price")
        if not i.name:
            warnings.append("Check the name")
        if i.category_inferred:
            warnings.append("Category inferred")
        if not matched and not i.category:
            warnings.append("Choose a category")
        ambiguous = bool(suggested or counts[k] > 1 or exact and not matched)
        if ambiguous:
            warnings.append("Resolve duplicate or archived match")
        if matched and matched["stock"] == 0:
            warnings.append("Zero stock · manage separately")
        if ambiguous:
            action = "POSSIBLE_DUPLICATE"
        elif warnings:
            action = "NEEDS_REVIEW"
        elif not matched:
            action = "NEW_ITEM"
        elif Decimal(price) != Decimal(matched["price"]):
            action = "PRICE_CHANGED"
        elif (
            i.availability != "UNSPECIFIED"
            and (i.availability == "AVAILABLE") != matched["is_available"]
        ):
            action = "AVAILABILITY_SUGGESTION"
        else:
            action = "UNCHANGED"
        rows.append(
            dict(
                index=index,
                action=action,
                matched=matched,
                suggested=suggested,
                warnings=warnings,
                name=name,
                price=price,
                category=i.category,
                availability=i.availability,
                observed=i.observed_text,
                diet=i.diet,
            )
        )
    return rows


class Row(Strict):
    index: StrictInt | None = Field(ge=0)
    target: StrictInt | Literal["new"]
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    price: Decimal = Field(gt=0, le=10000, decimal_places=2)
    is_available: StrictBool
    verified: StrictBool


class Proposal(Strict):
    version: str
    rows: list[Row] = Field(max_length=120)
    mode: Literal["merge", "replace"]
    pause: list[StrictInt] = Field(max_length=1000)


class Confirmation(Proposal):
    confirm: StrictBool
    preview: str = Field(pattern=r"^[0-9a-f]{64}$")


def review(record, proposal, menu):
    if record.status != "READY_FOR_REVIEW":
        raise AppError("This import is no longer open", 409)
    if proposal.version != digest(menu):
        raise AppError("Menu changed. Reload current prices and review again.", 409)
    existing = {m["id"]: m for m in menu}
    candidates = compare(record.extraction, menu)
    seen = set()
    names = {key(m["name"]) for m in menu}
    selected = set()
    changes = []
    unchanged = 0
    for r in proposal.rows:
        if r.index is not None:
            if r.index >= len(candidates) or r.index in seen:
                raise AppError("Invalid or repeated candidate", 422)
            seen.add(r.index)
            candidate = candidates[r.index]
            if candidate["warnings"] and not r.verified:
                raise AppError("Verify all flagged rows before publishing", 422)
        if not key(r.name) or not key(r.category):
            raise AppError("Enter a valid name and category", 422)
        values = r.model_dump(
            include={"name", "price", "category", "is_available"}, mode="json"
        )
        values["price"] = f"{r.price:.2f}"
        if r.target == "new":
            if key(r.name) in names:
                raise AppError(
                    "Duplicate name. Match an existing dish or rename it.", 422
                )
            names.add(key(r.name))
            changes.append(dict(kind="create", index=r.index, after=values))
        else:
            before = existing.get(r.target)
            if not before or before["archived"] or r.target in selected:
                raise AppError("Select a distinct active dish for each match", 422)
            selected.add(r.target)
            if key(before["name"]) != key(r.name):
                raise AppError(
                    "Use the matched dish name or create a separate dish", 422
                )
            if before["stock"] == 0 and r.is_available and not before["is_available"]:
                raise AppError("Update zero stock separately", 422)
            values["name"] = before["name"]
            diff = {k: v for k, v in values.items() if before[k] != v}
            if diff:
                changes.append(
                    dict(kind="update", index=r.index, before=before, after=diff)
                )
            else:
                unchanged += 1
    if proposal.pause and proposal.mode != "replace":
        raise AppError("Select replacement mode before pausing missing dishes", 422)
    detected = {c["matched"]["id"] for c in candidates if c["matched"]}
    for mid in proposal.pause:
        m = existing.get(mid)
        if (
            not m
            or m["archived"]
            or not m["is_available"]
            or mid in selected
            or mid in detected
        ):
            raise AppError("Only missing active dishes can be paused", 422)
        selected.add(mid)
        changes.append(dict(kind="pause", before=m, after={"is_available": False}))
    if not changes:
        raise AppError("No changes selected", 422)
    new = sum(c["kind"] == "create" for c in changes)
    return dict(
        changes=changes,
        new=new,
        updated=len(changes) - new,
        ignored=len(candidates) - len(seen),
        unchanged=unchanged,
        preview=sign(
            "menu-import:"
            + digest(
                [
                    record.id,
                    record.administrator_id,
                    proposal.version,
                    changes,
                    sorted(seen),
                    proposal.mode,
                ]
            )
        ),
    )


def publish(db, record, data):
    if not data.confirm:
        raise AppError("Explicit confirmation required", 422)
    if record.status == "PUBLISHED":
        return record.result
    result = review(record, data, catalog(db, True))
    if not hmac.compare_digest(result["preview"], data.preview):
        raise AppError("Review this change set again", 409)
    service = MenuService(MenuRepository(db))
    for c in result["changes"]:
        if c["kind"] == "create":
            item = service.create(MenuItemCreate(description="", **c["after"]))
            db.flush()
        else:
            item = service.update(c["before"]["id"], MenuItemUpdate(**c["after"]))
        c["id"] = item.id
    record.result = result
    record.status = "PUBLISHED"
    record.published = now()
    db.flush()
    return result
