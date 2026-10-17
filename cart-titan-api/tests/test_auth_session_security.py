from fastapi.testclient import TestClient
from test_api_workflow import (
    _build_session,
    _client_with_seed,
    _seed_foundation,
    _login,
)
from app.main import app


def test_logout_revokes_copied_session():
    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        stolen = client.cookies["cart_titan_session"]
        assert client.post("/auth/logout").status_code == 204
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {stolen}"}
            ).status_code
            == 401
        )


def test_malformed_token_is_rejected_without_server_error():
    with _build_session() as db:
        _seed_foundation(db)
        _client_with_seed(db)
        client = TestClient(app, raise_server_exceptions=False)
        assert (
            client.get("/auth/me", headers={"Authorization": "Bearer x.a"}).status_code
            == 401
        )


def test_disabled_zoho_has_no_login_redirect():
    with _build_session() as db:
        client = _client_with_seed(db)
        assert client.get("/auth/options").json() == {"zoho_enabled": False}
        assert client.get("/auth/zoho/login", follow_redirects=False).status_code == 404


import pytest
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from app.models.auth import AuthSession, AuthUser
from app.services.passwords import hash_password


@pytest.mark.parametrize(
    "change", ["absolute_expiry", "idle_expiry", "password", "disabled"]
)
def test_managed_session_rejected_after_account_or_time_change(change):
    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        session = db.scalar(select(AuthSession))
        user = db.get(AuthUser, session.user_id)
        if change == "absolute_expiry":
            session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        elif change == "idle_expiry":
            session.last_seen_at = datetime.now(UTC) - timedelta(hours=2)
        elif change == "password":
            user.password_hash = hash_password("different-password")
        else:
            user.is_active = False
        db.commit()
        assert client.get("/auth/me").status_code == 401
        db.refresh(session)
        assert session.revoked_at is not None


def test_matching_forged_csrf_cookie_and_header_are_rejected():
    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        token = client.cookies["cart_titan_session"]
        client.cookies.clear()
        client.cookies.set("cart_titan_session", token)
        client.cookies.set("cart_titan_csrf", "forged")
        client.headers["X-CSRF-Token"] = "forged"
        assert client.post("/auth/logout").status_code == 403
        assert client.post("/settings/users", json={}).status_code == 403
        assert db.scalar(select(AuthSession)).revoked_at is None


def test_pilot_existing_password_session_is_revoked_when_enabled(monkeypatch):
    from app.config import get_settings

    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        monkeypatch.setenv("CART_TITAN_ZOHO_ENABLED", "true")
        monkeypatch.setenv("CART_TITAN_ZOHO_ALLOWED_EMAILS", "processor@buybetter.ng")
        get_settings.cache_clear()
        try:
            assert client.get("/auth/me").status_code == 401
        finally:
            get_settings.cache_clear()


def test_operational_probe_is_short_lived_and_revocable():
    from app.config import get_settings
    from app.services.auth_sessions import issue_session, revoke_session

    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        user = db.scalar(select(AuthUser).where(AuthUser.email == "ops@buybetter.ng"))
        user.zoho_issuer, user.zoho_subject = "https://zoho.test", "subject"
        db.commit()
        token, _ = issue_session(
            db, user, get_settings(), auth_method="deployment_probe"
        )
        row = db.scalar(select(AuthSession))
        assert (row.expires_at - row.created_at).total_seconds() <= 900
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 200
        )
        revoke_session(db, token)
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 401
        )


def test_provider_logout_navigation_requires_csrf_confirmation():
    with _build_session() as db:
        _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, "processor@buybetter.ng")
        token = client.cookies["cart_titan_session"]
        csrf = client.cookies["cart_titan_csrf"]
        page = client.get("/auth/zoho/logout")
        assert page.status_code == 200
        assert (
            "<script" not in page.text
        )  # Production CSP permits only external scripts.
        assert db.scalar(select(AuthSession)).revoked_at is None
        assert (
            client.post(
                "/auth/zoho/logout", data={"csrf": "forged"}, follow_redirects=False
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/auth/zoho/logout", data={"csrf": csrf}, follow_redirects=False
            ).status_code
            == 303
        )
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {token}"}
            ).status_code
            == 401
        )
