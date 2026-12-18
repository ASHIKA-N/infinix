import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from starlette.websockets import WebSocketDisconnect

from app import realtime
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.digital_token import DigitalToken
from app.models.menu_item import MenuItem
from app.models.operations import Counter, LoginSession, now
from app.models.user import User
from app.services import google_auth_service as google
from app.services.auth_service import digest, hash_password, settings
from app.services.queue_service import zone


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'tray.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, autoflush=False, expire_on_commit=False)
    with Session.begin() as db:
        pwd = hash_password("secret-123")
        for name in ["a", "b", "manager"]:
            db.add(
                User(
                    email=name + "@campus.edu",
                    role="ADMIN" if name == "manager" else "STUDENT",
                    password_hash=pwd,
                    name=name,
                )
            )
        db.add(
            MenuItem(
                name="Soup", price=30, category="Lunch", description="Tomato", stock=4
            )
        )

    def dependency():
        with Session.begin() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, dependency)
    monkeypatch.setattr(realtime, "SessionLocal", Session)
    yield Session
    engine.dispose()


def login(c, name="a"):
    r = c.post(
        "/api/auth/login",
        json={"email": name + "@campus.edu", "password": "secret-123"},
    )
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def create(c, h, key=None, method="COUNTER", quantity=1):
    return c.post(
        "/api/orders",
        headers=h,
        json={
            "method": method,
            "key": key,
            "items": [{"menu_item_id": 1, "quantity": quantity, "expected_price": 30}],
        },
    )


def change(c, h, oid, status="APPROVED", reason=None):
    return c.patch(
        f"/api/admin/orders/{oid}/status",
        headers=h,
        json={"status": status, "reason": reason},
    )


@pytest.fixture
def identity(monkeypatch):
    claims = dict(
        aud="test-client",
        email_verified=True,
        iss="https://accounts.google.com",
        exp=time.time() + 600,
        sub="subject",
        name="Alex",
        email="alex@campus.edu",
    )
    monkeypatch.setattr(settings, "google_client_id", "test-client")
    monkeypatch.setattr(
        google.id_token, "verify_oauth2_token", lambda token, request, audience: claims
    )
    return claims


@pytest.mark.parametrize(
    "invalid",
    [
        {"aud": "wrong"},
        {"iss": "unknown"},
        {"email_verified": False},
        {"exp": 1},
        {"sub": ""},
    ],
)
def test_google_rejects_invalid_claims(client, isolated, identity, invalid):
    identity.update(invalid)
    assert (
        client.post("/api/auth/google", json={"credential": "mock"}).status_code == 401
    )


def test_google_invalid_signature(client, isolated, identity, monkeypatch):
    def reject(*args):
        raise ValueError()

    monkeypatch.setattr(google.id_token, "verify_oauth2_token", reject)
    assert (
        client.post("/api/auth/google", json={"credential": "mock"}).status_code == 401
    )


def test_google_first_return_link_domain(client, isolated, identity, monkeypatch):
    def post(**options):
        return client.post("/api/auth/google", json={"credential": "mock", **options})

    assert post(role="ADMIN").status_code == 422
    first = post().json()["user"]
    assert first["role"] == "STUDENT"
    identity.update(email="new@campus.edu", name="New Name")
    again = post().json()["user"]
    assert first["id"] == again["id"] and again["name"] == "New Name"
    identity.update(email="a@campus.edu", sub="other")
    assert post().status_code == 409
    assert post(link_password="wrong").status_code == 409
    assert post(link_password="secret-123").json()["user"]["id"] == 1
    monkeypatch.setattr(settings, "allowed_student_email_domains", "other.edu")
    assert post().status_code == 403


