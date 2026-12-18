import asyncio
import threading
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.exceptions import AppError
from app.db.session import SessionLocal
from app.models.operations import Notice, now
from app.models.user import User
from app.services.auth_service import authenticate, settings

router = APIRouter()


class Connections:
    def __init__(self):
        self.clients = {}
        self.lock = threading.Lock()

    def publish(self, kind, uid, oid):
        with self.lock:
            for q, (loop, user, admin) in self.clients.items():
                if not admin and uid and user != uid:
                    continue
                payload = {
                    "type": kind,
                    "order_id": oid,
                    "id": uuid.uuid4().hex,
                    "timestamp": now().isoformat(),
                    "data": {"refresh": True},
                }
                if not loop.is_closed():
                    loop.call_soon_threadsafe(self.offer, q, payload)

    @staticmethod
    def offer(q, event):
        if not q.full():
            q.put_nowait(event)


hub = Connections()


def send(db, kind, order=None):
    db.info.setdefault("events", set()).add(
        (kind, order.user_id if order else None, order.id if order else None)
    )


def notify(db, order, kind, message):
    ids = [order.user_id, *db.scalars(select(User.id).where(User.role == "ADMIN"))]
    for uid in ids:
        db.add(
            Notice(
                user_id=uid,
                order_id=order.id,
                route="scheduled"
                if uid != order.user_id
                and order.scheduled_pickup_at
                and kind
                in ("ORDER_RESCHEDULED", "SCHEDULED_ORDER_OVERDUE", "PICKUP_AT_RISK")
                else None,
                message=f"#{order.id} · {message}",
            )
        )
    send(db, kind, order)
    send(db, "NOTIFICATION_CREATED", order)


@event.listens_for(Session, "after_commit")
def publish(db):
    for args in db.info.pop("events", ()):
        hub.publish(*args)


@event.listens_for(Session, "after_rollback")
def discard(db):
    db.info.pop("events", None)


def identity(token):
    with SessionLocal() as db:
        user = authenticate(db, token)
        return user.id, user.role == "ADMIN"


@router.websocket("/ws")
async def socket(ws: WebSocket):
    if ws.headers.get("origin") not in settings.origins:
        return await ws.close(code=4403)
    token = ws.cookies.get("trayline")
    q = asyncio.Queue(64)
    incoming = None
    outgoing = None
    try:
        user = await run_in_threadpool(identity, token)
        with hub.lock:
            allowed = (
                len(hub.clients) < 1000
                and sum(u == user[0] for _, u, _ in hub.clients.values()) < 12
            )
            if allowed:
                hub.clients[q] = (asyncio.get_running_loop(), *user)
        if not allowed:
            return await ws.close(code=4429)
        await ws.accept()
        await ws.send_json({"type": "SYNC"})
        incoming = asyncio.create_task(ws.receive_text())
        waiting = False
        while True:
            outgoing = asyncio.create_task(q.get())
            done, _ = await asyncio.wait(
                {incoming, outgoing},
                timeout=10 if waiting else 20,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if outgoing not in done:
                outgoing.cancel()
            if incoming in done:
                if incoming.result() != "PONG" or not waiting:
                    return await ws.close(code=4403)
                incoming = asyncio.create_task(ws.receive_text())
                waiting = False
                if outgoing not in done:
                    continue
            if not done and waiting:
                return await ws.close(code=4408)
            message = outgoing.result() if done else {"type": "PING"}
            if await run_in_threadpool(identity, token) != user:
                raise AppError("Session changed", 401)
            await ws.send_json(message)
            if not done:
                waiting = True
    except AppError:
        await ws.close(code=4401)
    except (WebSocketDisconnect, asyncio.TimeoutError, OSError):
        pass
    finally:
        for task in (incoming, outgoing):
            if task:
                task.cancel()
        with hub.lock:
            hub.clients.pop(q, None)
