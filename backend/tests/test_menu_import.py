import json
from io import BytesIO
from unittest.mock import MagicMock
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from PIL import Image, PngImagePlugin
from pydantic import SecretStr
from sqlalchemy import select
from app.models.menu_item import MenuItem
from app.models.order import Order
from app.models.chat import DailyCalls
from app.services import gemini_service as gemini
from app.services.menu_import_service import compare
from app.services.menu_extraction import Candidate, price_of
from app.services.menu_service import MenuService
from app.core.exceptions import AppError
from app import realtime
from tests.test_trayline import (
    campus,
    isolated,
    settings,
    clock,
    checkout,
    change,
)

url = "/api/admin/menu/imports"


def photo(color="white"):
    stream = BytesIO()
    meta = PngImagePlugin.PngInfo()
    meta.add_text("private", "secret")
    Image.new("RGB", (300, 200), color).save(stream, "PNG", pnginfo=meta)
    return ("files", ("board.png", stream.getvalue(), "image/png"))


def line(name="  SOUP ", price="35", **extra):
    return (
        dict(
            name=name,
            price=price,
            observed_text=f"{name} Rs. {price}",
            category="Lunch",
            category_inferred=False,
            needs_review=False,
            review_reason=None,
            diet=None,
            portion=None,
            availability="UNSPECIFIED",
        )
        | extra
    )


def board():
    return dict(
        menu_items=[line(), line("Rice", None, needs_review=True), line("Noodles", 50)],
        image_quality="READABLE",
        warnings=[],
    )


@pytest.fixture
def ai(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("dummy"))
    monkeypatch.setattr(gemini.genai, "Client", mock)
    fn = mock.return_value.__enter__.return_value.models.generate_content
    fn.return_value.text = json.dumps(board())
    return fn


def upload(client, m, files=None):
    return client.post(url, headers=m, files=files or [photo()])


def proposal(job):
    return dict(
        version=job["version"],
        mode="merge",
        pause=[],
        rows=[
            dict(
                index=n,
                target=target,
                name=name,
                price=price,
                category="Lunch",
                is_available=True,
                verified=True,
            )
            for n, (target, name, price) in enumerate(
                [(1, "Soup", 35), ("new", "Rice", 40)]
            )
        ],
    )


def test_images(client, campus, ai):
    a, b, m = campus
    assert upload(client, a).status_code == 403
    assert client.get(url, headers=a).status_code == 403
    assert upload(client, {"Authorization": "Bearer bad"}).status_code == 401
    for data in [b"<svg/>", b"bad", photo()[1][1][:40]]:
        assert (
            upload(client, m, [("files", ("a.png", data, "image/png"))]).status_code
            == 422
        )
    assert upload(client, m, [photo()] * 4).status_code == 422
    assert (
        upload(
            client, m, [("files", ("x.png", b"x" * 5300000, "image/png"))]
        ).status_code
        == 413
    )
    assert not ai.called
    files = [photo(), photo("black")]
    result = upload(client, m, files).json()
    assert result["status"] == "READY_FOR_REVIEW"
    assert upload(client, m, files).json()["id"] == result["id"]
    assert ai.call_count == 1
    schema = ai.call_args.kwargs["config"].response_json_schema
    assert "maxItems" not in json.dumps(schema)
    assert "maxLength" not in json.dumps(schema)
    assert "maxLength" in json.dumps(Candidate.model_json_schema())
    parts = ai.call_args.kwargs["contents"][1:]
    assert (
        len(parts) == 2 and not Image.open(BytesIO(parts[0].inline_data.data)).getexif()
    )
    assert b"secret" not in parts[0].inline_data.data
    assert client.post(url + "/1/discard", headers=m).is_success
    assert (
        client.post(url + "/1/preview", headers=m, json=proposal(result)).status_code
        == 409
    )


@pytest.mark.parametrize(
    "failure", ["missing", "quota", "timeout", "malformed", "unreadable", "credentials"]
)
def test_failures(client, campus, ai, monkeypatch, failure):
    m = campus[-1]
    if failure == "missing":
        monkeypatch.setattr(settings, "gemini_api_key", None)
    if failure == "quota":
        monkeypatch.setattr(settings, "chatbot_daily_limit", 0)
    if failure == "timeout":
        ai.side_effect = TimeoutError()
    if failure == "malformed":
        ai.return_value.text = '{"execute":"delete"}'
    if failure == "unreadable":
        ai.return_value.text = json.dumps(
            dict(menu_items=[], warnings=["Blurry"], image_quality="UNREADABLE")
        )
    if failure == "credentials":
        err = RuntimeError("do not expose")
        err.code = 403
        ai.side_effect = err
    job = upload(client, m).json()
    assert (
        job["status"] == "FAILED" and job["error"] and "do not expose" not in str(job)
    )
    assert len(client.get("/api/menu").json()) == 1


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Rs. 50", "50.00"),
        ("INR 20", "20.00"),
        ("₹50", "50.00"),
        ("15/-", "15.00"),
        ("-25", None),
        ("1234567890", None),
        (None, None),
    ],
)
def test_price(raw, expected):
    assert price_of(Candidate(**line(price=raw))) == expected


