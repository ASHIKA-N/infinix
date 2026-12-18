def test_admin_login_success(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "prototype-password"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user"]["role"] == "ADMIN"
    assert data["user"]["email"] == "admin@example.com"


def test_admin_login_invalid_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401
    assert "Invalid email or password" in response.json()["detail"]


def test_auth_me_with_valid_token(client, admin_token):
    response = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert response.status_code == 200
    user_data = response.json()
    assert user_data["email"] == "admin@example.com"
    assert user_data["role"] == "ADMIN"


def test_auth_me_missing_token(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_non_staff_forbidden_from_admin_actions(client):
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "student1@example.com", "password": "student123"},
    )
    student_token = login_resp.json()["access_token"]

    response = client.post(
        "/api/admin/menu",
        json={"name": "Unauthorized Item", "price": 50.0, "category": "Snacks"},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert response.status_code == 403
    assert "forbidden" in response.json()["detail"].lower()


def test_register_login_and_duplicate(client):
    credentials = {"email": "new.student@example.com", "password": "sample123"}
    payload = {**credentials, "name": "New Student"}
    created = client.post("/api/auth/register", json=payload)
    assert created.status_code == 201
    assert created.json()["user"]["role"] == "STUDENT"
    assert client.post("/api/auth/register", json=payload).status_code == 409
    assert client.post("/api/auth/login", json=credentials).status_code == 200
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer demo-user-2"}
        ).status_code
        == 401
    )
