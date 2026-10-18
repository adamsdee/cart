"""Approved database accounts extend the pilot without opening domain-wide access."""

from test_zoho_auth import pilot as _pilot
from app.services.passwords import hash_password

pilot = _pilot


def test_approved_staff_outside_pilot_can_sign_in_and_removal_ends_session(
    pilot, monkeypatch
):
    client, db, user, state, start, finish = pilot
    user.email = "approved@buybetter.ng"
    user.zoho_approved = True
    user.password_hash = hash_password("known-old-password")
    db.commit()
    state["claims"] = {"email": user.email}
    assert (
        client.post(
            "/auth/login", json={"email": user.email, "password": "known-old-password"}
        ).status_code
        == 403
    )
    start()
    assert finish().headers["location"] == "https://cart.test/"
    assert client.get("/auth/me").json()["email"] == user.email
    user.zoho_approved = False
    db.commit()
    assert client.get("/auth/me").status_code == 401


def test_access_manager_without_business_roles_can_sign_in(pilot):
    client, db, user, state, start, finish = pilot
    user.zoho_approved = True
    user.access_manager = True
    user.roles = []
    db.commit()
    start()
    assert finish().headers["location"] == "https://cart.test/"
    assert client.get("/auth/me").json()["permissions"] == ["staff.manage"]
    assert client.get("/settings/pricing-rules").status_code == 403
    assert client.get("/settings/users").status_code == 200


def test_approved_account_with_no_assigned_access_cannot_sign_in(pilot):
    client, db, user, state, start, finish = pilot
    user.zoho_approved = True
    user.roles = []
    db.commit()
    start()
    assert finish().headers["location"].endswith("auth_error=zoho_sign_in_failed")
