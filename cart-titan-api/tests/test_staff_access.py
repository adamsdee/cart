"""Staff access policy through HTTP; existing regression assertions stay intact."""

from test_settings_workspace import _build_session, _client, _login
from app.config import RuntimeSettings
from app.services.auth_bootstrap import bootstrap_auth
from app.main import app
from app.models.auth import AuthUser
from sqlalchemy import select
import pytest


def test_head_ops_cannot_manage_staff_without_explicit_grant():
    try:
        with _build_session() as db:
            bootstrap_auth(
                db,
                settings=RuntimeSettings(
                    bootstrap_users_json='[{"email":"ops@buybetter.ng","name":"Ops","password":"secret","role_codes":["head_ops"]}]'
                ),
            )
            db.commit()
            client = _client(db)
            _login(client, "ops@buybetter.ng")
            assert client.get("/settings/users").status_code == 403
            assert client.post("/settings/users", json={}).status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def access_client():
    with _build_session() as db:
        bootstrap_auth(
            db,
            settings=RuntimeSettings(
                bootstrap_users_json='[{"email":"owner@buybetter.ng","name":"Owner","password":"secret","role_codes":["head_ops"]},{"email":"manager@buybetter.ng","name":"Manager","password":"secret","role_codes":["head_ops"]},{"email":"staff@buybetter.ng","name":"Staff","password":"secret","role_codes":["order_processor"]}]'
            ),
        )
        users = {u.email.split("@")[0]: u for u in db.scalars(select(AuthUser))}
        users["owner"].access_owner = True
        users["manager"].access_manager = True
        users["manager"].roles = []
        db.commit()
        client = _client(db)
        try:
            yield client, users, db
        finally:
            app.dependency_overrides.clear()


def test_only_owner_delegates_management_and_grant_does_not_add_business_power(
    access_client,
):
    client, users, db = access_client
    _login(client, "owner@buybetter.ng")
    response = client.patch(
        f"/settings/users/{users['staff'].id}/access",
        json={"version": 0, "access_manager": True},
    )
    assert response.status_code == 200
    _login(client, "staff@buybetter.ng")
    assert client.get("/settings/users").status_code == 200
    perms = client.get("/auth/me").json()["permissions"]
    assert "refund.approve" not in perms
    assert "admin.settings" not in perms
    denied = client.patch(
        f"/settings/users/{users['manager'].id}/access",
        json={"version": 0, "access_manager": False},
    )
    assert denied.status_code == 403


def test_preapproved_zoho_staff_created_without_password_or_automatic_authority(
    access_client,
):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    response = client.post(
        "/settings/users/zoho",
        json={
            "email": "new@buybetter.ng",
            "first_name": "New",
            "last_name": "Staff",
            "role_codes": ["order_processor"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["zoho_approved"] is True
    assert body["access_manager"] is False
    assert "temporary_password" not in body
    assert "password_hash" not in body
    _login(client, "manager@buybetter.ng")
    duplicate = client.post(
        "/settings/users/zoho",
        json={
            "email": "NEW@buybetter.ng",
            "first_name": "New",
            "last_name": "Staff",
            "role_codes": ["order_processor"],
        },
    )
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    "target,payload",
    [
        ("manager", {"role_codes": ["finance_lead"]}),
        ("owner", {"is_active": False}),
        ("owner", {"role_codes": ["order_processor"]}),
        ("staff", {"access_manager": True}),
    ],
)
def test_manager_cannot_change_self_owner_or_delegate_authority(
    access_client, target, payload
):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    response = client.patch(
        f"/settings/users/{users[target].id}/access", json={"version": 0, **payload}
    )
    assert response.status_code == 403
    assert (
        client.get(f"/settings/users/{users[target].id}/access-history").json()["items"]
        == []
    )


def test_role_changes_apply_to_open_session_and_stale_form_is_rejected(access_client):
    client, users, db = access_client
    _login(client, "staff@buybetter.ng")
    token = client.cookies["cart_titan_session"]
    _login(client, "manager@buybetter.ng")
    path = f"/settings/users/{users['staff'].id}/access"
    result = client.patch(path, json={"version": 0, "role_codes": ["finance_officer"]})
    assert result.status_code == 200
    perms = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()[
        "permissions"
    ]
    assert "order.pack.mark" not in perms
    assert "payment_status.read" in perms
    assert (
        client.patch(
            path, json={"version": 0, "role_codes": ["finance_lead"]}
        ).status_code
        == 409
    )
    events = client.get(path + "-history").json()["items"]
    assert len(events) == 1
    assert events[0]["actor"] == "manager@buybetter.ng"
    assert events[0]["before"]["role_codes"] == ["order_processor"]
    assert events[0]["after"]["role_codes"] == ["finance_officer"]


def test_offboarding_revokes_sessions_without_revival_on_reenable(access_client):
    from app.services.token_auth import issue_token
    from app.config import get_settings

    client, users, db = access_client
    _login(client, "staff@buybetter.ng")
    token = client.cookies["cart_titan_session"]
    legacy = issue_token(users["staff"], get_settings())
    _login(client, "manager@buybetter.ng")
    path = f"/settings/users/{users['staff'].id}/access"
    assert (
        client.patch(path, json={"version": 0, "is_active": False}).status_code == 200
    )
    for candidate in (token, legacy):
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {candidate}"}
            ).status_code
            == 401
        )
    _login(client, "manager@buybetter.ng")
    assert client.patch(path, json={"version": 1, "is_active": True}).status_code == 200
    for candidate in (token, legacy):
        assert (
            client.get(
                "/auth/me", headers={"Authorization": f"Bearer {candidate}"}
            ).status_code
            == 401
        )


