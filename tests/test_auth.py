"""Authentication tests: registration, login, and token protection."""

from tests.conftest import register_and_login


def test_health_and_root(client):
    assert client.get("/health").json() == {"status": "ok"}
    body = client.get("/").json()
    assert body["name"] == "Task Management API"
    assert body["docs"] == "/docs"


def test_register_success_does_not_leak_password(client):
    response = client.post(
        "/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "supersecret1"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"
    assert body["name"] == "Alice"
    assert "password" not in body
    assert "hashed_password" not in body


def test_register_duplicate_email_rejected(client):
    payload = {"name": "Alice", "email": "alice@example.com", "password": "supersecret1"}
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_register_validation_errors(client):
    # Invalid email and too-short password are both rejected by Pydantic.
    response = client.post(
        "/auth/register",
        json={"name": "Alice", "email": "not-an-email", "password": "supersecret1"},
    )
    assert response.status_code == 422
    response = client.post(
        "/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_login_success_returns_bearer_token(client):
    client.post(
        "/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "supersecret1"},
    )
    response = client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "supersecret1"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"].count(".") == 2  # header.payload.signature


def test_login_wrong_password_rejected(client):
    client.post(
        "/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "supersecret1"},
    )
    response = client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_login_unknown_email_rejected(client):
    response = client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "supersecret1"}
    )
    assert response.status_code == 401


def test_me_requires_authentication(client):
    assert client.get("/auth/me").status_code == 401


def test_me_with_valid_token(client, auth_headers):
    response = client.get("/auth/me", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"


def test_invalid_token_rejected(client):
    headers = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.get("/tasks", headers=headers).status_code == 401


def test_tampered_token_rejected(client):
    headers = register_and_login(client)
    token = headers["Authorization"].split(" ", 1)[1]
    header, payload, signature = token.split(".")
    # Flip the payload without re-signing: signature check must fail.
    tampered = f"{header}.{payload[:-2]}AA.{signature}"
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert response.status_code == 401