def test_cookie_csrf_expiry_logout(client, isolated):
    headers = {"X-Trayline": "1", "Origin": settings.origins[0]}

    def start():
        return client.post(
            "/api/auth/login",
            headers=headers,
            json={"email": "a@campus.edu", "password": "secret-123"},
        )

    r = start()
    assert "HttpOnly" in r.headers["set-cookie"] and "access_token" not in r.json()
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    start()
    with isolated.begin() as db:
        db.get(LoginSession, digest(client.cookies["trayline"])).expires = (
            now() - timedelta(seconds=3)
        )
    assert client.get("/api/auth/me").status_code == 401


def test_stock_queue_cancellation_counter_and_retry(client, isolated):
    a, b, m = login(client), login(client, "b"), login(client, "manager")
    first = create(client, a, "checkout1").json()
    assert not first["queue"] and not first["token_code"]
    assert create(client, a, "checkout1").json()["id"] == first["id"]
    assert create(client, a, "checkout1", quantity=2).status_code == 409
    assert change(client, a, 1).status_code == 403
    assert change(client, m, 1).json()["token_code"] == "C001"
    assert change(client, m, 1).status_code == 409
    for endpoint in ("", "/token", "/payment"):
        assert client.get("/api/orders/1" + endpoint, headers=b).status_code == 403
    create(client, b, quantity=3)
    o = change(client, m, 2).json()
    assert o["queue"]["position"] == 2 and o["queue"]["minutes"] > 0
    assert not client.get("/api/menu").json()[0]["is_available"]
    assert create(client, b).status_code == 409
    assert client.post("/api/orders/1/cancel", headers=a).status_code == 200
    assert client.get("/api/menu").json()[0]["stock"] == 1
    assert client.get("/api/orders/2", headers=b).json()["queue"]["position"] == 1
    assert (
        client.get("/api/admin/tokens/C001", headers=m).json()["status"] == "CANCELLED"
    )
    assert change(client, m, 2, "PREPARING").status_code == 200
    assert change(client, m, 2, "READY").json()["queue"] is None
    assert change(client, m, 2, "COLLECTED").status_code == 409
    assert (
        client.post("/api/admin/orders/2/counter", headers=m).json()["status"]
        == "SUCCESS"
    )
    assert client.post("/api/tokens/C002/redeem", headers=m).status_code == 200
    assert client.get("/api/admin/summary", headers=m).json()["completed_today"] == 1
    assert (
        client.get("/api/orders?view=history&search=C002", headers=b).json()[0]["id"]
        == 2
    )


def test_rejection_and_eligibility(client, isolated):
    a, m = login(client), login(client, "manager")
    create(client, a, method="UPI")
    assert change(client, m, 1, "REJECTED").status_code == 422
    assert change(client, m, 1, "REJECTED", "Sold out").status_code == 200
    assert (
        client.get("/api/orders/1", headers=a).json()["rejection_reason"] == "Sold out"
    )
    assert (
        client.post(
            "/api/orders/1/payment", headers=a, json={"upi_id": "demo@upi"}
        ).status_code
        == 409
    )
    assert change(client, m, 1).status_code == 409
    create(client, a, method="UPI")
    assert change(client, m, 2).json()["queue"] is None
    assert change(client, m, 2, "PREPARING").status_code == 409
    assert client.get("/api/notifications", headers=a).json()
    assert (
        client.patch(
            "/api/admin/settings", headers=m, json={"paused": True}
        ).status_code
        == 200
    )
    assert create(client, a).status_code == 409
    assert client.get("/api/orders/2", headers=a).status_code == 200


def test_concurrent_approvals_and_daily_sequence(client, isolated, monkeypatch):
    a, m = login(client), login(client, "manager")
    for _ in range(4):
        assert create(client, a).status_code == 201
    with isolated.begin() as db:
        db.add(Counter(day=now().astimezone(zone).date(), number=999))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda oid: change(client, m, oid), [1, 1, 2, 3]))
    assert sorted(r.status_code for r in results) == [200, 200, 200, 409]
    assert sorted(r.json()["token_code"] for r in results if r.status_code == 200) == [
        "C1000",
        "C1001",
        "C1002",
    ]
    from app.services import token_service

    monkeypatch.setattr(token_service, "now", lambda: now() + timedelta(days=1))
    assert change(client, m, 4).json()["token_code"] == "C001"
    with isolated() as db:
        assert len(list(db.scalars(select(DigitalToken)))) == 4


