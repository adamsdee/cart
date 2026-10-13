"""Regression coverage for admin-save pricing and persistent checkout rates."""
import pytest

from app.main import app
from app.services.storefront_config_cache import clear_in_process_storefront_config_cache
from test_settings_workspace import _build_session, _client, _login, _seed_admins


@pytest.fixture
def admin():
    app.dependency_overrides.clear()
    clear_in_process_storefront_config_cache()
    with _build_session() as session:
        _seed_admins(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")
        yield client, session
    app.dependency_overrides.clear()
    clear_in_process_storefront_config_cache()


def quote(client, store):
    response = client.post("/api/v1/storefront/woo/quotes", headers={"Authorization": "Bearer storefront-secret"}, json={
        "channel": "woocommerce", "store_code": store, "currency": "NGN",
        "requested_at": "2026-10-13T10:00:00+01:00",
        "cart": {"subtotal_amount": 35500, "lines": []},
        "customer_context": {"country_code": "NG", "state_code": "FC", "city_name": "Abuja"},
        "fulfillment_intent": {"mode": "locker_pickup"},
    })
    assert response.status_code == 200, response.text
    return {r["locker_location_code"]: r["checkout_delivery_charge_amount"] for r in response.json()["options"]}


def test_admin_save_is_immediately_live_and_survives_settings_reads(admin):
    client, session = admin
    rows = client.get("/settings/pricing-rules").json()["items"]
    targets = [r for r in rows if r["area_code"] in {"abuja_apo_ap_locker", "abuja_maitama_ap_locker"}]
    assert len(targets) == 4
    assert all(r["customer_charge_amount"] == "3500.00" for r in targets)
    for store in ("uby", "trr"):
        assert set(quote(client, store).values()) == {3500}
    target = next(r for r in targets if r["store_code"] == "uby" and r["area_code"] == "abuja_apo_ap_locker")
    response = client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": "3600.00"})
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["approval_status"] == "approved"
    assert saved["last_updated_by"] == "ops1@buybetter.ng"
    assert saved["availability"] == {"can_edit": True, "can_submit": False, "can_approve": False}
    assert quote(client, "uby")["abuja_apo_ap_locker"] == 3600
    for _ in range(2):
        client.get("/settings/pricing-rules")
        detail = client.get(f"/settings/pricing-rules/{target['id']}").json()
        assert detail["customer_charge_amount"] == "3600.00"
        assert detail["last_updated_by"] == "ops1@buybetter.ng"
    assert quote(client, "uby") == {"abuja_apo_ap_locker": 3600, "abuja_maitama_ap_locker": 3500}
    assert set(quote(client, "trr").values()) == {3500}
    for action in ("submit", "approve"):
        result = client.post(f"/settings/pricing-rules/{target['id']}/{action}")
        assert result.status_code == 200
        assert result.json()["approval_status"] == "approved"
    assert client.post(f"/settings/pricing-rules/{target['id']}/reject", json={"reason": "old UI"}).status_code == 409
    assert client.get(f"/settings/pricing-rules/{target['id']}").json()["approval_status"] == "approved"


def test_non_admin_cannot_change_prices(admin):
    client, session = admin
    target = client.get("/settings/pricing-rules").json()["items"][0]
    from app.config import RuntimeSettings
    from app.services.auth_bootstrap import bootstrap_auth
    bootstrap_auth(session, settings=RuntimeSettings(bootstrap_users_json='[{"email":"cs@buybetter.ng","name":"CS","password":"secret","role_codes":["customer_service"]}]'))
    session.commit()
    _login(client, "cs@buybetter.ng")
    response = client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": "1"})
    assert response.status_code == 403


@pytest.mark.parametrize("amount", ["-1", "NaN", "Infinity"])
def test_invalid_charge_does_not_change_live_rule(admin, amount):
    client, session = admin
    target = client.get("/settings/pricing-rules").json()["items"][0]
    response = client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": amount})
    assert response.status_code == 422
    actual = client.get(f"/settings/pricing-rules/{target['id']}").json()
    assert actual["customer_charge_amount"] == target["customer_charge_amount"]
    assert actual["approval_status"] == "approved"
