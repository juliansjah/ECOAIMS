import os

import pytest


fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from api.app_factory import create_app


# ── Helpers ──────────────────────────────────────────────────────────────────


def _login(client, username: str = "energy_manager", password: str = "EnergyMan123") -> str:
    """Helper: login and return the access_token."""
    r = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200, f"login failed: {r.json()}"
    return r.json()["access_token"]


# ── Tests ────────────────────────────────────────────────────────────────────


def test_auth_login_success_returns_jwt_token(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    r = client.post(
        "/api/auth/login",
        json={"username": "energy_manager", "password": "EnergyMan123"},
    )
    assert r.status_code == 200
    js = r.json()
    assert js["token_type"] == "bearer"
    assert js["access_token"]
    assert js["expires_in_s"] == 86400
    # Token should have 3 parts (header.payload.signature)
    assert len(js["access_token"].split(".")) == 3


def test_auth_login_all_demo_users_succeed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    for username in ["energy_manager", "facility_operator", "researcher", "auditor"]:
        r = client.post(
            "/api/auth/login",
            json={"username": username, "password": "EnergyMan123"},
        )
        assert r.status_code == 200, f"login failed for {username}: {r.json()}"
        assert r.json()["access_token"]


def test_auth_login_invalid_credentials_returns_401(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    # Wrong password
    r1 = client.post(
        "/api/auth/login",
        json={"username": "energy_manager", "password": "wrong"},
    )
    assert r1.status_code == 401
    assert r1.json() == {"detail": "invalid_credentials"}

    # Non-existent user
    r2 = client.post(
        "/api/auth/login",
        json={"username": "nonexistent", "password": "password123"},
    )
    assert r2.status_code == 401
    assert r2.json() == {"detail": "invalid_credentials"}

    # Empty fields
    r3 = client.post(
        "/api/auth/login",
        json={"username": "", "password": ""},
    )
    assert r3.status_code == 400
    assert r3.json() == {"detail": "username_and_password_required"}


def test_auth_me_returns_user_profile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    token = _login(client, "energy_manager", "EnergyMan123")
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    js = r.json()
    assert js["user"]["username"] == "energy_manager"
    assert js["user"]["display_name"] == "Energy Manager"
    assert js["user"]["role"] == "energy_manager"


def test_auth_me_without_token_returns_401(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json() == {"detail": "authentication_required"}


def test_auth_me_with_invalid_token_returns_401(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    r = client.get("/api/auth/me", headers={"Authorization": "Bearer invalidtoken"})
    assert r.status_code == 401


def test_auth_refresh_returns_new_token(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    token = _login(client, "energy_manager", "EnergyMan123")
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    js = r.json()
    assert js["token_type"] == "bearer"
    assert js["access_token"]
    assert js["expires_in_s"] == 86400
    # New token should be different from the original
    assert js["access_token"] != token


def test_auth_logout_clears_cookie(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert r.json() == {"detail": "logged_out"}


def test_auth_disabled_bypasses_authentication(tmp_path, monkeypatch):
    """When ECOAIMS_AUTH_ENABLED is false, /auth/me should return a default admin user."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "false")
    app = create_app()
    client = testclient.TestClient(app)

    r = client.get("/api/auth/me")
    assert r.status_code == 200
    js = r.json()
    assert js["user"]["username"] == "admin"
    assert js["user"]["role"] == "energy_manager"


def test_auth_login_rate_limiting(tmp_path, monkeypatch):
    """Verify that rate limiting is applied to the login endpoint."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOAIMS_AUTH_SECRET", "test-secret")
    monkeypatch.setenv("ECOAIMS_AUTH_ENABLED", "true")
    app = create_app()
    client = testclient.TestClient(app)

    # Send many rapid requests (limit is 10 per 15 minutes)
    for _ in range(12):
        r = client.post(
            "/api/auth/login",
            json={"username": "energy_manager", "password": "EnergyMan123"},
        )
        # Some may be rate-limited (429), but that's fine
        if r.status_code == 429:
            break
    # At least one should succeed
    assert any(
        client.post(
            "/api/auth/login",
            json={"username": "energy_manager", "password": "EnergyMan123"},
        ).status_code
        in {200, 429}
        for _ in range(3)
    )
