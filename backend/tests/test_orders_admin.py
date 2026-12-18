def test_place_and_manage_orders(client, admin_token):
    login = client.post(
        "/api/auth/login",
        json={"email": "student@example.com", "password": "prototype-password"},
    )
    create_res = client.post(
        "/api/orders",
        headers={"Authorization": "Bearer " + login.json()["access_token"]},
        json={
            "items": [
                {"menu_item_id": 1, "quantity": 2},
                {"menu_item_id": 2, "quantity": 1},
            ]
        },
    )
    assert create_res.status_code == 201
    order_data = create_res.json()
    order_id = order_data["id"]
    assert float(order_data["total_amount"]) == 120
    assert order_data["status"] == "PENDING_APPROVAL"
    assert len(order_data["items"]) == 2

    # Staff lists orders
    list_res = client.get(
        "/api/admin/orders", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert list_res.status_code == 200
    orders = list_res.json()
    assert any(o["id"] == order_id for o in orders)

    # Transition to PREPARING
    approved = client.patch(
        f"/api/admin/orders/{order_id}/status",
        json={"status": "APPROVED"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    paid = client.post(
        f"/api/orders/{order_id}/payment",
        headers={"Authorization": "Bearer " + login.json()["access_token"]},
        json={"upi_id": "demo@upi"},
    )
    assert paid.status_code == 200
    assert paid.json()["token_code"]
    prep_res = client.patch(
        f"/api/admin/orders/{order_id}/status",
        json={"status": "PREPARING"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prep_res.status_code == 200
    assert prep_res.json()["status"] == "PREPARING"

    # Transition to READY
    ready_res = client.patch(
        f"/api/admin/orders/{order_id}/status",
        json={"status": "READY"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "READY"

    # Transition to COLLECTED
    comp_res = client.patch(
        f"/api/admin/orders/{order_id}/status",
        json={"status": "COLLECTED"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert comp_res.status_code == 200
    assert comp_res.json()["status"] == "COLLECTED"


def test_order_filter_by_status(client, admin_token):
    res = client.get(
        "/api/admin/orders?status=PENDING_APPROVAL",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    orders = res.json()
    for o in orders:
        assert o["status"] == "PENDING_APPROVAL"


def test_admin_summary_metrics(client, admin_token):
    summary_res = client.get(
        "/api/admin/summary", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert "placed_orders" in summary
    assert "preparing_orders" in summary
    assert "ready_orders" in summary
    assert "collected_orders" in summary
    assert "total_orders" in summary
    assert "available_menu_items" in summary
    assert "unavailable_menu_items" in summary


def test_unauthenticated_orders_access_fails(client):
    res = client.get("/api/admin/orders")
    assert res.status_code == 401
