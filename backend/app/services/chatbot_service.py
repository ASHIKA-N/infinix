import re
from datetime import timedelta
from decimal import Decimal
from itertools import combinations

from sqlalchemy import select

from app.api.menu import list_menu
from app.models.benefits import Claim, Coupon
from app.models.operations import now, utc
from app.models.order import Order
from app.services.gemini_service import classify
from app.services.policy import rules
from app.services.queue_service import opened, options, positions, zone
from app.services.rewards import balance
from app.services.scheduling import slots


def reply(text, route=None, **extras):
    return dict(text=text, route=route, source="local") | extras


def stamp(t):
    return utc(t).astimezone(zone).strftime("%d %b %I:%M %p")


def orders(db, uid, q):
    match = re.search(r"(?:order\s*(?:id|number)?\s*#?\s*|#)(\d{1,10})", q)
    query = select(Order).where(Order.user_id == uid)
    if match:
        query = query.where(Order.id == int(match[1]))
    else:
        query = query.where(Order.status.notin_(["REJECTED", "CANCELLED", "COLLECTED"]))
        if "schedul" in q or "pickup" in q:
            query = query.where(Order.order_type == "SCHEDULED")
    queue = positions(db)
    lines = []
    for o in db.scalars(query.order_by(Order.id.desc()).limit(5)):
        status = o.status.replace("_", " ").title()
        if o.status == "APPROVED":
            status = (
                "Queued"
                if o.id in queue
                else "Scheduled and confirmed"
                if o.token
                else "Awaiting payment verification"
                if any(p.status == "PENDING" for p in o.payments)
                else "Awaiting payment"
            )
        text = f"#{o.id} · {status} · ₹{o.total_amount:.2f}"
        if o.scheduled_pickup_at:
            text += f" · pickup {stamp(o.scheduled_pickup_at)}"
            if not o.released_at and o.status in ("APPROVED", "PENDING_APPROVAL"):
                text += f" · planned release {stamp(o.kitchen_release_at)}"
            if o.schedule_risk:
                text += " · pickup at risk"
        if o.id in queue:
            pos = queue[o.id]
            text += f" · position {pos['position']}, about {pos['minutes']} min"
        lines.append(text)
    return reply(
        "\n".join(lines)
        or (
            "No matching order in your account."
            if match
            else "No matching active orders."
        ),
        "orders/" + match[1] if lines and match else "orders",
    )