def test_bootstrap_does_not_restore_roles_or_reactivate_managed_staff(access_client):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    path = f"/settings/users/{users['staff'].id}/access"
    assert (
        client.patch(
            path, json={"version": 0, "is_active": False, "role_codes": ["qc_operator"]}
        ).status_code
        == 200
    )
    bootstrap_auth(
        db,
        settings=RuntimeSettings(
            bootstrap_users_json='[{"email":"staff@buybetter.ng","name":"Staff","password":"secret","role_codes":["head_ops"]}]'
        ),
    )
    db.commit()
    db.refresh(users["staff"])
    assert users["staff"].is_active is False
    assert [r.code for r in users["staff"].roles] == ["qc_operator"]


@pytest.mark.parametrize(
    "payload",
    [{"access_owner": True}, {"access_manager": "false"}, {"role_codes": ["god_mode"]}],
)
def test_invalid_or_forged_changes_fail_without_mutation(access_client, payload):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    path = f"/settings/users/{users['staff'].id}/access"
    assert client.patch(path, json={"version": 0, **payload}).status_code == 422
    assert client.get(path + "-history").json()["items"] == []


def test_owner_revocation_removes_management_from_open_session(access_client):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    token = client.cookies["cart_titan_session"]
    _login(client, "owner@buybetter.ng")
    assert (
        client.patch(
            f"/settings/users/{users['manager'].id}/access",
            json={"version": 0, "access_manager": False},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/settings/users", headers={"Authorization": f"Bearer {token}"}
        ).status_code
        == 403
    )


def test_manager_cannot_disable_another_manager(access_client):
    client, users, db = access_client
    users["staff"].access_manager = True
    db.commit()
    _login(client, "manager@buybetter.ng")
    assert (
        client.patch(
            f"/settings/users/{users['staff'].id}/access",
            json={"version": 0, "is_active": False},
        ).status_code
        == 403
    )


def test_legacy_creation_cannot_smuggle_management_grants(access_client):
    client, users, db = access_client
    _login(client, "manager@buybetter.ng")
    assert (
        client.post(
            "/settings/users",
            json={
                "email": "forged@buybetter.ng",
                "first_name": "New",
                "last_name": "User",
                "role_codes": ["head_ops"],
                "access_owner": True,
                "send_welcome_email": False,
            },
        ).status_code
        == 422
    )


def test_manager_can_move_existing_staff_to_zoho_without_password_fallback(
    access_client,
):
    client, users, db = access_client
    _login(client, "staff@buybetter.ng")
    old_token = client.cookies["cart_titan_session"]
    _login(client, "manager@buybetter.ng")
    path = f"/settings/users/{users['staff'].id}/access"
    assert (
        client.patch(path, json={"version": 0, "zoho_approved": True}).status_code
        == 200
    )
    assert (
        client.get(
            "/auth/me", headers={"Authorization": f"Bearer {old_token}"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login", json={"email": "staff@buybetter.ng", "password": "secret"}
        ).status_code
        == 403
    )
    _login(client, "manager@buybetter.ng")
    assert (
        client.patch(path, json={"version": 1, "zoho_approved": False}).status_code
        == 422
    )