def test_concurrent_stock_reservation(client, isolated):
    a, m = login(client), login(client, "manager")
    for _ in range(2):
        create(client, a, quantity=3)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda oid: change(client, m, oid), [1, 2]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert client.get("/api/menu").json()[0]["stock"] == 1


def test_socket_scope_and_reconnect(client, isolated):
    origin = {"Origin": settings.origins[0]}
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers=origin):
            pass
    a, m = login(client), login(client, "manager")

    def socket(h):
        return client.websocket_connect(
            "/ws",
            headers={**origin, "Cookie": "trayline=" + h["Authorization"].split()[1]},
        )

    with socket(a) as student, socket(m) as staff:
        assert student.receive_json()["type"] == staff.receive_json()["type"] == "SYNC"
        create(client, a)
        for ws in [student, staff]:
            assert {ws.receive_json()["type"] for _ in range(2)} == {
                "ORDER_CREATED",
                "NOTIFICATION_CREATED",
            }
        change(client, m, 1)
        events = {student.receive_json()["type"] for _ in range(5)}
        assert {"ORDER_APPROVED", "QUEUE_UPDATED", "TOKEN_GENERATED"} <= events
    with socket(a) as again:
        assert again.receive_json()["type"] == "SYNC"
    assert not realtime.hub.clients


def test_mock_google_end_to_end(client, isolated, identity):
    result = client.post("/api/auth/google", json={"credential": "mock"})
    student = {"Authorization": "Bearer " + result.json()["access_token"]}
    admin = login(client, "manager")
    order = create(client, student, method="UPI").json()
    oid = order["id"]
    assert order["status"] == "PENDING_APPROVAL"
    payment = f"/api/orders/{oid}/payment"
    assert (
        client.post(payment, headers=student, json={"upi_id": "demo@upi"}).status_code
        == 409
    )
    assert change(client, admin, oid).status_code == 200
    receipt = client.post(payment, headers=student, json={"upi_id": "demo@upi"}).json()
    assert receipt["token_code"] == "C001"
    tracked = client.get(f"/api/orders/{oid}", headers=student).json()
    assert tracked["queue"]["position"] == 1
    for stage in ["PREPARING", "READY"]:
        assert change(client, admin, oid, stage).json()["status"] == stage
    assert (
        client.get("/api/admin/tokens/C001", headers=admin).json()["order_status"]
        == "READY"
    )
    assert (
        client.post("/api/tokens/C001/redeem", headers=admin).json()["status"]
        == "REDEEMED"
    )
    final = client.get("/api/orders?view=history", headers=student).json()[0]
    assert [h["status"] for h in final["history"]] == [
        "PENDING_APPROVAL",
        "APPROVED",
        "PREPARING",
        "READY",
        "COLLECTED",
    ]
    assert client.get("/api/orders?view=active", headers=student).json() == []


def test_parallel_same_checkout_and_payment(client, isolated):
    s, a = login(client), login(client, "manager")
    with ThreadPoolExecutor(2) as pool:
        orders = list(
            pool.map(lambda _: create(client, s, "same-order", "UPI"), range(2))
        )
        assert [r.json()["id"] for r in orders] == [1, 1]
        assert change(client, a, 1).status_code == 200
        receipts = list(
            pool.map(
                lambda _: client.post(
                    "/api/orders/1/payment", headers=s, json={"upi_id": "demo@upi"}
                ),
                range(2),
            )
        )
        assert [r.json()["id"] for r in receipts] == [1, 1]
        assert [r.json()["token_code"] for r in receipts] == ["C001", "C001"]