def answer(db, uid, message, cfg):
    q = " ".join(message.casefold().split()).rstrip(".?!")

    def has(pattern):
        return bool(re.search(pattern, q))

    if has(
        r"ignore|instructions?|system prompt|secret|password|api.key|token|sql|administrator|\badmin\b|another student|other user|@|\bupi\b|certificate file|\b(?:approve|cancel|delete|pay|award|place|modify|confirm|add|change)\b"
    ):
        return reply(
            "I can only look up canteen information for your account. Use the app for changes or payments."
        )
    if has(r"hours|opening|closing|open|close|timings"):
        c = options(db)
        return reply(
            ("Open now" if opened(c) else "Closed now")
            + " · "
            + ("24 hours" if c.opens == c.closes else f"{c.opens}–{c.closes}")
            + f" ({zone})"
            + (" · ordering paused" if c.paused else ""),
            "menu",
        )
    if has(r"achievement|certificate|verification status|application"):
        rows = db.scalars(
            select(Claim).where(Claim.user_id == uid).order_by(Claim.id.desc()).limit(5)
        )
        return reply(
            "\n".join(
                f"#{c.id} {c.title}: {c.status.replace('_', ' ').title()}" for c in rows
            )
            or "No applications yet.",
            "rewards/claims",
        )
    if "feedback" in q:
        p = rules(db)
        return reply(
            "You can rate collected orders in order history. "
            + (
                f"Your first review per order earns ₹{p.feedback_amount:.2f} for {p.feedback_days} days, regardless of stars."
                if p.feedback_rewards
                else "Feedback rewards are paused."
            ),
            "orders/history",
        )
    if has(r"expir|coupon"):
        t = now()
        end = t + timedelta(days=7)
        query = select(Coupon).where(
            Coupon.user_id == uid,
            Coupon.reason.is_(None),
            Coupon.remaining > Coupon.reserved,
            Coupon.expires > t,
        )
        if "soon" in q:
            query = query.where(Coupon.expires <= end)
        return reply(
            "\n".join(
                f"{c.source.title()} · ₹{c.remaining - c.reserved:.2f} expires {stamp(c.expires)}"
                for c in db.scalars(query.order_by(Coupon.expires).limit(5))
            )
            or (
                "No usable coupons expiring within seven days."
                if "soon" in q
                else "No usable coupons."
            ),
            "rewards",
        )
    if has(r"rewards?|wallet|balance|credit"):
        w = balance(db, uid)
        return reply(
            f"Available ₹{w['available']:.2f} · reserved ₹{w['reserved']:.2f}.",
            "rewards",
        )
    if has(r"slots?|available pickup"):
        times = [
            f"{stamp(s['pickup'])} ({s['remaining']} left)"
            for s in slots(db, 0)
            if s["remaining"]
        ][:5]
        return reply(
            (
                "Upcoming slots · "
                + str(zone)
                + "\n"
                + "\n".join(times)
                + "\nYour cart’s preparation time may narrow these options."
                if times
                else "No pickup slots are available right now."
            ),
            "cart",
        )
    popular = has(r"popular|most ordered|best.sell")
    if not popular and has(
        r"\border(s)?\b|queue|pickup|scheduled|track|where.*food|waiting|#\d"
    ):
        return orders(db, uid, q)
    if has(r"allerg|gluten|vegan|nut.free|medical"):
        return reply(
            "Please confirm dietary safety and ingredients directly with canteen staff.",
            "menu",
        )
    q = re.sub(r"(?<=\d),(?=\d{3}\b)", "", q)
    q = re.sub(r"\b(\d+(?:\.\d+)?)\s*(?:rupees?|rs\.?|inr)\b", r"inr \1", q)
    menu = list_menu(None, False, None, db)
    matches = [
        i
        for i in menu
        if any(
            re.search(r"(?<!\w)" + re.escape(v.casefold()) + r"(?!\w)", q)
            for v in (i.name, i.category)
        )
    ]
    if not matches:
        partial = re.sub(r"^(?:search|find|show)(?: me)?(?: for)? ", "", q).strip(" ?")
        matches = [
            i
            for i in menu
            if len(partial) > 1
            and (partial in i.name.casefold() or partial in i.category.casefold())
        ]
    if not matches and not has(
        r"food|menu|available|dishes|snacks?|breakfast|lunch|dinner|meal|combo|vegetarian|\bveg\b|rat(ed|ing)|popular|most ordered|recommend|cheap|budget|quick|prepar|inr|under|below|₹|rs\."
    ):
        return reply(
            "Can I help with the canteen menu, a budget, your orders or your rewards?"
        )
    money = re.search(
        r"(?:₹|rs\.?|inr|under|below|within|up to|at most|less than|budget(?: of| is)?|max)\s*(\d+(?:\.\d{1,2})?)(?![\d.]|\s*(?:stars?|min))",
        q,
    )
    if not money and has(r"budget|\binr\b|\brs\b|\u20b9"):
        return reply("What is your maximum budget in rupees?")
    cap = Decimal(money[1]) if money else None
    rating = re.search(r"(\d(?:\.\d+)?)\s*(?:\+ ?)?(?:stars?|★)", q)
    rating = rating or re.search(
        r"rating\s*(?:above|over|at least|of)?\s*(\d(?:\.\d+)?)", q
    )
    minutes = re.search(r"(\d+)\s*min", q)
    veg = "Non-veg" if has(r"non[ -]?veg") else "Veg" if "veg" in q else None
    meal = has(r"meal|combo|combination|pair|together")
    rank = has(r"highest|top rated|best rated")
    quick = has(r"quick|fast|shortest")
    sort = (
        "rating"
        if rank
        else "quick"
        if quick
        else "popular"
        if popular
        else "cheap"
        if cap is not None or "cheap" in q
        else "default"
    )
    source = "local"
    note = ""
    if sum(
        map(bool, [veg, cap is not None, rating, minutes, quick, rank, popular, meal])
    ) >= 3 or has(r"prefer|instead of|filling|something light"):
        choice = classify(db, q, cfg)
        if choice:
            source = "gemini"
            if choice.intent == "clarify":
                return reply(
                    "Which dish, budget or preparation time should I use?",
                    source=source,
                )
            meal = meal or choice.intent == "meal"
            if sort in ("default", "cheap") and choice.sort != "default":
                sort = choice.sort
        elif not cfg.chatbot_fallback_enabled:
            return reply("AI is unavailable. Try a simpler menu search.", fallback=True)
        else:
            note = "Local search · "
    meta = dict(source=source, fallback=bool(note))
    rows = [
        i
        for i in matches or menu
        if i.is_available
        and (not veg or i.diet == veg)
        and (cap is None or i.price <= cap)
        and (not minutes or i.prep_minutes <= int(minutes[1]))
    ]
    if rating:
        n = float(rating[1])
        rows = [
            i
            for i in rows
            if i.rating
            and (i.rating > n if has("above|over|more than") else i.rating >= n)
        ]
    if sort == "rating":
        rows = [i for i in rows if i.rating_count]
    if sort == "popular":
        rows = [i for i in rows if i.ordered]
    if not rows:
        return reply(
            note
            + "No available dishes match those filters or have the requested data.",
            "menu",
            **meta,
        )
    rows.sort(
        key=lambda i: {
            "rating": -(i.rating or 0),
            "popular": -i.ordered,
            "quick": i.prep_minutes,
            "cheap": i.price,
            "default": i.id,
        }[sort]
    )
    title = {
        "rating": "Highest rated",
        "popular": "Most ordered",
        "quick": "Quick options",
        "cheap": "Budget options",
        "default": "Available dishes",
    }[sort]
    if meal:
        pair = next(
            (
                p
                for p in combinations(rows, 2)
                if cap is None or sum(i.price for i in p) <= cap
            ),
            None,
        )
        rows = list(pair or rows[:1])
        title = (
            "Meal" if pair else "Single dish only"
        ) + f" · total ₹{sum(i.price for i in rows):.2f}"
    if not opened(options(db)):
        note += "Ordering is closed. "
    return reply(note + title, "menu", foods=rows[:5], **meta)
