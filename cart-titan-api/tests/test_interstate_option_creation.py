"""Staff-created carrier options follow the existing quote and price workflow."""
import pytest

from app.config import get_settings
from app.models.operations import Provider
from test_editable_interstate_prices import admin as base_admin, quote, rates


@pytest.fixture
def admin(base_admin):
    client, db = base_admin
    rates(client)
    # Fresh databases intentionally seed incomplete partner records. Production
    # GIG is already approved and ready; model that prerequisite explicitly.
    provider = db.get(Provider, "gig")
    provider.contact_name = "GIG support"
    provider.office_address = "Test office"
    provider.contact_email = "gig@example.test"
    provider.approval_status = "approved"
    provider.service_codes = ["extended", "standard"]
    provider.coverage_codes = ["interstate"]
    provider.fulfillment_method_codes = ["provider_delivery"]
    provider.is_active = True
    db.commit()
    yield client, db


PAYLOAD = {"store_code": "uby", "provider_code": "gig", "checkout_label": "GIG Logistics", "customer_charge_amount": "12000.00"}


def add(client, **changes):
    return client.post("/settings/interstate-options", json={**PAYLOAD, **changes})


def test_staff_can_add_then_edit_gig_without_changing_legacy_quotes(admin):
    client, _ = admin
    before = quote(client, "FC", subtotal=999999)  # Warm the real configuration cache first.
    meta = client.get("/settings/interstate-options/meta")
    assert meta.status_code == 200
    assert {"value": "gig", "label": "GIG"} in meta.json()["provider_options"]
    assert not {"abc", "fez", "fez_interstate"} & {row["value"] for row in meta.json()["provider_options"]}
    saved = add(client)
    assert saved.status_code == 200, saved.text
    row = saved.json()
    assert row["approved_by"] == row["last_updated_by"] == "ops1@buybetter.ng"
    assert row["area_code"] == "carrier:gig" and row["customer_charge_amount"] == "12000.00"
    options = quote(client, "FC", subtotal=999999)
    assert options[:2] == before
    gig = options[2]
    assert gig["provider_hint"] == "gig" and gig["label"] == "GIG Logistics"
    assert gig["checkout_delivery_charge_amount"] == 12000
    assert gig["metadata"]["rule_refs"]["price_rule_id"] == row["id"]
    assert gig["metadata"]["free_delivery_applied"] is False
    assert "delivery_window_days" not in gig["metadata"]
    assert add(client).status_code == 409
    edited = client.patch(f"/settings/pricing-rules/{row['id']}", json={"customer_charge_amount": "13000"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["price_history"][0]["previous_amount"] == "12000.00"
    assert quote(client, "FC")[-1]["checkout_delivery_charge_amount"] == 13000
    assert [r["provider_hint"] for r in quote(client, "FC", store="trr")] == ["abc", "fez_interstate"]
    assert len(rates(client)) == 21


def test_gig_covers_all_other_nigerian_states_but_not_lagos_or_other_countries(admin):
    from app.services.storefront_woo_quotes import REFERENCE_STATE_ZONE_CODES
    client, _ = admin
    assert add(client).status_code == 200
    for state in REFERENCE_STATE_ZONE_CODES:
        if state == "LA":
            continue
        gig = next(o for o in quote(client, state) if o["provider_hint"] == "gig")
        assert gig["checkout_delivery_charge_amount"] == 12000, state
    for country, state in [("NG", "LA"), ("NG", "Lagos"), ("US", "CA"), ("GH", "FC"), ("NG", "unknown")]:
        result = client.post("/api/v1/storefront/woo/quotes", headers={"Authorization": "Bearer storefront-secret"}, json={
            "store_code": "uby", "channel": "woocommerce", "currency": "NGN", "cart": {"subtotal_amount": 10000, "lines": []},
            "customer_context": {"country_code": country, "state_code": state}, "fulfillment_intent": {"mode": "delivery"},
        })
        assert not any(o.get("provider_hint") == "gig" for o in result.json().get("options", [])), (country, state)


@pytest.mark.parametrize("change", [
    {"customer_charge_amount": "-1"}, {"customer_charge_amount": "12000.50"}, {"customer_charge_amount": "NaN"},
    {"customer_charge_amount": "Infinity"}, {"customer_charge_amount": "10000000000"}, {"store_code": "unknown"},
    {"provider_code": "missing"}, {"checkout_label": " "}, {"checkout_label": "x" * 121}, {"is_active": False},
])
def test_invalid_create_cannot_change_quotes(admin, change):
    client, _ = admin
    assert add(client, **change).status_code == 422
    assert len(rates(client)) == 20
    assert len(quote(client, "FC")) == 2


@pytest.mark.parametrize("field,value", [("approval_status", "draft"), ("is_active", False), ("office_address", None), ("coverage_codes", ["lagos_mainland"]), ("service_codes", ["standard"])])
def test_partner_readiness_is_required_at_creation_and_quote(admin, field, value):
    client, db = admin
    rates(client)
    assert add(client).status_code == 200
    provider = db.get(Provider, "gig")
    setattr(provider, field, value); db.commit()
    assert "gig" not in {r["value"] for r in client.get("/settings/interstate-options/meta").json()["provider_options"]}
    assert add(client, store_code="trr").status_code == 422
    assert len(quote(client, "FC")) == 2


def test_combined_rollback_mode_stays_at_existing_abc_fez_price(admin, monkeypatch):
    client, _ = admin
    assert add(client).status_code == 200
    monkeypatch.setattr(get_settings(), "interstate_provider_rate_card_enabled", False)
    combined = quote(client, "FC")
    assert len(combined) == 1 and combined[0]["checkout_delivery_charge_amount"] == 7750
    assert combined[0]["provider_hint"] is None


def test_create_requires_staff_permission_and_csrf(admin):
    client, _ = admin
    client.headers.pop("X-CSRF-Token")
    assert add(client).status_code == 403
    client.cookies.clear()
    assert client.get("/settings/interstate-options/meta").status_code == 401
    assert add(client).status_code in {401, 403}


def test_signed_in_staff_without_settings_permission_cannot_create(admin):
    from sqlalchemy import select
    from app.models.auth import AuthUser
    client, db = admin
    user = db.scalar(select(AuthUser).where(AuthUser.email == "ops1@buybetter.ng"))
    user.roles = []
    db.commit()
    assert client.get("/settings/interstate-options/meta").status_code == 403
    assert add(client).status_code == 403