def test_comparison():
    data = board()
    data["menu_items"] = [
        line("Masala   DOSA", 30),
        line("Masala Dosae"),
        line("Rice", 60, portion="Half"),
        line("Rice", 100, portion="Full"),
        line("Tea", 2, observed_text="Tea 2 pcs"),
        line("Coffee"),
        line("Coffee"),
    ]
    rows = compare(
        data,
        [
            dict(
                id=1,
                name="masala-dosa",
                price="30",
                stock=3,
                is_available=True,
                archived=False,
            )
        ],
    )
    assert [r["action"] for r in rows] == [
        "UNCHANGED",
        "POSSIBLE_DUPLICATE",
        "NEW_ITEM",
        "NEW_ITEM",
        "NEEDS_REVIEW",
        "POSSIBLE_DUPLICATE",
        "POSSIBLE_DUPLICATE",
    ]
    assert rows[2]["name"] == "Rice - Half"


def test_publish(client, campus, ai, isolated, monkeypatch):
    a, b, m = campus
    t = clock(monkeypatch)
    with isolated.begin() as db:
        db.get(MenuItem, 1).image_url = "https://example.org/image"
    assert checkout(
        client,
        a,
        order_type="SCHEDULED",
        scheduled_pickup_at=(t + timedelta(hours=2)).isoformat(),
    ).is_success
    assert change(client, m, 1).is_success
    job = upload(client, m).json()
    assert job["rows"][0]["action"] == "PRICE_CHANGED"
    data = proposal(job)

    def preview():
        return client.post(url + "/1/preview", headers=m, json=data)

    data["rows"][1]["verified"] = False
    assert preview().status_code == 422
    data["rows"][1]["verified"] = True
    data["rows"][1]["price"] = -10
    assert preview().status_code == 422
    data["rows"][1]["price"] = 40
    token = preview().json()["preview"]
    assert float(client.get("/api/menu").json()[0]["price"]) == 30
    payload = dict(**data, preview=token, confirm=True)
    assert (
        client.post(
            url + "/1/publish", headers=m, json={**payload, "confirm": False}
        ).status_code
        == 422
    )
    assert (
        client.post(
            url + "/1/publish", headers=m, json={**payload, "preview": "0" * 64}
        ).status_code
        == 409
    )
    assert (
        client.post(
            url + "/1/publish",
            headers=m,
            json={**payload, "rows": [{**data["rows"][0], "stock": 999}]},
        ).status_code
        == 422
    )

    def publish():
        return client.post(url + "/1/publish", headers=m, json=payload)

    assert client.post(url + "/1/publish", headers=a, json=payload).status_code == 403
    with monkeypatch.context() as context:

        def fail(*args):
            raise AppError("Failed", 409)

        context.setattr(MenuService, "create", fail)
        assert publish().status_code == 409
    assert float(client.get("/api/menu").json()[0]["price"]) == 30
    events = []
    monkeypatch.setattr(realtime.hub, "publish", lambda *args: events.append(args[0]))
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: publish(), range(2)))
    assert all(r.is_success for r in results)
    assert events.count("MENU_UPDATED") == 1
    with isolated() as db:
        item = db.get(MenuItem, 1)
        assert item.stock == 3 and item.image_url and item.price == 35
        assert db.get(Order, 1).items[0].unit_price == 30
        assert len(list(db.scalars(select(MenuItem)))) == 2
        assert db.scalar(select(DailyCalls.calls)) == 1
    assert client.get(url, headers=m).json()["history"][0]["ignored"] == 1
    assert (
        client.post("/api/chatbot/message", headers=a, json={"message": "Rice"}).json()[
            "foods"
        ][0]["name"]
        == "Rice"
    )


def test_stale_and_replace(client, campus, ai, isolated):
    m = campus[-1]
    with isolated.begin() as db:
        db.add(MenuItem(name="Toast", category="Lunch", price=20, description=""))
    data = proposal(upload(client, m).json())
    data["pause"] = [2]

    def preview():
        return client.post(url + "/1/preview", headers=m, json=data)

    assert preview().status_code == 422
    data["mode"] = "replace"
    token = preview().json()["preview"]
    assert client.patch("/api/admin/menu/1", headers=m, json={"price": 37}).is_success
    assert (
        client.post(
            url + "/1/publish",
            headers=m,
            json=dict(**data, confirm=True, preview=token),
        ).status_code
        == 409
    )
    data["version"] = client.get(url + "/1", headers=m).json()["version"]
    assert client.post(
        url + "/1/publish",
        headers=m,
        json=dict(**data, confirm=True, preview=preview().json()["preview"]),
    ).is_success
    with isolated() as db:
        assert not db.get(MenuItem, 2).is_available
