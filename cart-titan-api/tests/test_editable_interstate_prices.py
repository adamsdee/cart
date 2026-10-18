"""Interstate rates are editable customer charges, isolated by store and route."""
import pytest

from app.config import get_settings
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


def rates(client):
    response = client.get("/settings/pricing-rules")
    assert response.status_code == 200, response.text
    return [row for row in response.json()["items"] if row["scope_type"] == "interstate_rate"]


def quote(client, state, *, store="uby", channel="woocommerce", subtotal=10000):
    response = client.post("/api/v1/storefront/woo/quotes", headers={"Authorization": "Bearer storefront-secret"}, json={
        "store_code": store, "channel": channel, "currency": "NGN",
        "requested_at": "2026-10-18T10:00:00+01:00",
        "cart": {"subtotal_amount": subtotal, "lines": []},
        "customer_context": {"country_code": "NG", "state_code": state},
        "fulfillment_intent": {"mode": "delivery"},
    })
    assert response.status_code == 200, response.text
    return response.json()["options"]


@pytest.mark.parametrize("state,abc,fez", [
    ("FC",6500,7750), ("KW",5500,7750), ("OG",5500,5500), ("ON",5500,5500),
    ("OY",6500,5500), ("AN",6500,6500), ("RI",6500,6500), ("KN",6500,7750), ("BO",6500,7750),
])
def test_initial_rates_preserve_existing_charges_and_identify_saved_rate(admin, state, abc, fez):
    client, _ = admin
    rows = rates(client)
    assert len(rows) == 20
    by_id = {row["id"]: row for row in rows}
    options = quote(client, state)
    assert [item["checkout_delivery_charge_amount"] for item in options] == [abc, fez]
    for option in options:
        saved = by_id[option["metadata"]["rule_refs"]["price_rule_id"]]
        assert saved["store_code"] == "uby"
        assert float(saved["customer_charge_amount"]) == option["checkout_delivery_charge_amount"]


def test_save_changes_only_its_store_provider_and_region_with_attributable_history(admin):
    client, _ = admin
    target = next(row for row in rates(client) if row["store_code"] == "uby" and row["area_code"] == "fez_north_central")
    before = quote(client, "FC")
    response = client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": "8000"})
    assert response.status_code == 200, response.text
    assert [item["checkout_delivery_charge_amount"] for item in quote(client, "FC")] == [6500,8000]
    assert [item["checkout_delivery_charge_amount"] for item in quote(client, "FC", channel="shopify")] == [6500,8000]
    assert [item["checkout_delivery_charge_amount"] for item in quote(client, "FC", store="trr")] == [6500,7750]
    assert [item["checkout_delivery_charge_amount"] for item in quote(client, "OG")] == [5500,5500]
    assert [item["checkout_delivery_charge_amount"] for item in quote(client, "FC", subtotal=999999)] == [6500,8000]
    assert [item["checkout_delivery_charge_amount"] for item in before] == [6500,7750]
    for _ in range(2):
        rates(client)  # Reinitialization must not overwrite an operator price.
    detail = client.get(f"/settings/pricing-rules/{target['id']}").json()
    assert detail["customer_charge_amount"] == "8000.00"
    assert len(detail["price_history"]) == 1
    change = detail["price_history"][0]
    assert (change["previous_amount"], change["new_amount"], change["changed_by"]) == ("7750.00", "8000.00", "ops1@buybetter.ng")
    assert change["changed_at"]
    assert client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": "8000"}).status_code == 200
    assert len(client.get(f"/settings/pricing-rules/{target['id']}").json()["price_history"]) == 1


def test_generic_mode_uses_higher_saved_rate_and_its_reference(admin, monkeypatch):
    client, _ = admin
    monkeypatch.setattr(get_settings(), "interstate_provider_rate_card_enabled", False)
    target = next(row for row in rates(client) if row["store_code"] == "uby" and row["area_code"] == "abc_default")
    assert client.patch(f"/settings/pricing-rules/{target['id']}", json={"customer_charge_amount": "9000"}).status_code == 200
    options = quote(client, "FC")
    assert len(options) == 1
    assert options[0]["checkout_delivery_charge_amount"] == 9000
    assert options[0]["provider_hint"] is None
    assert options[0]["metadata"]["rule_refs"]["price_rule_id"] == target["id"]


@pytest.mark.parametrize("payload", [
    {"customer_charge_amount":"-1"}, {"customer_charge_amount":"NaN"},
    {"customer_charge_amount":"1.50"}, {"store_code":"trr"}, {"area_code":"abc_default"},
    {"scope_type":"pickup_point"}, {"currency_code":"USD"}, {"is_active":False},
    {"effective_from":"2030-01-01T00:00:00Z"},
])
def test_invalid_amount_or_route_rewrite_leaves_price_unchanged(admin, payload):
    client, _ = admin
    target = next(row for row in rates(client) if row["store_code"] == "uby" and row["area_code"] == "fez_north_central")
    response = client.patch(f"/settings/pricing-rules/{target['id']}", json=payload)
    assert response.status_code == 422, response.text
    detail = client.get(f"/settings/pricing-rules/{target['id']}").json()
    assert detail["customer_charge_amount"] == "7750.00"
    assert detail["price_history"] == []


def test_concurrent_price_saves_keep_a_contiguous_audit_history():
    import os
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.models.operations import DeliveryPricingRule, DeliveryPricingChange
    from app.services.settings_workspace import update_pricing_rule_draft
    from app.services.token_auth import AuthContext

    url = os.getenv("CT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL required in deployment gate")
    engine = create_engine(url)
    schema = "rate_saves_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    isolated = engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            row = DeliveryPricingRule(rule_name="FEZ", store_code="uby", scope_type="interstate_rate", area_code="fez_north_central", area_label="North Central", fulfillment_method_code="delivery", service_level_code="extended", customer_charge_amount=7750, approval_status="approved")
            db.add(row); db.commit()
            row_id = row.id
        barrier = Barrier(2)
        def save(amount):
            with Session(isolated) as db:
                # Both editors start from the same old value.
                db.get(DeliveryPricingRule, row_id)
                barrier.wait(timeout=10)
                auth = AuthContext(1, f"editor{amount}@buybetter.ng", "Editor", None, (), frozenset())
                update_pricing_rule_draft(db, auth=auth, rule_id=str(row_id), payload={"customer_charge_amount":str(amount)})
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(save, [8000, 8500]))
        with Session(isolated) as db:
            changes = list(db.scalars(select(DeliveryPricingChange).order_by(DeliveryPricingChange.changed_at)))
            assert len(changes) == 2
            assert changes[0].previous_amount == 7750
            assert changes[1].previous_amount == changes[0].new_amount
            assert db.get(DeliveryPricingRule, row_id).customer_charge_amount == changes[1].new_amount
            assert {row.changed_by for row in changes} == {"editor8000@buybetter.ng", "editor8500@buybetter.ng"}
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()