def test_price_review_and_archived_history(client, isolated):
    s, a = login(client), login(client, "manager")
    create(client, s)
    assert (
        client.patch(
            "/api/admin/menu/1", headers=a, json={"price": 45, "name": "Hot soup"}
        ).status_code
        == 200
    )
    assert create(client, s).status_code == 409
    assert client.delete("/api/admin/menu/1", headers=a).status_code == 409
    assert (
        client.patch(
            "/api/admin/menu/1", headers=a, json={"archived": True}
        ).status_code
        == 200
    )
    assert client.get("/api/menu").json() == []
    assert change(client, a, 1).status_code == 409
    original = client.get("/api/orders/1", headers=s).json()
    assert (
        original["items"][0]["item_name"] == "Soup"
        and float(original["total_amount"]) == 30
    )
    assert client.get("/api/admin/tokens/C001", headers=a).status_code == 404


def test_cross_student_socket(client, isolated):
    first, second = login(client), login(client, "b")
    with client.websocket_connect(
        "/ws",
        headers={
            "Origin": settings.origins[0],
            "Cookie": "trayline=" + second["Authorization"].split()[1],
        },
    ) as ws:
        assert ws.receive_json()["type"] == "SYNC"
        create(client, first)
        create(client, second)
        assert ws.receive_json()["order_id"] == 2
        assert ws.receive_json()["order_id"] == 2


def test_manual_qr(client, isolated, monkeypatch):
    from decimal import Decimal
    from urllib.parse import parse_qs, urlparse

    from app.services.upi import payment_uri

    monkeypatch.setattr(settings, "upi_payee_address", "test@invalid")
    monkeypatch.setattr(settings, "upi_payee_name", "Campus & Cafe")
    assert parse_qs(urlparse(payment_uri(7, Decimal("123.45"))).query) == {
        "pa": ["test@invalid"],
        "pn": ["Campus & Cafe"],
        "tn": ["Order 7"],
        "am": ["123.45"],
        "cu": ["INR"],
    }
    monkeypatch.setattr(settings, "payment_mode", "manual")
    s, b, a = login(client), login(client, "b"), login(client, "manager")
    create(client, s, method="UPI")
    url = "/api/orders/1"
    assert client.get(url + "/qr", headers=s).status_code == 409
    change(client, a, 1)
    assert client.get(url + "/qr", headers=b).status_code == 403
    image = client.get(url + "/qr", headers=s)
    assert image.headers["content-type"] == "image/png" and image.content.startswith(
        b"\x89PNG"
    )
    assert client.get(url + "/qr?am=1&pa=other", headers=s).content == image.content

    def submit(ref):
        return client.post(url + "/payment", headers=s, json={"utr": ref})

    assert (
        client.post(
            url + "/payment", headers=s, json={"upi_id": "demo@upi"}
        ).status_code
        == 422
    )
    assert submit("wrong").status_code == 422
    first = submit("000000000001").json()
    assert first["status"] == "PENDING" and not first["token_code"]
    assert submit("000000000001").json()["id"] == first["id"]
    assert submit("000000000002").status_code == 409
    assert client.post(url + "/cancel", headers=s).status_code == 409
    assert change(client, a, 1, "PREPARING").status_code == 409

    def review(p, h=a, received=True):
        return client.post(
            "/api/admin/orders/1/payment/review",
            headers=h,
            json={"payment_id": p["id"], "received": received},
        )

    assert review(first, s).status_code == 403
    assert review(first, received=False).json()["status"] == "FAILED"
    second = submit("000000000002").json()
    assert review(first).status_code == 409
    assert review(second).json()["token_code"] == "C001"
    assert review(second).status_code == 409
    assert change(client, a, 1, "CANCELLED").status_code == 409
    assert client.get(url + "/qr", headers=s).status_code == 409
    assert client.get(url, headers=s).json()["queue"]["position"] == 1
    assert (
        float(client.get("/api/admin/summary", headers=a).json()["revenue"]["UPI"])
        == 30
    )
    create(client, b, method="UPI")
    change(client, a, 2)
    assert (
        client.post(
            "/api/orders/2/payment", headers=b, json={"utr": "000000000002"}
        ).status_code
        == 409
    )
