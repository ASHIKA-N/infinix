def approve(client, oid):
    token = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "prototype-password"},
    ).json()["access_token"]
    assert (
        client.patch(
            f"/api/admin/orders/{oid}/status",
            headers={"Authorization": "Bearer " + token},
            json={"status": "APPROVED"},
        ).status_code
        == 200
    )


def test_upi_payment_flow_gpay(client):
    # 1. Login as student
    login_res = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Get menu items to pick one
    menu_res = client.get("/api/menu")
    assert menu_res.status_code == 200
    items = menu_res.json()
    item_id = items[0]["id"]

    # 3. Create an order
    order_res = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item_id, "quantity": 2}]},
        headers=headers,
    )
    assert order_res.status_code == 201
    order_data = order_res.json()
    order_id = order_data["id"]
    approve(client, order_id)
    assert order_data["payment_status"] == "UNPAID"
    assert order_data["token_code"] is None

    # 4. Pay using Google Pay UPI ID
    pay_res = client.post(
        f"/api/orders/{order_id}/payment",
        json={
            "payment_method": "UPI",
            "upi_id": "student@invalid",
            "upi_app": "Google Pay",
        },
        headers=headers,
    )
    assert pay_res.status_code == 200
    pay_data = pay_res.json()
    assert pay_data["status"] == "SUCCESS"
    assert pay_data["transaction_reference"].startswith("UPI-TXN-")
    assert pay_data["token_code"].startswith("C")

    # 5. Fetch order again and verify payment_status and token_code
    fetch_res = client.get("/api/orders", headers=headers)
    assert fetch_res.status_code == 200
    orders = fetch_res.json()
    matching = [o for o in orders if o["id"] == order_id]
    assert len(matching) == 1
    assert matching[0]["payment_status"] == "SUCCESS"
    assert matching[0]["token_code"] == pay_data["token_code"]


def test_upi_payment_flow_phonepe(client):
    # 1. Login as student
    login_res = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Pick item and create order
    menu_res = client.get("/api/menu")
    item_id = menu_res.json()[0]["id"]
    order_res = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item_id, "quantity": 1}]},
        headers=headers,
    )
    order_id = order_res.json()["id"]
    approve(client, order_id)

    # 3. Pay using PhonePe UPI ID
    pay_res = client.post(
        f"/api/orders/{order_id}/payment",
        json={"payment_method": "UPI", "upi_id": "student@invalid", "upi_app": "PhonePe"},
        headers=headers,
    )
    assert pay_res.status_code == 200
    assert pay_res.json()["status"] == "SUCCESS"
    assert pay_res.json()["token_code"] is not None


def test_upi_payment_failure_and_retry(client):
    login_res = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    menu_res = client.get("/api/menu")
    item_id = menu_res.json()[0]["id"]
    order_res = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item_id, "quantity": 1}]},
        headers=headers,
    )
    order_id = order_res.json()["id"]
    approve(client, order_id)

    # 1. Payment failure simulation with fail@upi
    fail_res = client.post(
        f"/api/orders/{order_id}/payment",
        json={"payment_method": "UPI", "upi_id": "fail@upi"},
        headers=headers,
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["status"] == "FAILED"
    assert fail_res.json()["token_code"] is None

    # 2. Retry with successful PhonePe ID
    retry_res = client.post(
        f"/api/orders/{order_id}/payment",
        json={"payment_method": "UPI", "upi_id": "student@invalid", "upi_app": "PhonePe"},
        headers=headers,
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "SUCCESS"
    assert retry_res.json()["token_code"] is not None

    # 3. Duplicate payment returns the same receipt
    dup_res = client.post(
        f"/api/orders/{order_id}/payment",
        json={"payment_method": "UPI", "upi_id": "student@invalid"},
        headers=headers,
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["id"] == retry_res.json()["id"]


def test_order_item_name_serialization(client):
    login_res = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    menu_res = client.get("/api/menu")
    first_item = menu_res.json()[0]
    item_id = first_item["id"]
    item_name = first_item["name"]

    order_res = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item_id, "quantity": 2}]},
        headers=headers,
    )
    assert order_res.status_code == 201
    order_data = order_res.json()
    assert len(order_data["items"]) == 1
    assert order_data["items"][0]["item_name"] == item_name

    # List orders and verify item_name persists
    list_res = client.get("/api/orders", headers=headers)
    assert list_res.status_code == 200
    listed_orders = [o for o in list_res.json() if o["id"] == order_data["id"]]
    assert len(listed_orders) == 1
    assert listed_orders[0]["items"][0]["item_name"] == item_name


def test_order_cancellation_flow(client):
    login_res = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    menu_res = client.get("/api/menu")
    item_id = menu_res.json()[0]["id"]

    order_res = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item_id, "quantity": 1}]},
        headers=headers,
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    # Cancel order
    cancel_res = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    # Verifying cancellation in orders list
    fetch_res = client.get("/api/orders", headers=headers)
    matching = [o for o in fetch_res.json() if o["id"] == order_id]
    assert len(matching) == 1
    assert matching[0]["status"] == "CANCELLED"

    payment = client.post(
        f"/api/orders/{order_id}/payment",
        json={"upi_id": "student@upi"},
        headers=headers,
    )
    assert payment.status_code == 409


def test_paid_token_redeemed_once(client, admin_token):
    login = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    student = {"Authorization": "Bearer " + login.json()["access_token"]}
    admin = {"Authorization": "Bearer " + admin_token}
    order = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": 1, "quantity": 1}]},
        headers=student,
    )
    oid = order.json()["id"]
    approve(client, oid)
    path = f"/api/orders/{oid}/payment"
    payment = client.post(path, json={"upi_id": "student@upi"}, headers=student)
    token = payment.json()["token_code"]
    assert (
        client.post(path, json={"upi_id": "student@upi"}, headers=student).json()["id"]
        == payment.json()["id"]
    )
    redeem = f"/api/tokens/{token}/redeem"
    assert client.post(redeem, headers=student).status_code == 403
    assert client.post(redeem, headers=admin).status_code == 409
    for status in ("PREPARING", "READY"):
        assert (
            client.patch(
                f"/api/admin/orders/{oid}/status",
                headers=admin,
                json={"status": status},
            ).status_code
            == 200
        )
    assert client.post(redeem, headers=admin).json()["status"] == "REDEEMED"
    assert client.post(redeem, headers=admin).status_code == 409
    assert (
        client.get(f"/api/orders/{oid}", headers=student).json()["status"]
        == "COLLECTED"
    )
